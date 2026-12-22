"""How far an SDRF is from complete for its templates: a deterministic, template-driven score.

`sdrf-tools completeness <sdrf...> [--json] [-t name@ver ...]`

Which templates
---------------
1. ``given``: ``--template`` (``name`` or ``name@version``) overrides everything in the file.
2. ``declared``: the file's ``comment[sdrf template]`` cells, in either syntax
   (``NT=ms-proteomics;VV=v2.0.0`` or ``ms-proteomics v2.0.0``). Declared templates are scored
   against the *current* release of each template, never the declared one: a file that declares
   a 1.x core template (ms-proteomics/base 1.x, sample-metadata 1.0.0) is measured against the
   2.x core and the declaration is reported as ``outdated_declaration``.
   A declaration with no technology-layer template (e.g. only ``human``; such templates are not
   usable alone) gets the inferred technology template added, reported as
   ``added_technology_template``.
3. ``inferred``: no usable declaration. The content-based detection the parser already uses
   (technology type, organism, marker columns) restricted to the registry's templates, plus
   ms-proteomics when no technology-layer template was detected.

The column set, each column's requirement level and its reserved-word permissions come from the
merged template view built by :func:`tools.contract.template_contract` (sdrf-pipelines' own
registry, inheritance through ``extends`` included, a template's ``excludes`` applied as the validator
applies them), so this score and the validator read the same templates.

Cells
-----
Per data row and template column (all occurrences of a repeated column pooled; the row counts as
filled when any occurrence is filled):

* a real value                                   -> filled
* ``not applicable`` where the column permits it -> filled by exemption (reported separately)
* ``not available``                              -> unfilled (a legal placeholder, but no information)
* empty, a wrong reserved word (``N/A``, ``unknown``...) or a reserved word the column does not
  permit                                         -> unfilled
Reserved words are detected case-insensitively; a wrong case is reported as an issue.

Formula (METRIC_VERSION = ``completeness/1``)
---------------------------------------------
``fill(c)`` = filled rows of column c / data rows (0 for an absent column).

* ``required_cell_fill``      F_req = mean fill(c) over the required columns
* ``recommended_column_fill`` F_rec = mean fill(c) over the recommended columns (1 if there are none)
* ``optional_column_fill``    F_opt = mean fill(c) over the optional columns (reported, not scored)

``completeness = (2 * F_req + F_rec) / 3``, capped at 0.5 when any required column is absent
(such a file cannot pass validation, so it never scores above one that can). Every column carries
the same weight within its level, so the means are also the pooled cell fill of the level.

``distance`` lists the missing required and recommended columns and counts the required and
recommended cells that still need a value (absent columns count all their rows).
"""

from __future__ import annotations

import csv
import json
import re
import sys
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any

from tools.column_ontology_map import WRONG_RESERVED
from tools.contract import ColumnSpec, split_pins, template_contract
from tools.sdrf_parser import SDRFFile, _auto_detect_templates, parse_sdrf

METRIC_VERSION = "completeness/1"
SCHEMA_VERSION = 1
WEIGHT_REQUIRED = 2
WEIGHT_RECOMMENDED = 1
CAP_MISSING_REQUIRED = 0.5
TEMPLATE_COLUMN = "comment[sdrf template]"
# legacy names the parser's detection still emits for affinity platforms
INFERENCE_ALIASES = {"somascan": "affinity-proteomics", "olink": "affinity-proteomics"}
DEFAULT_TECHNOLOGY = "ms-proteomics"
LEVELS = ("required", "recommended", "optional")
_WRONG_RESERVED_LOWER = {k.lower(): v for k, v in WRONG_RESERVED.items()}
_VERSION_RE = re.compile(r"^[vV]?(\d+(?:\.\d+)*)$")


class CompletenessError(Exception):
    pass


@lru_cache(maxsize=1)
def _registry():
    from sdrf_pipelines.sdrf.schemas.registry import SchemaRegistry
    return SchemaRegistry()


@lru_cache(maxsize=64)
def _contract(templates: tuple[str, ...]):
    pinned = any("@" in t for t in templates)
    return template_contract(list(templates), registry=None if pinned else _registry())


@lru_cache(maxsize=None)
def _own_columns(name: str) -> frozenset[str]:
    """Columns a template defines itself (not inherited), from its raw YAML."""
    raw = _registry().raw_schema_data.get(name, {}) or {}
    return frozenset(c["name"] for c in raw.get("columns") or [] if isinstance(c, dict) and "name" in c)


def _manifest_entry(name: str) -> dict[str, Any]:
    return ((_registry().manifest or {}).get("templates") or {}).get(name) or {}


def _known_templates() -> set[str]:
    return set(_registry().get_schema_names())


def _latest(name: str) -> str:
    entry = _manifest_entry(name)
    if entry.get("latest"):
        return str(entry["latest"])
    return str(_registry().get_schema(name).version)


def _major(version: str) -> int:
    try:
        return int(version.split(".")[0])
    except ValueError:
        return -1


def _r(x: float) -> float:
    return round(x, 4)


# ---------------------------------------------------------------------------
# Template declarations
# ---------------------------------------------------------------------------

@dataclass
class Declaration:
    raw: str
    name: str
    version: str | None  # without the leading 'v'


def _norm_version(v: str | None) -> str | None:
    if not v:
        return None
    v = v.strip()
    m = _VERSION_RE.match(v)
    if m:
        return m.group(1)
    # not a plain release number ('v1.0.0-dev'): keep it, minus the 'v', so it reads like the others
    return (v[1:] if v[:1] in "vV" and v[1:2].isdigit() else v) or None


def parse_declaration_cell(cell: str) -> list[Declaration]:
    """All declarations in one comment[sdrf template] cell.

    'NT=ms-proteomics;VV=v2.0.0' (also several NT=/VV= pairs packed in one cell),
    'ms-proteomics v2.0.0', 'ms-proteomics@2.0.0' or a bare 'ms-proteomics'."""
    text = cell.strip()
    if not text or text.lower() in ("not available", "not applicable"):
        return []
    out: list[Declaration] = []
    if "=" in text:
        current: dict[str, str] = {}
        for part in text.split(";"):
            key, _, value = part.partition("=")
            key, value = key.strip().upper(), value.strip()
            if key == "NT":
                if current.get("NT"):
                    out.append(Declaration(text, current["NT"], _norm_version(current.get("VV"))))
                current = {"NT": value}
            elif key == "VV":
                current["VV"] = value
        if current.get("NT"):
            out.append(Declaration(text, current["NT"], _norm_version(current.get("VV"))))
        return out
    if "@" in text:
        name, _, version = text.partition("@")
        return [Declaration(text, name.strip(), _norm_version(version))]
    parts = text.split()
    return [Declaration(text, parts[0], _norm_version(parts[1]) if len(parts) > 1 else None)]


def declarations(sdrf: SDRFFile) -> list[Declaration]:
    """Distinct declarations of the file, in order of first appearance (column, then row)."""
    seen: set[tuple[str, str | None]] = set()
    out: list[Declaration] = []
    keys = [sdrf.key_for_column(i) for i, c in enumerate(sdrf.columns)
            if c.raw_name.strip().lower() == TEMPLATE_COLUMN]
    for key in keys:
        for row in sdrf.rows:
            for d in parse_declaration_cell(row.get(key, "")):
                ident = (d.name.strip().lower(), d.version)
                if not d.name.strip():  # 'NT=;VV=' or '@': nothing declared
                    continue
                if ident not in seen:
                    seen.add(ident)
                    out.append(Declaration(d.raw, d.name.strip().lower(), d.version))
    return out


def infer_templates(sdrf: SDRFFile) -> list[str]:
    """The minimal template set the content implies: technology template first, then the rest."""
    known = _known_templates()
    names: list[str] = []
    for t in _auto_detect_templates(sdrf):
        t = INFERENCE_ALIASES.get(t, t)
        if t in known and t not in names:
            names.append(t)
    if not any(_is_technology(t) for t in names):
        names.insert(0, DEFAULT_TECHNOLOGY)
    return names


def _is_technology(name: str) -> bool:
    """True when the template or one of its ancestors is a technology-layer template."""
    return any(_manifest_entry(a).get("layer") == "technology" for a in _registry().template_chain(name))


# ---------------------------------------------------------------------------
# Report
# ---------------------------------------------------------------------------

@dataclass
class Issue:
    code: str
    message: str
    column: str | None = None
    count: int = 1

    def as_dict(self) -> dict[str, Any]:
        return {"code": self.code, "column": self.column, "count": self.count, "message": self.message}


@dataclass
class ColumnResult:
    name: str
    requirement: str
    defined_by: list[str]
    present: bool
    occurrences: int
    value_cells: int = 0
    not_applicable_cells: int = 0
    not_available_cells: int = 0
    empty_cells: int = 0
    invalid_cells: int = 0
    filled: int = 0
    unfilled: int = 0
    fill_rate: float = 0.0

    def as_dict(self) -> dict[str, Any]:
        return {
            "name": self.name, "requirement": self.requirement, "defined_by": self.defined_by,
            "present": self.present, "occurrences": self.occurrences,
            "filled": self.filled, "unfilled": self.unfilled, "fill_rate": _r(self.fill_rate),
            "value_cells": self.value_cells, "not_applicable_cells": self.not_applicable_cells,
            "not_available_cells": self.not_available_cells, "empty_cells": self.empty_cells,
            "invalid_cells": self.invalid_cells,
        }


@dataclass
class CompletenessReport:
    file: str | None
    rows: int
    templates_source: str
    templates: list[dict[str, Any]]
    columns: list[ColumnResult]
    extra_columns: list[str]
    issues: list[Issue] = field(default_factory=list)

    def _level(self, level: str) -> list[ColumnResult]:
        return [c for c in self.columns if c.requirement == level]

    def level_fill(self, level: str) -> float:
        cols = self._level(level)
        if not cols:
            return 1.0
        return sum(c.fill_rate for c in cols) / len(cols)

    @property
    def missing_required(self) -> list[str]:
        return [c.name for c in self._level("required") if not c.present]

    @property
    def missing_recommended(self) -> list[str]:
        return [c.name for c in self._level("recommended") if not c.present]

    @property
    def completeness(self) -> float:
        raw = (WEIGHT_REQUIRED * self.level_fill("required")
               + WEIGHT_RECOMMENDED * self.level_fill("recommended")) / (WEIGHT_REQUIRED + WEIGHT_RECOMMENDED)
        if self.rows == 0:
            return 0.0
        return min(raw, CAP_MISSING_REQUIRED) if self.missing_required else raw

    def metrics(self) -> dict[str, Any]:
        req = self._level("required")
        present = sum(1 for c in req if c.present)
        scored = [c for c in self.columns if c.requirement in ("required", "recommended")]
        filled = sum(c.filled for c in scored)
        exempt = sum(c.not_applicable_cells for c in scored)
        return {
            "required_columns_present": {"present": present, "total": len(req),
                                         "fraction": _r(present / len(req)) if req else 1.0},
            "required_cell_fill": _r(self.level_fill("required")),
            "recommended_column_fill": _r(self.level_fill("recommended")),
            "optional_column_fill": _r(self.level_fill("optional")),
            "not_applicable_share": _r(exempt / filled) if filled else 0.0,
            "completeness": _r(self.completeness),
            "capped": bool(self.missing_required) and self.rows > 0,
        }

    def distance(self) -> dict[str, Any]:
        req = sum(c.unfilled for c in self._level("required"))
        rec = sum(c.unfilled for c in self._level("recommended"))
        return {
            "missing_required_columns": self.missing_required,
            "missing_recommended_columns": self.missing_recommended,
            "required_cells_to_fill": req,
            "recommended_cells_to_fill": rec,
            "cells_to_fill": req + rec,
        }

    def as_dict(self) -> dict[str, Any]:
        return {
            "file": self.file,
            "rows": self.rows,
            "templates_source": self.templates_source,
            "templates": self.templates,
            "metrics": self.metrics(),
            "distance": self.distance(),
            "columns": [c.as_dict() for c in self.columns],
            "extra_columns": self.extra_columns,
            "issues": [i.as_dict() for i in self.issues],
        }


def _template_entry(name: str, scored: str, chain: list[str], status: str,
                    declared: str | None = None, raw: str | None = None) -> dict[str, Any]:
    return {"name": name, "scored_version": scored, "declared_version": declared, "declaration": raw,
            "status": status, "chain": chain}


def resolve_templates(sdrf: SDRFFile, given: list[str] | None = None
                      ) -> tuple[str, list[str], list[dict[str, Any]], list[Issue]]:
    """(templates_source, names to score, template entries, issues)."""
    reg = _registry()
    issues: list[Issue] = []
    if given:
        try:
            names, pins = split_pins(given)
            contract = _contract(tuple(given))
        except ValueError as e:
            raise CompletenessError(str(e)) from e
        entries = [_template_entry(n, contract.versions[n], reg.template_chain(n), "given",
                                   declared=pins.get(n)) for n in names]
        return "given", list(given), entries, issues

    known = _known_templates()
    entries: list[dict[str, Any]] = []
    names: list[str] = []
    for d in declarations(sdrf):
        if d.name not in known:
            issues.append(Issue("unknown_template",
                                f"declared template '{d.name}' is not a released template; not scored",
                                TEMPLATE_COLUMN))
            continue
        latest = _latest(d.name)
        versions = [str(v) for v in _manifest_entry(d.name).get("versions") or [latest]]
        if d.version is None:
            status = "no_version"
        elif d.version == latest:
            status = "current"
        elif d.version not in versions:
            status = "unknown_version"
        elif _major(d.version) < _major(latest):
            status = "outdated_declaration"
        else:
            status = "older_version"
        if status != "current":
            what = {"no_version": "declares no version",
                    "unknown_version": f"declares v{d.version}, which was never released",
                    "outdated_declaration": f"declares v{d.version}, an outdated major version",
                    "older_version": f"declares v{d.version}, an older version"}[status]
            issues.append(Issue(status, f"{d.name} {what}; scored against v{latest}", TEMPLATE_COLUMN))
        entries.append(_template_entry(d.name, latest, reg.template_chain(d.name), status, d.version, d.raw))
        if d.name not in names:
            names.append(d.name)
    if names and not any(_is_technology(n) for n in names):
        # sample-layer templates are not usable alone: without a technology template the technology
        # columns (instrument, label, cleavage agent...) would silently drop out of the score
        tech = next(t for t in infer_templates(sdrf) if _is_technology(t))
        issues.append(Issue("added_technology_template",
                            f"the declared templates include no technology template; {tech} (inferred from "
                            "the content) is scored too", TEMPLATE_COLUMN))
        entries.append(_template_entry(tech, _latest(tech), reg.template_chain(tech), "inferred"))
        names.append(tech)
    if names:
        return "declared", names, entries, issues

    names = infer_templates(sdrf)
    issues.append(Issue("inferred_templates",
                        "no usable comment[sdrf template] declaration; templates inferred from the content: "
                        + ", ".join(names), TEMPLATE_COLUMN))
    entries = [_template_entry(n, _latest(n), reg.template_chain(n), "inferred") for n in names]
    return "inferred", names, entries, issues


def _exclusive_issues(names: list[str]) -> list[Issue]:
    out = []
    base = [n.split("@")[0] for n in names]
    for i, a in enumerate(base):
        for b in base[i + 1:]:
            # the manifest may list a pair on one side only, so check both
            if (b in (_manifest_entry(a).get("mutually_exclusive_with") or [])
                    or a in (_manifest_entry(b).get("mutually_exclusive_with") or [])):
                out.append(Issue("mutually_exclusive_templates", f"templates {a} and {b} are mutually exclusive"))
    return out


def _classify(value: str, spec: ColumnSpec) -> tuple[str, str | None]:
    """(cell class, issue code or None). Classes: value, not_applicable, not_available, empty, invalid."""
    v = value.strip()
    if not v:
        return "empty", None
    low = v.lower()
    if low in ("not available", "not applicable"):
        case = "reserved_word_case" if v != low else None
        if low == "not applicable":
            if not spec.allow_not_applicable:
                return "invalid", "reserved_word_not_allowed"
            return "not_applicable", case
        if not spec.allow_not_available:
            return "invalid", "reserved_word_not_allowed"
        return "not_available", case
    if low in _WRONG_RESERVED_LOWER:
        return "invalid", "wrong_reserved_word"
    return "value", None


_RANK = {"value": 4, "not_applicable": 3, "not_available": 2, "invalid": 1, "empty": 0}
_ISSUE_TEXT = {
    "reserved_word_case": "reserved word in the wrong case (write it in lower case)",
    "reserved_word_not_allowed": "reserved word this column does not permit (counted as unfilled)",
    "wrong_reserved_word": "not a reserved word: use 'not available' or 'not applicable' (counted as unfilled)",
}


def score_file(source: str | Path, given: list[str] | None = None) -> CompletenessReport:
    try:
        sdrf = parse_sdrf(source)
    except UnicodeDecodeError as e:
        raise CompletenessError(f"not UTF-8 text ({e.reason} at byte {e.start})") from e
    except csv.Error as e:  # e.g. a field over csv.field_size_limit()
        raise CompletenessError(f"cannot be read as TSV ({e})") from e
    source_kind, names, entries, issues = resolve_templates(sdrf, given)
    # sorted: the union, and so the score, must not depend on the order templates are declared in
    contract = _contract(tuple(sorted(names)))
    reg = _registry()
    scored_names = sorted(n.split("@")[0] for n in names)
    chains = [reg.template_chain(n) for n in scored_names]

    keys_by_name: dict[str, list[str]] = {}
    case_seen: dict[str, str] = {}
    for i, col in enumerate(sdrf.columns):
        low = col.raw_name.strip().lower()
        keys_by_name.setdefault(low, []).append(sdrf.key_for_column(i))
        case_seen.setdefault(low, col.raw_name.strip())

    n = sdrf.n_rows
    results: list[ColumnResult] = []
    contract_names = set()
    for spec in contract.columns:
        low = spec.name.lower()
        contract_names.add(low)
        owners: list[str] = []
        for chain in chains:
            for t in chain:
                if spec.name in _own_columns(t) and t not in owners:
                    owners.append(t)
        keys = keys_by_name.get(low, [])
        res = ColumnResult(spec.name, spec.requirement, owners, bool(keys), len(keys))
        if keys and case_seen[low] != spec.name:
            issues.append(Issue("column_name_case", f"header '{case_seen[low]}' differs in case from "
                                f"'{spec.name}'", spec.name))
        cell_issues: dict[str, int] = {}
        for row in sdrf.rows:
            best = "empty"
            for k in keys:
                cls, issue = _classify(row.get(k, ""), spec)
                if issue:
                    cell_issues[issue] = cell_issues.get(issue, 0) + 1
                if _RANK[cls] > _RANK[best]:
                    best = cls
            if best == "value":
                res.value_cells += 1
            elif best == "not_applicable":
                res.not_applicable_cells += 1
            elif best == "not_available":
                res.not_available_cells += 1
            elif best == "invalid":
                res.invalid_cells += 1
            else:
                res.empty_cells += 1
        res.filled = res.value_cells + res.not_applicable_cells
        res.unfilled = n - res.filled
        res.fill_rate = res.filled / n if n else 0.0
        for code in sorted(cell_issues):
            issues.append(Issue(code, _ISSUE_TEXT[code], spec.name, cell_issues[code]))
        results.append(res)

    extra = []
    blank = 0
    for col in sdrf.columns:
        low = col.raw_name.strip().lower()
        if not low:
            blank += 1
        elif low not in contract_names and col.raw_name.strip() not in extra:
            extra.append(col.raw_name.strip())
    if blank:
        issues.append(Issue("blank_column_header", "column(s) with an empty header (not scored)", None, blank))
    issues.extend(_exclusive_issues(names))
    if n == 0:
        issues.append(Issue("no_data_rows", "the file has no data rows; every fill is 0"))
    order = {code: i for i, code in enumerate([
        "unknown_template", "outdated_declaration", "unknown_version", "older_version", "no_version",
        "inferred_templates", "added_technology_template", "mutually_exclusive_templates", "no_data_rows", "blank_column_header", "column_name_case",
        "reserved_word_not_allowed", "wrong_reserved_word", "reserved_word_case"])}
    issues.sort(key=lambda i: (order.get(i.code, 99), i.column or "", i.message))
    return CompletenessReport(sdrf.path, n, source_kind, entries, results, extra, issues)


# ---------------------------------------------------------------------------
# Output
# ---------------------------------------------------------------------------

def to_json(reports: list[CompletenessReport]) -> str:
    doc = {
        "schema_version": SCHEMA_VERSION,
        "metric_version": METRIC_VERSION,
        "formula": f"completeness = ({WEIGHT_REQUIRED} * required_cell_fill + {WEIGHT_RECOMMENDED} * "
                   f"recommended_column_fill) / {WEIGHT_REQUIRED + WEIGHT_RECOMMENDED}; "
                   f"capped at {CAP_MISSING_REQUIRED} when a required column is absent",
        "reports": [r.as_dict() for r in reports],
    }
    return json.dumps(doc, indent=1, ensure_ascii=False)


def render_text(r: CompletenessReport) -> str:
    m, d = r.metrics(), r.distance()
    tmpl = ", ".join(f"{t['name']} v{t['scored_version']}"
                     + (f" (declared v{t['declared_version']}: {t['status']})"
                        if t["status"] not in ("current", "given", "inferred") and t["declared_version"] else "")
                     for t in r.templates)
    rp = m["required_columns_present"]
    lines = [
        f"{r.file or '<content>'}: completeness {m['completeness']:.3f} ({METRIC_VERSION})"
        + ("  [capped: required column absent]" if m["capped"] else ""),
        f"  templates ({r.templates_source}): {tmpl}",
        f"  rows: {r.rows}",
        f"  required columns present  {rp['present']}/{rp['total']}",
        f"  required cell fill        {m['required_cell_fill']:.3f}",
        f"  recommended column fill   {m['recommended_column_fill']:.3f}",
        f"  optional column fill      {m['optional_column_fill']:.3f}  (not scored)",
        f"  'not applicable' share    {m['not_applicable_share']:.3f}  of filled required+recommended cells",
        f"  distance: {len(d['missing_required_columns'])} required + {len(d['missing_recommended_columns'])} "
        f"recommended column(s) missing; {d['cells_to_fill']} cell(s) to fill "
        f"({d['required_cells_to_fill']} required, {d['recommended_cells_to_fill']} recommended)",
    ]
    if d["missing_required_columns"]:
        lines.append("  missing required:    " + ", ".join(d["missing_required_columns"]))
    if d["missing_recommended_columns"]:
        lines.append("  missing recommended: " + ", ".join(d["missing_recommended_columns"]))
    partial = [c for c in r.columns if c.present and c.requirement != "optional" and c.unfilled]
    if partial:
        lines.append("  partly filled:")
        for c in partial:
            lines.append(f"    {c.name} [{c.requirement[:3]}] {c.fill_rate:.2f} ({c.unfilled} unfilled: "
                         f"{c.empty_cells} empty, {c.not_available_cells} not available, {c.invalid_cells} invalid)")
    if r.issues:
        lines.append("  issues:")
        for i in r.issues:
            where = f" {i.column}:" if i.column else ""
            cnt = f" (x{i.count})" if i.count > 1 else ""
            lines.append(f"    [{i.code}]{where} {i.message}{cnt}")
    return "\n".join(lines)


def main(paths: list[str], templates: list[str] | None = None, as_json: bool = False) -> int:
    """Score every file. A file that cannot be scored is reported on stderr (stdout stays valid JSON
    with --json) and the others are still scored; the exit code is then 2."""
    if templates:  # a bad --template would fail every file the same way
        try:
            _contract(tuple(templates))
        except ValueError as e:
            print(f"error: --template: {e}", file=sys.stderr)
            return 2
    reports = []
    failed = False
    for p in paths:
        try:
            # each argument is a file: parse_sdrf would read a missing name without a suffix or a
            # separator as inline TSV text and score it under that name
            if not Path(p).is_file():
                raise FileNotFoundError(f"no such file: {p}")
            reports.append(score_file(p, templates))
        except (CompletenessError, OSError) as e:  # OSError: missing, unreadable (permissions), I/O
            print(f"error: {p}: {e}", file=sys.stderr)
            failed = True
    if as_json:
        print(to_json(reports))
    elif reports:
        print("\n\n".join(render_text(r) for r in reports))
    return 2 if failed else 0
