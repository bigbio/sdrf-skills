"""QC metrics of one SDRF: a fixed, versioned set of deterministic numbers (issue #259).

`sdrf-tools qc <sdrf> [-t TEMPLATE ...] [--manifest <evidence.json>] [--ols] [--no-parse-sdrf] [--json]`

The metrics are computed by the tools alone (no model), so the same SDRF and the same templates give
the same report. `provenance append --qc <report.json>` stores the values in the entry whose
``sha256_after`` the report's ``artifact_sha256`` equals, so one record holds a series (annotate,
review, revise, manual edit) and a corpus can be aggregated by date, model and skill version. A
metric change bumps METRIC_VERSION; a report can be recomputed from any SDRF version in git history.

Metrics (METRIC_VERSION = ``qc/1``)
-----------------------------------
``completeness``
    The template completeness score of ``sdrf-tools completeness`` (``completeness/1``):
    ``(2 * F_req + F_rec) / 3``, capped at 0.5 when a required column is absent.
``completeness.acquisition`` / ``completeness.phenotype``
    The same formula restricted to the columns of the class (COLUMN_CLASSES) that the templates
    define: the class's required columns form F_req, its recommended and optional columns F_rec
    (an optional column of the class counts here, since the class names it as one to track).
    Class columns the templates do not define are listed in ``not_in_templates`` and not scored.
    ``null`` when the templates define none of the class's columns.
``reanalysis.identification`` / ``reanalysis.quantification``
    Row-wise: the share of data rows that have a usable value in every column of the class. A
    usable value is anything but an empty cell, ``not available`` or a wrong reserved word
    (``N/A``, ``unknown`` ...); ``not applicable`` counts, since it states that the column does
    not apply. A repeated column counts when any occurrence is usable. ``factor value[*]`` in
    the quantification class means: the file has at least one factor value column, and the row
    has a usable value in every one.
``validation``
    ``sdrf-tools check`` run in-process (offline unless ``--ols``), plus ``parse_sdrf
    validate-sdrf`` when it is installed (``--skip-ontology`` unless ``--ols``). A validator that
    is not installed or not wanted is recorded as ``not run`` and never fails the metric.
    ``value`` is true when every validator that ran passed, false when one failed, and null when none
    ran or one crashed or timed out.
``ontology.valid``
    Per distinct value per column. Without ``--ols`` a structural check (``mode: structural``):
    a column whose value form is ``NT=<name>;AC=<accession>`` must carry both, an accession of the
    form PREFIX:ID with a prefix of the column's ontologies, and (for a modification) the UNIMOD
    label the accession is known to have; a ``characteristics`` value must be the bare label, not
    ``NT=;AC=``. Bare labels are counted as ``unchecked``: their accession is not in the file.
    With ``--ols`` (``mode: ols``) the share of the values ``sdrf-tools check`` verified against
    OLS among those it could decide.
``design.checks``
    Hard design checks: the row-uniqueness key (source name, biological replicate, technical
    replicate, fraction identifier, label; CLAUDE.md invariant 10), every factor value column
    varies, every row with a data file has a source name, and one row per run and channel
    (data file, label). ``value`` is true when every check that applies passes.
``evidence.coverage``
    The share of non-sentinel values (cells other than empty, ``not available``, ``not
    applicable``) in the columns that need a claim that an evidence-manifest claim covers, as
    ``sdrf-tools manifest-coverage`` decides coverage.
``evidence.primary``
    The share of claims that rest on a primary source: a claim whose ``scope.basis`` is not
    ``inferred`` and which cites at least one source of a kind in PRIMARY_SOURCE_KINDS. Ontology
    lookups and the specification normalise a value; they are never its evidence.
``reserved.not_available``
    The share of ``not available`` cells among all data cells, with ``explained_share``: the share
    of those whose column a manifest ``limitations`` or ``uncertainties`` entry names.

The evidence metrics are ``null`` when there is no evidence manifest (``--manifest``, else the
sibling ``<stem>.evidence.json``).

Survival (SURVIVAL_VERSION = ``survival/1``)
--------------------------------------------
``sdrf-tools survival <agent-sdrf> <curated-sdrf> [--json]`` compares two versions of one SDRF: the
version an agent left and a later version a curator corrected. ``value`` is the share of the agent's
values that the curator kept: cells of the agent version other than empty and ``not available`` whose
value (surrounding space aside) is the same in the curated version. Case counts: ``Liver`` to ``liver``
is a change. Columns are matched by name and occurrence (case aside), so a renamed header counts every
value of its column as changed. Rows are matched by data file and label, so reordered rows change
nothing when both versions have a ``comment[data file]`` column; rows left over on both sides (for
example after a corrected data file name) are paired in file order when both sides have the same
number left over. Without a data file column on both sides, rows are matched by position, so
reordering counts as change. A value in a row or column the curator removed counts as changed.
Filled ``not available`` cells and cells the curator added are counted apart; they do not lower the
share. The output is described by ``tools/schemas/survival-report.schema.json``.
It is not part of the qc report: it needs a later version, so it is known only afterwards.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from tools.column_ontology_map import COLUMN_ONTOLOGY_MAP, UNIMOD_KNOWN, WRONG_RESERVED

METRIC_VERSION = "qc/1"
SCHEMA_VERSION = 1
SURVIVAL_VERSION = "survival/1"
SURVIVAL_SCHEMA_VERSION = 1

#: The column classes the metrics are computed over. They follow the column classes of the
#: "Weighing the sources" table in skills/sdrf-annotate/references/gather-context.md (acquisition;
#: sample metadata, here without the organism, as phenotype; search settings and design for the two
#: reanalysis classes), as issue #259 names them. Change them only with a METRIC_VERSION bump.
COLUMN_CLASSES: dict[str, tuple[str, ...]] = {
    "acquisition": (
        "comment[instrument]",
        "comment[proteomics data acquisition method]",
        "comment[dissociation method]",
        "comment[collision energy]",
        "comment[ms2 mass analyzer]",
    ),
    "phenotype": (
        "characteristics[organism part]",
        "characteristics[disease]",
        "characteristics[cell type]",
        "characteristics[cell line]",
        "characteristics[sex]",
        "characteristics[age]",
        "characteristics[developmental stage]",
        # the templates' term for ethnicity; a legacy characteristics[ethnicity] is not a template column
        "characteristics[ancestry category]",
        "characteristics[ethnicity]",
        "characteristics[individual]",
    ),
    # every column a re-search needs
    "identification": (
        "characteristics[organism]",
        "comment[instrument]",
        "comment[cleavage agent details]",
        "comment[modification parameters]",
        "comment[precursor mass tolerance]",
        "comment[fragment mass tolerance]",
        "comment[dissociation method]",
        "comment[label]",
        "comment[fraction identifier]",
        "comment[data file]",
    ),
    # every column a quantification needs; source name + assay name + data file are the run-to-sample map
    "quantification": (
        "comment[label]",
        "source name",
        "assay name",
        "comment[data file]",
        "characteristics[biological replicate]",
        "comment[technical replicate]",
        "factor value[*]",
    ),
}
FACTOR_WILDCARD = "factor value[*]"
_CLASS_INNERS = {c.split("[", 1)[1].rstrip("]") if "[" in c else c for cols in COLUMN_CLASSES.values() for c in cols}

#: The row-uniqueness coordinate of CLAUDE.md invariant 10.
ROW_KEY = (
    "source name",
    "characteristics[biological replicate]",
    "comment[technical replicate]",
    "comment[fraction identifier]",
    "comment[label]",
)

try:  # the fixed source kinds, once tools/json_schema.py defines them (PR #258)
    from tools.json_schema import SOURCE_KINDS  # type: ignore[attr-defined]
except ImportError:  # pragma: no cover - depends on the merge order
    SOURCE_KINDS = (
        "repository", "publication", "supplementary", "code-repository", "data-repository", "search-output",
        "raw-file", "biosample", "ontology", "specification", "correction",
    )
#: Kinds that normalise a value but are never its evidence (gather-context.md).
SECONDARY_SOURCE_KINDS = frozenset({"ontology", "specification"})
PRIMARY_SOURCE_KINDS = tuple(k for k in SOURCE_KINDS if k not in SECONDARY_SOURCE_KINDS)

_SENTINELS = frozenset({"not available", "not applicable"})
_WRONG_RESERVED_LOWER = frozenset(k.lower() for k in WRONG_RESERVED)
_ACCESSION = re.compile(r"^([A-Za-z][A-Za-z0-9_]*):([A-Za-z0-9_.\-]+)$")
_PREFIX_ALIASES = {"PSI-MS": "MS", "PSI-MOD": "MOD"}
#: Problems listed per metric; the counts always cover all of them.
MAX_LISTED = 20
PARSE_SDRF_TIMEOUT = 600


class QCError(Exception):
    pass


def _r(x: float | None) -> float | None:
    return None if x is None else round(x, 4)


def _usable(value: str) -> bool:
    v = value.strip().lower()
    return bool(v) and v != "not available" and v not in _WRONG_RESERVED_LOWER


# ---------------------------------------------------------------------------
# The table
# ---------------------------------------------------------------------------

@dataclass
class Table:
    path: str
    rows: list[dict[str, str]]
    #: lower-cased header -> disambiguated row keys of its occurrences, in file order
    keys: dict[str, list[str]]
    #: (lower-cased header, column type, inner name) per distinct header, in file order
    headers: list[tuple[str, str, str]]
    #: row keys of columns with an empty header: no metric scores them, but they are data cells
    blank_keys: list[str]

    @classmethod
    def read(cls, path: str | Path) -> Table:
        import csv

        from tools.sdrf_parser import parse_sdrf
        try:
            sdrf = parse_sdrf(str(path))
        except UnicodeDecodeError as e:
            raise QCError(f"{path}: not UTF-8 text ({e.reason} at byte {e.start})") from e
        except csv.Error as e:
            raise QCError(f"{path}: cannot be read as TSV ({e})") from e
        keys: dict[str, list[str]] = {}
        headers: list[tuple[str, str, str]] = []
        blank: list[str] = []
        for i, col in enumerate(sdrf.columns):
            low = col.raw_name.strip().lower()
            if not low:
                blank.append(sdrf.key_for_column(i))
                continue
            if low not in keys:
                headers.append((low, col.col_type, col.inner_name.strip().lower()))
            keys.setdefault(low, []).append(sdrf.key_for_column(i))
        return cls(str(path), sdrf.rows, keys, headers, blank)

    def cells(self, row: dict[str, str], name: str) -> list[str]:
        return [row.get(k, "") for k in self.keys.get(name, [])]

    def first(self, row: dict[str, str], name: str) -> str:
        cells = self.cells(row, name)
        return cells[0].strip() if cells else ""

    @property
    def factor_columns(self) -> list[str]:
        return [h for h, kind, _ in self.headers if kind == "factor_value"]


# ---------------------------------------------------------------------------
# Completeness
# ---------------------------------------------------------------------------

def _completeness_metrics(path: str, templates: list[str] | None) -> tuple[dict[str, Any], dict[str, Any]]:
    """(metrics, template info) from `sdrf-tools completeness`."""
    from tools.template_completeness import (
        CAP_MISSING_REQUIRED,
        WEIGHT_RECOMMENDED,
        WEIGHT_REQUIRED,
        CompletenessError,
        score_file,
    )
    try:
        report = score_file(path, templates)
    except CompletenessError as e:
        raise QCError(str(e)) from e
    except ValueError as e:  # an unknown --template
        raise QCError(f"--template: {e}") from e
    m = report.metrics()
    metrics: dict[str, Any] = {
        "completeness": {
            "value": m["completeness"], "capped": m["capped"],
            "required_cell_fill": m["required_cell_fill"],
            "recommended_column_fill": m["recommended_column_fill"],
            "missing_required_columns": report.missing_required,
        },
    }
    by_name = {c.name.lower(): c for c in report.columns}
    for cls in ("acquisition", "phenotype"):
        scored = [by_name[c] for c in COLUMN_CLASSES[cls] if c in by_name]
        required = [c for c in scored if c.requirement == "required"]
        other = [c for c in scored if c.requirement != "required"]
        value: float | None = None
        capped = False
        if scored and report.rows:
            f_req = sum(c.fill_rate for c in required) / len(required) if required else 1.0
            f_rec = sum(c.fill_rate for c in other) / len(other) if other else 1.0
            value = (WEIGHT_REQUIRED * f_req + WEIGHT_RECOMMENDED * f_rec) / (WEIGHT_REQUIRED + WEIGHT_RECOMMENDED)
            capped = any(not c.present for c in required)
            if capped:
                value = min(value, CAP_MISSING_REQUIRED)
        elif scored:
            value = 0.0
        metrics[f"completeness.{cls}"] = {
            "value": _r(value), "capped": capped,
            "columns": [{"name": c.name, "requirement": c.requirement, "present": c.present,
                         "fill_rate": _r(c.fill_rate)} for c in scored],
            "not_in_templates": [c for c in COLUMN_CLASSES[cls] if c not in by_name],
        }
    info = {
        "templates_source": report.templates_source,
        # one entry per (name, version): a file may declare one template in several versions
        "templates": [dict(t) for t in dict.fromkeys(
            (("name", t["name"]), ("version", t["scored_version"])) for t in report.templates)],
        "rows": report.rows,
    }
    return metrics, info


# ---------------------------------------------------------------------------
# Reanalysis
# ---------------------------------------------------------------------------

def reanalysis(table: Table, cls: str) -> dict[str, Any]:
    columns = COLUMN_CLASSES[cls]
    factors = table.factor_columns
    missing = {c: 0 for c in columns}
    complete = 0
    for row in table.rows:
        ok = True
        for column in columns:
            if column == FACTOR_WILDCARD:
                good = bool(factors) and all(any(_usable(v) for v in table.cells(row, f)) for f in factors)
            else:
                good = any(_usable(v) for v in table.cells(row, column))
            if not good:
                missing[column] += 1
                ok = False
        complete += ok
    n = len(table.rows)
    return {
        "value": _r(complete / n) if n else None,
        "rows": n,
        "rows_complete": complete,
        "columns": list(columns),
        "rows_missing": {c: k for c, k in missing.items() if k},
    }


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------

def _check_validation(path: str, ols: bool):
    """(summary, the HallucinationReport) of `sdrf-tools check`."""
    from tools.hallucination import detect_hallucinations
    try:
        report = detect_hallucinations(path, verify_online=ols)
    except Exception as e:  # noqa: BLE001 - a crash in one validator is recorded, not raised
        return {"status": "error", "errors": None, "warnings": None, "reason": f"{type(e).__name__}: {e}"}, None
    summary = {
        "status": "pass" if report.is_clean else "fail",
        "errors": report.total_issues,
        # values the check could not decide (offline, or OLS unreachable): not issues
        "warnings": len(report.unverified),
        "mode": "ols" if ols else "offline",
    }
    return summary, report


def run_parse_sdrf(path: str, templates: list[str], ols: bool, enabled: bool = True) -> dict[str, Any]:
    """`parse_sdrf validate-sdrf` when it is installed and wanted; `not run` otherwise."""
    if not enabled:
        return {"status": "not run", "errors": None, "warnings": None, "reason": "--no-parse-sdrf"}
    beside = Path(sys.executable).with_name("parse_sdrf")  # the venv of this interpreter, when not on PATH
    exe = shutil.which("parse_sdrf") or (str(beside) if beside.is_file() else None)
    if exe is None:
        return {"status": "not run", "errors": None, "warnings": None,
                "reason": "parse_sdrf is not installed (pip install 'sdrf-pipelines[ontology]')"}
    cmd = [exe, "validate-sdrf", "--sdrf_file", path]
    # parse_sdrf takes template names only and validates against the release it ships; a pinned
    # version (name@1.1.0) is therefore recorded as not honoured, never presented as validated
    names = list(dict.fromkeys(t.split("@")[0] for t in templates))
    pins_dropped = [t for t in templates if "@" in t]
    for t in names:
        cmd += ["--template", t]
    if not ols:
        cmd.append("--skip-ontology")
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=PARSE_SDRF_TIMEOUT, check=False)
    except (OSError, subprocess.TimeoutExpired) as e:
        return {"status": "error", "errors": None, "warnings": None, "reason": f"{type(e).__name__}: {e}"}
    lines = (proc.stdout + "\n" + proc.stderr).splitlines()
    errors = [ln for ln in lines if ln.lstrip().startswith("ERROR")]
    warnings = [ln for ln in lines if ln.lstrip().startswith("WARNING")]
    crashed = any(ln.startswith("Traceback (most recent call last)") for ln in lines)
    # exit 1 is a validation failure only when the validator reported one; a Python crash also exits 1
    if crashed or proc.returncode not in (0, 1) or (proc.returncode == 1 and not errors):
        return {"status": "error", "errors": len(errors), "warnings": len(warnings),
                "reason": f"parse_sdrf exited with {proc.returncode}" + (" (traceback)" if crashed else
                                                                         " without reporting an error"),
                "templates": names, "messages": [ln.strip() for ln in lines if ln.strip()][-MAX_LISTED:]}
    result = {"status": "fail" if errors else "pass", "errors": len(errors), "warnings": len(warnings),
              "ontology": "checked" if ols else "skipped", "templates": names,
              "messages": [ln.strip() for ln in errors][:MAX_LISTED]}
    if pins_dropped:
        result["pins_not_honoured"] = pins_dropped
    return result


def validation(check: dict[str, Any], parse: dict[str, Any]) -> dict[str, Any]:
    statuses = [v["status"] for v in (check, parse)]
    # A failure decides; a validator that crashed or timed out leaves the result undecided (null), never
    # a pass; `not run` (not installed, or not wanted) is left out.
    if "fail" in statuses:
        result: bool | None = False
    elif "error" in statuses or "pass" not in statuses:
        result = None
    else:
        result = True
    return {"value": result,
            "check": check, "parse_sdrf": parse}


# ---------------------------------------------------------------------------
# Ontology
# ---------------------------------------------------------------------------

def _prefixes(spec_ontologies: str, inner: str) -> set[str]:
    """Ontology prefixes a column allows: TERMS.tsv's `values` prose (only its leading capitalised
    identifiers: 'MS (PSI-MS)', 'PRIDE (children of ...)', 'Unimod'), plus the hardcoded map."""
    found: set[str] = set()
    depth = 0
    token = ""
    parts = []
    for ch in spec_ontologies:  # split on commas outside parentheses
        depth += ch == "("
        depth -= ch == ")"
        if ch == "," and depth == 0:
            parts.append(token)
            token = ""
        else:
            token += ch
    parts.append(token)
    for part in parts:
        m = re.match(r"\s*([A-Z][A-Za-z0-9]*(?:-[A-Za-z]+)?)\b", part)
        if m:
            name = m.group(1).upper()
            found.add(_PREFIX_ALIASES.get(name, name))
    found |= {p.upper() for p in COLUMN_ONTOLOGY_MAP.get(inner, [])}
    return found


def _keyed(value: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for part in value.split(";"):
        key, sep, val = part.partition("=")
        if sep and key.strip().upper() not in out:
            out[key.strip().upper()] = val.strip()
    return out


def _contract_columns(templates: list[str]) -> dict[str, Any]:
    from tools.contract import template_contract
    from tools.template_completeness import _registry
    pinned = any("@" in t for t in templates)
    contract = template_contract(list(templates), registry=None if pinned else _registry())
    return {c.name.lower(): c for c in contract.columns}


def ontology_structural(table: Table, templates: list[str]) -> dict[str, Any]:
    specs = _contract_columns(templates)
    checked = valid = unchecked = 0
    problems: list[str] = []
    for header, kind, inner in table.headers:
        spec = specs.get(header)
        if spec is None:
            continue
        allowed = _prefixes(spec.ontologies, inner)
        keyed_form = spec.value_form.startswith("NT=<name>;AC=")
        bare_ontology = kind == "characteristics" and spec.value_form == "bare value" and bool(allowed)
        if not (keyed_form or bare_ontology):
            continue
        values = {v.strip() for row in table.rows for v in table.cells(row, header)}
        values = {v for v in values if v and v.lower() not in _SENTINELS and v.lower() not in _WRONG_RESERVED_LOWER}
        for value in sorted(values):
            if bare_ontology:
                if "AC=" in value.upper() or "NT=" in value.upper():
                    checked += 1
                    problems.append(f"{header}: '{value}' carries NT=/AC=; characteristics take the bare label")
                else:
                    unchecked += 1
                continue
            checked += 1
            fields = _keyed(value)
            problem = None
            nt, ac = fields.get("NT", ""), fields.get("AC", "")
            m = _ACCESSION.match(ac)
            if not nt or not ac:
                problem = "needs both NT= and AC="
            elif not m:
                problem = f"AC={ac} is not PREFIX:ID"
            elif allowed and m.group(1).upper() not in allowed:
                problem = f"AC={ac} is not from {', '.join(sorted(allowed))}"
            elif inner == "modification parameters" and m.group(1).upper() == "UNIMOD":
                known = UNIMOD_KNOWN.get(ac.upper())
                if known and known.lower() != nt.lower():
                    from tools.hallucination import _modification_label_matches
                    if not _modification_label_matches(nt, known, ac):
                        problem = f"{ac} is {known}, not {nt}"
            if problem:
                problems.append(f"{header}: '{value}' {problem}")
            else:
                valid += 1
    return {"value": _r(valid / checked) if checked else None, "mode": "structural", "checked": checked,
            "valid": valid, "unchecked": unchecked, "problems": problems[:MAX_LISTED],
            "problems_total": len(problems)}


def ontology_ols(report) -> dict[str, Any]:
    if report is None:
        return {"value": None, "mode": "ols", "checked": 0, "valid": 0, "unchecked": 0, "problems": [],
                "problems_total": 0, "reason": "sdrf-tools check failed"}
    # The report's lists overlap (a term OLS resolves can also be from the wrong ontology): classify each
    # (column, accession or label) once, as invalid when any issue names it.
    def key(column: str, accession: str | None, label: str | None) -> tuple[str, str]:
        return (column, (accession or label or "").strip().upper())
    bad = ({key(h.column, h.accession, h.label) for h in report.hallucinated}
           | {key(m.column, m.accession, None) for m in report.mismatched}
           | {key(w.column, w.accession, w.label) for w in report.wrong_ontology}
           | {key(u.column, u.wrong_accession, None) for u in report.unimod_swaps})
    good = {key(v.column, v.accession, v.label) for v in report.verified} - bad
    valid = len(good)
    checked = len(good | bad)
    problems = ([f"{h.column}: {h.accession} '{h.label}' not found" for h in report.hallucinated]
                + [f"{m.column}: expected '{m.expected_label}', got '{m.actual_label}'" for m in report.mismatched]
                + [f"{w.column}: '{w.label}' from the wrong ontology" for w in report.wrong_ontology]
                + [f"{s.column}: {s.wrong_accession} is not {s.wrong_name_for_accession}" for s in report.unimod_swaps])
    return {"value": _r(valid / checked) if checked else None, "mode": "ols", "checked": checked, "valid": valid,
            "unchecked": len(report.unverified), "problems": problems[:MAX_LISTED], "problems_total": len(problems)}


# ---------------------------------------------------------------------------
# Design
# ---------------------------------------------------------------------------

def _duplicates(keys: list[tuple[str, ...]]) -> int:
    seen: dict[tuple[str, ...], int] = {}
    for k in keys:
        seen[k] = seen.get(k, 0) + 1
    return sum(c - 1 for c in seen.values() if c > 1)


def design_checks(table: Table) -> dict[str, Any]:
    checks: list[dict[str, Any]] = []
    rows = table.rows
    missing_key = [c for c in ROW_KEY if c not in table.keys]
    dup = _duplicates([tuple(table.first(r, c) for c in ROW_KEY) for r in rows])
    checks.append({"name": "row_uniqueness", "passed": dup == 0 if rows else None,
                   "detail": f"{dup} row(s) repeat the key ({', '.join(ROW_KEY)})"
                   + (f"; absent: {', '.join(missing_key)}" if missing_key else "")})
    factors = table.factor_columns
    if not rows:
        checks.append({"name": "factor_values_vary", "passed": None, "detail": "no data rows"})
    elif not factors:
        checks.append({"name": "factor_values_vary", "passed": None, "detail": "no factor value column"})
    else:
        constant = [f for f in factors
                    if len({v.strip().lower() for r in rows for v in table.cells(r, f)
                            if _usable(v) and v.strip().lower() != "not applicable"}) < 2]
        checks.append({"name": "factor_values_vary", "passed": not constant,
                       "detail": ("constant: " + ", ".join(constant)) if constant else
                       f"{len(factors)} factor value column(s) vary"})
    if not rows:
        checks.append({"name": "runs_have_source_name", "passed": None, "detail": "no data rows"})
        checks.append({"name": "one_row_per_run_and_channel", "passed": None, "detail": "no data rows"})
    elif "comment[data file]" not in table.keys:
        checks.append({"name": "runs_have_source_name", "passed": False, "detail": "no comment[data file] column"})
        checks.append({"name": "one_row_per_run_and_channel", "passed": None, "detail": "no comment[data file] column"})
    else:
        with_file = [r for r in rows if _usable(table.first(r, "comment[data file]"))]
        orphan = sum(1 for r in with_file if not _usable(table.first(r, "source name")))
        checks.append({"name": "runs_have_source_name", "passed": orphan == 0,
                       "detail": f"{orphan} row(s) with a data file and no source name"})
        dup = _duplicates([(table.first(r, "comment[data file]"), table.first(r, "comment[label]"))
                           for r in with_file])
        checks.append({"name": "one_row_per_run_and_channel", "passed": dup == 0,
                       "detail": f"{dup} row(s) repeat (comment[data file], comment[label])"})
    applied = [c["passed"] for c in checks if c["passed"] is not None]
    return {"value": all(applied) if applied else None, "checks": checks}


# ---------------------------------------------------------------------------
# Evidence and reserved words
# ---------------------------------------------------------------------------

def _no_manifest(reason: str) -> dict[str, Any]:
    return {"value": None, "reason": reason}


def evidence_coverage(path: str, table: Table, manifest_path: Path) -> dict[str, Any]:
    from tools.manifest_coverage import ManifestError, check_coverage
    try:
        report = check_coverage(path, manifest_path)
    except ManifestError as e:
        return _no_manifest(str(e))
    def count(columns: list[str]) -> int:
        return sum(1 for column in columns for r in table.rows for v in table.cells(r, column)
                   if v.strip() and v.strip().lower() not in _SENTINELS)
    # Decided per lower-cased header: Table pools the case variants of a header, while check_coverage
    # lists each spelling; a header counts as covered when a claim covers any of its spellings.
    covered_names = list(dict.fromkeys(c.strip().lower() for c in report.covered))
    gap_names = [g for g in dict.fromkeys(g.column.strip().lower() for g in report.gaps) if g not in covered_names]
    covered = count(covered_names)
    gaps = count(gap_names)
    total = covered + gaps
    return {"value": _r(covered / total) if total else None, "values": total, "covered_values": covered,
            "covered_columns": len(covered_names), "gap_columns": gap_names}


def _list(value: Any) -> list[Any]:
    return value if isinstance(value, list) else []


def evidence_primary(manifest: dict[str, Any]) -> dict[str, Any]:
    # Shapes the schema rejects (sources: 1, a non-string id) are read as absent: schema-check owns the shape.
    kinds = {s.get("id"): (s.get("kind") if isinstance(s.get("kind"), str) else None)
             for s in _list(manifest.get("sources")) if isinstance(s, dict) and isinstance(s.get("id"), str)}
    claims = [c for c in _list(manifest.get("claims")) if isinstance(c, dict)]
    primary = inferred = secondary = unknown = 0
    for claim in claims:
        cited = [kinds.get(sid) for sid in _list(claim.get("source_ids")) if isinstance(sid, str)]
        scope = claim.get("scope") if isinstance(claim.get("scope"), dict) else {}
        if scope.get("basis") == "inferred":
            inferred += 1
        elif any(k in PRIMARY_SOURCE_KINDS for k in cited):
            primary += 1
        elif cited and all(k in SECONDARY_SOURCE_KINDS for k in cited):
            secondary += 1
        else:
            unknown += 1
    n = len(claims)
    return {"value": _r(primary / n) if n else None, "claims": n, "primary": primary, "inferred": inferred,
            "secondary_only": secondary, "unknown_kind": unknown, "primary_kinds": list(PRIMARY_SOURCE_KINDS)}


def _texts(items: Any) -> list[str]:
    if not isinstance(items, list):
        return []
    out = []
    for item in items:
        out.append(item if isinstance(item, str) else json.dumps(item, ensure_ascii=False))
    return [re.sub(r"\s*([\[\]])\s*", r"\1", re.sub(r"\s+", " ", t.lower())) for t in out]


def _named(header: str, inner: str, texts: list[str], others: Iterable[str] = ()) -> bool:
    """Whether a text names the column: its header, or its inner name as whole words. A longer column
    name that contains the inner name ('organism part' for 'organism') does not count. A heuristic."""
    plain = re.sub(r"\s*([\[\]])\s*", r"\1", header)
    if not inner:
        return any(plain in t for t in texts)
    vocabulary = set(others) | set(COLUMN_ONTOLOGY_MAP) | _CLASS_INNERS
    longer = [o for o in vocabulary if o != inner and inner in o]
    word = re.compile(r"(?<![a-z0-9])" + re.escape(inner) + r"(?![a-z0-9])")
    for t in texts:
        if plain in t:
            return True
        for o in sorted(longer, key=len, reverse=True):
            t = t.replace(o, " ")
        if word.search(t):
            return True
    return False


def reserved_not_available(table: Table, manifest: dict[str, Any] | None) -> dict[str, Any]:
    total = na = explained = 0
    texts = None if manifest is None else _texts(manifest.get("limitations")) + _texts(manifest.get("uncertainties"))
    per_column: dict[str, int] = {}
    inners = [i for _, _, i in table.headers]
    for header, _, inner in table.headers:
        n_col = 0
        for row in table.rows:
            for v in table.cells(row, header):
                total += 1
                if v.strip().lower() == "not available":
                    n_col += 1
        if n_col:
            per_column[header] = n_col
            na += n_col
            if texts is not None and _named(header, inner, texts, inners):
                explained += n_col
    for row in table.rows:  # columns with an empty header: data cells no column name can explain
        for k in table.blank_keys:
            total += 1
            if row.get(k, "").strip().lower() == "not available":
                na += 1
                per_column["(empty header)"] = per_column.get("(empty header)", 0) + 1
    out: dict[str, Any] = {
        "value": _r(na / total) if total else None, "cells": total, "not_available": na,
        "columns": per_column,
        "explained": explained if texts is not None else None,
        "explained_share": (_r(explained / na) if na else None) if texts is not None else None,
    }
    if texts is None:
        out["reason"] = "no evidence manifest: explained_share not computed"
    return out


# ---------------------------------------------------------------------------
# Report
# ---------------------------------------------------------------------------

def default_manifest(sdrf: str | Path) -> Path:
    from tools.provenance import evidence_path_for
    return evidence_path_for(sdrf)


def compute(path: str | Path, templates: list[str] | None = None, manifest: str | Path | None = None,
            ols: bool = False, parse_sdrf: bool = True) -> dict[str, Any]:
    """The report for the SDRF at `path`. Every metric reads the files several times (the table,
    completeness, the validators, coverage), so each input is read once into a private snapshot and all
    metrics and digests come from the snapshot: an edit while qc runs cannot mix two versions."""
    import tempfile
    path = str(path)
    if not Path(path).is_file():
        raise QCError(f"no such file: {path}")
    manifest_path = Path(manifest) if manifest else default_manifest(path)
    if manifest and not manifest_path.is_file():
        raise QCError(f"evidence manifest not found: {manifest_path}")
    with tempfile.TemporaryDirectory(prefix="sdrf-qc-") as tmp:
        snap = Path(tmp) / Path(path).name
        snap.write_bytes(Path(path).read_bytes())
        snap_manifest: Path | None = None
        if manifest_path.is_file():
            snap_manifest = Path(tmp) / ("manifest-" + manifest_path.name)
            snap_manifest.write_bytes(manifest_path.read_bytes())
        report = _compute(str(snap), templates, snap_manifest, ols, parse_sdrf)
    report["artifact"] = path
    if report["evidence_manifest"] is not None:
        report["evidence_manifest"]["path"] = str(manifest_path)
    return report


def _compute(path: str, templates: list[str] | None, manifest_path: Path | None, ols: bool,
             parse_sdrf: bool) -> dict[str, Any]:
    from tools.line_endings import content_digest
    from tools.provenance import sdrf_digest
    digest = sdrf_digest(path)
    table = Table.read(path)
    metrics, info = _completeness_metrics(path, templates)
    names = [t["name"] for t in info["templates"]] if not templates else list(templates)
    metrics["reanalysis.identification"] = reanalysis(table, "identification")
    metrics["reanalysis.quantification"] = reanalysis(table, "quantification")
    check, hreport = _check_validation(path, ols)
    metrics["validation"] = validation(check, run_parse_sdrf(path, names, ols, parse_sdrf))
    metrics["ontology.valid"] = ontology_ols(hreport) if ols else ontology_structural(table, names)
    metrics["design.checks"] = design_checks(table)

    manifest_doc: dict[str, Any] | None = None
    manifest_info: dict[str, Any] | None = None
    if manifest_path is not None:
        try:
            raw = manifest_path.read_bytes()
            manifest_doc = json.loads(raw.decode("utf-8-sig"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as e:
            raise QCError(f"cannot read evidence manifest {manifest_path}: {e}") from e
        if not isinstance(manifest_doc, dict):
            raise QCError(f"evidence manifest {manifest_path} is not a JSON object")
        bound = manifest_doc.get("artifact_sha256")
        manifest_info = {"path": str(manifest_path), "sha256": content_digest(raw),
                         # does the manifest say it describes this SDRF? null when it names no digest
                         "describes_artifact": (bound == digest) if isinstance(bound, str) else None}
    if manifest_doc is None:
        metrics["evidence.coverage"] = _no_manifest("no evidence manifest")
        metrics["evidence.primary"] = _no_manifest("no evidence manifest")
    else:
        assert manifest_path is not None
        metrics["evidence.coverage"] = evidence_coverage(path, table, manifest_path)
        metrics["evidence.primary"] = evidence_primary(manifest_doc)
    metrics["reserved.not_available"] = reserved_not_available(table, manifest_doc)

    return {
        "schema_version": SCHEMA_VERSION,
        "metric_version": METRIC_VERSION,
        "artifact": path,
        "artifact_sha256": digest,
        "rows": info["rows"],
        "templates_source": info["templates_source"],
        "templates": info["templates"],
        "evidence_manifest": manifest_info,
        "options": {"ols": ols, "parse_sdrf": parse_sdrf},
        "metrics": {name: metrics[name] for name in METRIC_NAMES},
    }


METRIC_NAMES = (
    "completeness", "completeness.acquisition", "completeness.phenotype",
    "reanalysis.identification", "reanalysis.quantification",
    "validation", "ontology.valid", "design.checks",
    "evidence.coverage", "evidence.primary", "reserved.not_available",
)


# ---------------------------------------------------------------------------
# Survival: the share of an agent's values a later curated version kept
# ---------------------------------------------------------------------------

def _survival_rows(old: list[list[str]], new: list[list[str]], old_at: dict[tuple[str, int], int],
                   new_at: dict[tuple[str, int], int]) -> list[tuple[list[str] | None, list[str] | None]]:
    """(agent row, curated row) pairs; None where one side has no partner. Rows are matched in stages:
    first by data file and label when both sides have a label column, so that removing one channel of a
    multiplexed file keeps the other channels matched by identity; then the rows left over by data file
    (and occurrence), as `provenance diff` matches them. Rows still left over on both sides are paired
    in file order when both sides have the same number left, so a corrected data file name compares the
    row's other cells instead of counting the whole row as removed. Without a data file column on both
    sides, rows are matched by position."""
    from tools.provenance import DATA_FILE, LABEL, _row_keys
    by_position = DATA_FILE not in old_at or DATA_FILE not in new_at
    pairs: list[tuple[list[str] | None, list[str] | None]] = []
    old_left, new_left = old[1:], new[1:]

    def match(old_rows: list[list[str]], new_rows: list[list[str]], by_label: bool):
        o_at, n_at = ({}, {}) if by_position else (old_at, new_at)
        o = dict(zip(_row_keys([old[0], *old_rows], o_at, by_label), old_rows))
        n = dict(zip(_row_keys([new[0], *new_rows], n_at, by_label), new_rows))
        pairs.extend((row, n[key]) for key, row in o.items() if key in n)
        return ([row for key, row in o.items() if key not in n], [row for key, row in n.items() if key not in o])

    if not by_position and LABEL in old_at and LABEL in new_at:
        old_left, new_left = match(old_left, new_left, True)
    old_left, new_left = match(old_left, new_left, False)
    if len(old_left) == len(new_left):
        return pairs + list(zip(old_left, new_left))
    return pairs + [(row, None) for row in old_left] + [(None, row) for row in new_left]


def survival(agent: str | Path, curated: str | Path) -> dict[str, Any]:
    """`survival/1` of the agent version `agent` against the later curated version `curated`."""
    from tools.provenance import ProvenanceInputError, _cell, _column_keys, _read_table, sdrf_digest
    for path in (agent, curated):
        if not Path(path).is_file():
            raise QCError(f"no such file: {path}")
    try:
        old, new = _read_table(Path(agent)), _read_table(Path(curated))
    except ProvenanceInputError as e:
        raise QCError(str(e)) from e
    if not old or not new:
        raise QCError("cannot compare an empty SDRF")
    old_keys, new_keys = _column_keys(old[0]), _column_keys(new[0])
    old_at = {key: c for c, key in enumerate(old_keys)}
    new_at = {key: c for c, key in enumerate(new_keys)}
    names = {**dict(zip(new_keys, new[0])), **dict(zip(old_keys, old[0]))}
    columns = old_keys + [key for key in new_keys if key not in old_at]

    def is_value(value: str | None) -> bool:
        return value is not None and bool(value.strip()) and value.strip().lower() != "not available"

    values = changed = removed = filled = added = 0
    per_column: dict[str, int] = {}
    for old_row, new_row in _survival_rows(old, new, old_at, new_at):
        for key in columns:
            was, now = _cell(old_row, old_at.get(key)), _cell(new_row, new_at.get(key))
            if is_value(was):
                values += 1
                if now is not None and now.strip() == was.strip():
                    continue  # kept (surrounding space aside)
                changed += 1
                removed += now is None
                per_column[names[key]] = per_column.get(names[key], 0) + 1
            elif was is not None and was.strip().lower() == "not available":
                filled += is_value(now)
            else:
                added += is_value(now)
    return {
        "schema_version": SURVIVAL_SCHEMA_VERSION,
        "metric_version": SURVIVAL_VERSION,
        "agent": str(agent), "agent_sha256": sdrf_digest(agent),
        "curated": str(curated), "curated_sha256": sdrf_digest(curated),
        "value": _r((values - changed) / values) if values else None,
        "values": values, "unchanged": values - changed, "changed": changed,
        "removed": removed,
        "not_available_filled": filled,
        "cells_added": added,
        "changed_by_column": dict(sorted(per_column.items(), key=lambda item: (-item[1], item[0].strip().lower()))),
    }


def survival_main(agent: str, curated: str, as_json: bool = False) -> int:
    """Exit 0 when the share was computed, 2 when it could not be."""
    try:
        report = survival(agent, curated)
    except (QCError, OSError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    if as_json:
        print(json.dumps(report, indent=1, ensure_ascii=False))
        return 0
    print(f"{curated} kept {report['unchanged']} of {report['values']} value(s) of {agent}: "
          f"survival ({report['metric_version']}) {_show(report['value'])}")
    print(f"  changed {report['changed']} (in removed rows or columns: {report['removed']}); "
          f"not available filled: {report['not_available_filled']}; cells added: {report['cells_added']}")
    for name, n in list(report["changed_by_column"].items())[:MAX_LISTED]:
        print(f"    {name}: {n}")
    return 0


def _show(value: Any) -> str:
    if value is None:
        return "-"
    if isinstance(value, bool):
        return "pass" if value else "FAIL"
    return f"{value:.3f}"


def render_text(report: dict[str, Any]) -> str:
    m = report["metrics"]
    tmpl = ", ".join(f"{t['name']} v{t['version']}" for t in report["templates"])
    lines = [(f"{report['artifact']}: QC ({report['metric_version']}), {report['rows']} row(s), "
              f"sha256 {report['artifact_sha256'][:12]}"),
             f"  templates ({report['templates_source']}): {tmpl}"]
    ev = report["evidence_manifest"]
    if ev and ev["describes_artifact"] is False:
        lines.append(f"  warning: {ev['path']} has an artifact_sha256 of another SDRF version")
    for name in METRIC_NAMES:
        metric = m[name]
        extra = ""
        if name == "validation":
            extra = (f"  check {metric['check']['status']}, parse_sdrf {metric['parse_sdrf']['status']}"
                     + (f" ({metric['parse_sdrf']['errors']} error(s))" if metric["parse_sdrf"].get("errors") else ""))
            if metric["parse_sdrf"].get("pins_not_honoured"):
                extra += (" [parse_sdrf validated its shipped templates, not "
                          + ", ".join(metric["parse_sdrf"]["pins_not_honoured"]) + "]")
        elif name == "ontology.valid":
            extra = f"  {metric['mode']}: {metric['valid']}/{metric['checked']} valid, {metric['unchecked']} unchecked"
        elif name == "design.checks":
            failed = [c["name"] for c in metric["checks"] if c["passed"] is False]
            extra = f"  failed: {', '.join(failed)}" if failed else ""
        elif name.startswith("reanalysis."):
            extra = f"  {metric['rows_complete']}/{metric['rows']} rows"
        elif name == "evidence.primary" and metric.get("unknown_kind"):
            extra = f"  {metric['unknown_kind']} claim(s) cite no known source kind"
        elif name == "reserved.not_available" and metric.get("explained_share") is not None:
            extra = f"  explained {metric['explained_share']:.3f}"
        elif metric.get("reason"):
            extra = f"  ({metric['reason']})"
        lines.append(f"  {name:<27} {_show(metric['value'])}{extra}")
    for name in ("ontology.valid",):
        for p in m[name].get("problems", []):
            lines.append(f"    {name}: {p}")
    for c in m["design.checks"]["checks"]:
        if c["passed"] is False:
            lines.append(f"    design: {c['name']}: {c['detail']}")
    return "\n".join(lines)


def main(path: str, templates: list[str] | None = None, manifest: str | None = None, ols: bool = False,
         parse_sdrf: bool = True, as_json: bool = False, out: str | None = None) -> int:
    """Exit 0 when the report was computed (whatever its values), 2 when it could not be."""
    try:
        report = compute(path, templates, manifest, ols=ols, parse_sdrf=parse_sdrf)
    except (QCError, OSError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    text = json.dumps(report, indent=1, ensure_ascii=False)
    if out:
        inputs = [Path(path)] + ([Path(report["evidence_manifest"]["path"])] if report["evidence_manifest"] else [])
        target = Path(out).resolve()
        if any(target == p.resolve() for p in inputs):
            print(f"error: -o {out} is an input of this report; write the report elsewhere", file=sys.stderr)
            return 2
        try:
            Path(out).write_text(text + "\n", encoding="utf-8")
        except OSError as e:
            print(f"error: cannot write {out}: {e}", file=sys.stderr)
            return 2
    if as_json:
        print(text)
    else:
        print(render_text(report))
        if out:
            print(f"  report written to {out}")
    return 0
