"""Check which SDRF cells each scoped evidence claim resolves to, and whether its value matches them.

`manifest-coverage` marks a column covered when any claim names it in `location`, which is prose:
one claim about one RAW file covered `comment[collision energy]` for all 36 rows of PXD026151
(bigbio/sdrf-skills#240). A claim may now carry a `scope` (one column, plus `all_rows` or a list of
`runs`), and the manifest an `artifact_sha256`. This module resolves each scoped claim to cells,
compares its value with each cell and reports one state per cell. Whether the cited source supports
the value stays the reviewer's question; this check only makes the claim's reach and value exact.

Binding. The scoped claims describe one table: `artifact_sha256` must equal
`review_gate.artifact_digest` of the SDRF (CRLF and lone CR folded to LF). A stale manifest
reports no cell counts, because rows and values may have moved. The tool never refreshes the digest itself.

Run keys. A `runs` entry selects rows by `comment[data file]`, narrowed by `comment[label]` (one
channel) or `all_labels` (every channel, which must then have distinct labels) and by `assay name`
(one run inside an archive). Key values match exactly and case-sensitively, after surrounding
whitespace is stripped from both the manifest value and the SDRF cell. A selector that matches
nothing is `unmatched`; one that matches several rows where one is expected is `ambiguous` and never
widens to all of them. A missing key column, a missing claim column, or `expected_rows` different
from the row count leaves the selector or claim `unresolved`. None of these cover any cell.

Values. A cell matches a claim when both are equal after stripping surrounding whitespace, case
included and units not normalised: `23% NCE` and `23 NCE` are a mismatch, and the SDRF value is the
one checked. A claim may state a reserved word and then matches it literally; a cell holding
`not available` or `not applicable` that a claim with another value resolves to is a mismatch.
Sentinel cells no claim resolves to get no state and are counted separately. A resolved row whose
claim-column cells are all empty is a `mismatch` problem: the evidence states a value the SDRF lacks.
Empty cells take no state, so they appear in the problem list, not in the cell counts.

States per cell, highest first: `conflict` (two unqualified claims, or two claims of one analysis,
give different values), `mismatch`, `claimed` (an unqualified `direct` claim matches), `inferred`
(only unqualified `inferred` claims match), `context_only` (only claims qualified with an analysis
match), `text_only` (no scoped claim resolves the cell, but a claim without scope names the column)
and `unclaimed`. A claim with an analysis never counts as unqualified support: if analysis claims
resolve to a cell and none matches, the cell is a mismatch.

Exempt columns are those of `manifest-coverage` (anchor and SDRF metadata columns). The run-key
columns `comment[data file]`, `comment[file uri]` and `comment[label]` are identity columns: a
claim on them would resolve by the value it then compares, so they get no state here and are left
to `audit-existing --runs`, which checks them against the deposit. A scoped claim on an exempt or
identity column makes the manifest invalid.

Repeated columns (`comment[modification parameters]`): in each resolved row a claim covers the
occurrences equal to its value, and if none is, every occurrence with a value is a mismatch for it.
Different values in different occurrences are not a conflict, because each claim covers only the
occurrences equal to its value; two unqualified claims that land on the same occurrence with
different values are (a claim matching no occurrence lands on all of them). A claim on `characteristics[x]` or
`comment[x]` also covers `factor value[x]` in rows where both cells are equal, and the reverse.

Two checks look across cells, and run only when scope is checked. `mixed_analyses`: in one row,
no single analysis matches every `context_only` cell (the intersection of their matching-analysis
sets is empty), so no analysis supports the row's combination of settings (precursor tolerance from
one search branch, fragment tolerance from another). Three cells matching {x,y}, {y,z} and {x,z}
fail too, although every pair overlaps. `acquisition_conflict`: rows that share a
`comment[data file]` disagree about a setting of the acquisition itself, such as the collision
energy of two TMT channels of one RAW file. Each cell can be claimed and still contradict its
sibling. A file that some `runs` entry selects with `assay_name` is declared by the manifest to hold
several runs (an archive), so its rows are compared per assay name instead: separate runs in one
archive may be acquired differently.

Exit codes: 0 no problem (unclaimed, inferred, text-only and context-only cells are counted, not
failed); 1 stale binding or any problem; 2 unreadable input or an invalid manifest. Unlike
`manifest-coverage`, which treats schema errors as warnings so a draft still gets its gap list, this
command is opt-in and refuses an invalid manifest.
"""

from __future__ import annotations

import json
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import Any

from tools.json_schema import manifest_errors
from tools.manifest_coverage import METADATA_COLUMNS, SENTINELS, _normalise
from tools.review_gate import artifact_digest
from tools.sdrf_parser import _ANCHOR_COLUMNS, parse_sdrf

STATES = ("conflict", "mismatch", "claimed", "inferred", "context_only", "text_only", "unclaimed")
#: States that fail the check (exit 1), next to the problem kinds below.
FAILING_STATES = ("conflict", "mismatch")
PROBLEM_KINDS = (
    "stale", "unresolved", "unmatched", "ambiguous", "mismatch", "conflict", "mixed_analyses",
    "acquisition_conflict",
)

DATA_FILE = "comment[data file]"
LABEL = "comment[label]"
ASSAY_NAME = "assay name"
#: Run-key columns: a claim on them would be circular; `audit-existing --runs` checks them.
IDENTITY_COLUMNS = frozenset({DATA_FILE, "comment[file uri]", LABEL})
#: Settings of one acquisition: rows that share a data file must agree on them.
ACQUISITION_COLUMNS = (
    "comment[instrument]",
    "comment[collision energy]",
    "comment[dissociation method]",
    "comment[precursor mass tolerance]",
    "comment[fragment mass tolerance]",
    "comment[proteomics data acquisition method]",
    "comment[ms2 mass analyzer]",
)


class ScopeInputError(ValueError):
    """The SDRF or the manifest cannot be read."""


def _exempt_reason(name: str) -> str | None:
    """Why a normalised header takes no claim state, or None if it does."""
    if name in _ANCHOR_COLUMNS or name in METADATA_COLUMNS:
        return "it is an anchor or SDRF metadata column, which manifest-coverage exempts"
    if name in IDENTITY_COLUMNS:
        return ("it is a run-key column: the claim would select rows by the value it then compares; "
                "check it against the deposit with `sdrf-tools audit-existing --runs`")
    return None


def _mirrors(name: str) -> list[str]:
    """Normalised headers that copy `name`: factor value[x] <-> characteristics[x] / comment[x]."""
    for prefix in ("characteristics[", "comment["):
        if name.startswith(prefix) and name.endswith("]"):
            return [f"factor value[{name[len(prefix):-1]}]"]
    if name.startswith("factor value[") and name.endswith("]"):
        inner = name[len("factor value["):-1]
        return [f"characteristics[{inner}]", f"comment[{inner}]"]
    return []


@dataclass
class Problem:
    """Something that fails the check. `rows` are 1-based data row numbers."""

    kind: str
    message: str
    claim_ids: list[str] = field(default_factory=list)
    column: str | None = None
    rows: list[int] = field(default_factory=list)
    runs: list[str] = field(default_factory=list)
    details: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind, "message": self.message, "claim_ids": self.claim_ids, "column": self.column,
            "rows": self.rows, "runs": self.runs, "details": self.details,
        }

    def render(self) -> str:
        parts = [f"{self.kind}: {self.message}"]
        if self.claim_ids:
            parts.append(f"claims {', '.join(self.claim_ids)}")
        if self.rows:
            parts.append(f"rows {_ranges(self.rows)}")
        if self.runs:
            shown = ", ".join(self.runs[:5]) + (f" and {len(self.runs) - 5} more" if len(self.runs) > 5 else "")
            parts.append(f"runs {shown}")
        return "; ".join(parts)


@dataclass
class ScopeReport:
    sdrf: str
    manifest: str
    errors: list[str] = field(default_factory=list)
    scope_checked: bool = False
    binding: dict[str, Any] = field(default_factory=dict)
    counts: dict[str, int] | None = None
    columns: dict[str, dict[str, int]] = field(default_factory=dict)
    context: list[dict[str, Any]] = field(default_factory=list)
    identity_columns: list[str] = field(default_factory=list)
    exempt_columns: list[str] = field(default_factory=list)
    problems: list[Problem] = field(default_factory=list)
    duplicates: list[list[str]] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    #: (1-based row, column key) -> state, for callers that need single cells.
    cells: dict[tuple[int, str], str] = field(default_factory=dict)

    @property
    def exit_code(self) -> int:
        if self.errors:
            return 2
        return 1 if self.problems else 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "ok": self.exit_code == 0,
            "exit_code": self.exit_code,
            "sdrf": self.sdrf,
            "manifest": self.manifest,
            "errors": self.errors,
            "scope_checked": self.scope_checked,
            "binding": self.binding,
            "counts": self.counts,
            "columns": self.columns,
            "context_only": self.context,
            "identity_columns": self.identity_columns,
            "exempt_columns": self.exempt_columns,
            "problems": [p.to_dict() for p in self.problems],
            "duplicates": self.duplicates,
            "warnings": self.warnings,
        }

    def render(self) -> str:
        if self.errors:
            lines = [f"Cannot check scope: {len(self.errors)} problem(s) with the input:"]
            lines += [f"  - {e}" for e in self.errors]
            return "\n".join(lines)
        lines = []
        status = self.binding.get("status")
        if status == "ok":
            lines.append("Binding: ok, artifact_sha256 matches the SDRF.")
        elif status == "stale":
            lines.append(
                f"Binding: stale. The manifest's artifact_sha256 is {self.binding['expected']}, the SDRF's digest "
                f"is {self.binding['actual']}. The SDRF changed after the claims were written; no cells counted. "
                "Re-check the claims against the diff before refreshing the digest."
            )
        else:
            lines.append("Scope not checked: no claim has `scope`. The overview below uses `location` only.")
        if self.counts is not None:
            shown = ", ".join(f"{state} {self.counts[state]}" for state in STATES)
            lines.append(f"Cells: {shown}; sentinel {self.counts['sentinel']}.")
            if self.columns:
                lines.append("Per column:")
                for column, counts in self.columns.items():
                    lines.append(f"  {column}: " + ", ".join(f"{s} {n}" for s, n in counts.items()))
        if self.identity_columns:
            lines.append(
                "Identity columns, checked by `sdrf-tools audit-existing --runs`: " + ", ".join(self.identity_columns)
            )
        if self.problems:
            lines.append(f"{len(self.problems)} problem(s):")
            lines += [f"  {p.render()}" for p in self.problems]
        for ids in self.duplicates:
            lines.append(f"info: equivalent duplicate claims {', '.join(ids)} (same column, value, analysis, basis "
                         "and cells)")
        lines += [f"warning: {w}" for w in self.warnings]
        if self.scope_checked and not self.problems:
            lines.append("No problem found. Whether the cited sources support each value is the reviewer's question.")
        return "\n".join(lines)


def _ranges(rows: list[int]) -> str:
    """1,2,3,5 -> '1-3, 5'."""
    out: list[str] = []
    start = prev = None
    for row in sorted(set(rows)):
        if start is None:
            start = prev = row
        elif row == prev + 1:
            prev = row
        else:
            out.append(f"{start}-{prev}" if prev != start else f"{start}")
            start = prev = row
    if start is not None:
        out.append(f"{start}-{prev}" if prev != start else f"{start}")
    return ", ".join(out)


@dataclass(frozen=True)
class _Hit:
    claim_id: str
    value: str
    analysis: str | None
    basis: str
    match: bool


def scope_rule_errors(manifest: dict[str, Any]) -> list[str]:
    """Scoped claims on a column that takes no claim state. Needs no SDRF: it depends on the header."""
    errors = []
    for index, claim in enumerate(manifest["claims"]):
        scope = claim.get("scope")
        if scope is None:
            continue
        reason = _exempt_reason(_normalise(scope["column"]))
        if reason:
            errors.append(f"claims[{index}].scope.column '{scope['column']}' cannot be scoped: {reason}")
    return errors


def _load(sdrf_path: str | Path, manifest_path: str | Path):
    try:
        manifest = json.loads(Path(manifest_path).read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ScopeInputError(f"cannot read evidence manifest {manifest_path}: {exc}") from exc
    path = Path(sdrf_path)
    if not path.is_file():
        raise ScopeInputError(f"SDRF file not found: {sdrf_path}")
    try:
        sdrf = parse_sdrf(path)
    except (OSError, UnicodeDecodeError, ValueError) as exc:
        raise ScopeInputError(f"cannot read SDRF {sdrf_path}: {exc}") from exc
    return sdrf, manifest


def check_scope(sdrf_path: str | Path, manifest_path: str | Path) -> ScopeReport:
    report = ScopeReport(sdrf=str(sdrf_path), manifest=str(manifest_path))
    try:
        sdrf, manifest = _load(sdrf_path, manifest_path)
    except ScopeInputError as exc:
        report.errors.append(str(exc))
        return report
    report.errors = manifest_errors(manifest)
    if report.errors:
        return report
    report.errors = scope_rule_errors(manifest)
    if report.errors:
        return report
    _Checker(sdrf, manifest, Path(sdrf_path), report).run()
    return report


class _Checker:
    def __init__(self, sdrf, manifest: dict[str, Any], sdrf_path: Path, report: ScopeReport):
        self.sdrf = sdrf
        self.manifest = manifest
        self.path = sdrf_path
        self.report = report
        self.rows = sdrf.rows
        # normalised header -> column keys in file order (several for a repeated column)
        self.groups: dict[str, list[str]] = defaultdict(list)
        self.display: dict[str, str] = {}
        for index, column in enumerate(sdrf.columns):
            name = _normalise(column.raw_name)
            self.groups[name].append(sdrf.key_for_column(index))
            self.display.setdefault(name, column.raw_name)
        self.hits: dict[tuple[int, str], list[_Hit]] = defaultdict(list)
        self.claims = manifest["claims"]
        self.scoped = [c for c in self.claims if "scope" in c]
        # row -> (column, analyses whose claims match) of its context_only cells, for mixed_analyses
        self.context_cells: dict[int, list[tuple[str, set[str]]]] = defaultdict(list)
        # data file -> rows, built once so selectors cost O(matched rows) rather than O(all rows)
        self.rows_by_file: dict[str, list[int]] = defaultdict(list)
        if DATA_FILE in self.groups:
            data_key = self.groups[DATA_FILE][0]
            for row in range(len(self.rows)):
                self.rows_by_file[self.cell(row, data_key)].append(row)

    # -- helpers ---------------------------------------------------------------------------------

    def cell(self, row: int, key: str) -> str:
        return self.rows[row][key].strip()

    def run_key(self, row: int) -> str:
        parts = []
        for name, shown in ((DATA_FILE, ""), (LABEL, "label="), (ASSAY_NAME, "assay name=")):
            keys = self.groups.get(name)
            if keys:
                parts.append(shown + self.cell(row, keys[0]))
        return " ".join(parts) if parts else f"row {row + 1}"

    def problem(self, kind: str, message: str, **kwargs) -> None:
        rows = kwargs.get("rows")
        if rows and "runs" not in kwargs:
            kwargs["runs"] = list(dict.fromkeys(self.run_key(r - 1) for r in rows))
        if rows:
            kwargs["rows"] = sorted(set(rows))
        self.report.problems.append(Problem(kind=kind, message=message, **kwargs))

    # -- main ------------------------------------------------------------------------------------

    def run(self) -> None:
        report = self.report
        report.scope_checked = bool(self.scoped)
        for name in self.groups:
            if name in IDENTITY_COLUMNS:
                report.identity_columns.append(self.display[name])
            elif _exempt_reason(name):
                report.exempt_columns.append(self.display[name])
        if not self.scoped:
            report.binding = {"status": "not_checked"}
            self.count_cells()
            return
        expected = self.manifest["artifact_sha256"]
        actual = artifact_digest(self.path)
        report.binding = {"status": "ok" if actual == expected else "stale", "expected": expected, "actual": actual}
        artifact_name = PurePosixPath(self.manifest["artifact"].replace("\\", "/")).name
        if artifact_name != self.path.name:
            report.warnings.append(
                f"the manifest describes '{self.manifest['artifact']}', but the SDRF checked is named "
                f"'{self.path.name}'; the digest decides the binding"
            )
        if actual != expected:
            self.problem("stale", "artifact_sha256 does not match the SDRF; no cells were counted")
            return
        resolved: dict[int, frozenset] = {}
        for index, claim in enumerate(self.claims):
            if "scope" in claim:
                resolved[index] = self.resolve(claim)
        self.count_cells()
        self.check_mixed_analyses()
        self.check_acquisition()
        self.find_duplicates(resolved)

    # -- resolving claims ------------------------------------------------------------------------

    def select_rows(self, claim: dict[str, Any]) -> list[int]:
        scope, claim_id = claim["scope"], claim["id"]
        n_rows = len(self.rows)
        if scope.get("all_rows"):
            if scope["expected_rows"] != n_rows:
                self.problem(
                    "unresolved",
                    f"expected_rows is {scope['expected_rows']}, but the SDRF has {n_rows} data rows; "
                    "review the added or removed rows, then update the claim",
                    claim_ids=[claim_id], column=scope["column"],
                )
                return []
            return list(range(n_rows))
        selected: dict[int, None] = {}
        for index, run in enumerate(scope["runs"]):
            selected.update(dict.fromkeys(self.select_run(claim_id, scope["column"], index, run)))
        return list(selected)

    def select_run(self, claim_id: str, column: str, index: int, run: dict[str, Any]) -> list[int]:
        where = f"runs[{index}] {json.dumps(run, sort_keys=True)}"
        needed = [(DATA_FILE, "data_file")]
        if "label" in run or "all_labels" in run:
            needed.append((LABEL, "label"))
        if "assay_name" in run:
            needed.append((ASSAY_NAME, "assay_name"))
        for name, _ in needed:
            if name not in self.groups:
                self.problem("unresolved", f"{where}: the SDRF has no {name} column",
                             claim_ids=[claim_id], column=column, runs=[run["data_file"]])
                return []
        keys = {name: self.groups[name][0] for name, _ in needed}
        label = run["label"].strip() if "label" in run else None
        assay_name = run["assay_name"].strip() if "assay_name" in run else None
        rows = [
            r for r in self.rows_by_file.get(run["data_file"].strip(), [])
            if (label is None or self.cell(r, keys[LABEL]) == label)
            and (assay_name is None or self.cell(r, keys[ASSAY_NAME]) == assay_name)
        ]
        if not rows:
            self.problem("unmatched", f"{where} matches no row (values match exactly and case-sensitively)",
                         claim_ids=[claim_id], column=column, runs=[run["data_file"]])
            return []
        if "all_labels" in run:
            labels = [self.cell(r, keys[LABEL]) for r in rows]
            if "" in labels or len(set(labels)) != len(labels):
                self.problem("ambiguous", f"{where}: all_labels needs distinct, non-empty labels in the matched rows",
                             claim_ids=[claim_id], column=column, rows=[r + 1 for r in rows])
                return []
            return rows
        if len(rows) > 1:
            self.problem(
                "ambiguous",
                f"{where} matches {len(rows)} rows where one is expected; add label, all_labels or assay_name",
                claim_ids=[claim_id], column=column, rows=[r + 1 for r in rows],
            )
            return []
        return rows

    def resolve(self, claim: dict[str, Any]) -> frozenset:
        """Record the claim's hits; return the cells it resolves to."""
        scope = claim["scope"]
        name = _normalise(scope["column"])
        keys = self.groups.get(name)
        if not keys:
            self.problem("unresolved", f"the SDRF has no column {scope['column']}",
                         claim_ids=[claim["id"]], column=scope["column"])
            return frozenset()
        rows = self.select_rows(claim)
        value = claim["value"].strip()

        def make(match: bool) -> _Hit:
            return _Hit(claim["id"], value, scope.get("analysis"), scope["basis"], match)

        mirror_keys = [] if len(keys) > 1 else [
            mirror[0] for mirror in (self.groups.get(m) for m in _mirrors(name)) if mirror and len(mirror) == 1
        ]
        cells: set[tuple[int, str]] = set()
        empty: list[int] = []
        for row in rows:
            valued = [k for k in keys if self.cell(row, k)]
            if not valued:
                empty.append(row + 1)
                continue
            equal = [k for k in valued if self.cell(row, k) == value]
            for key in equal or valued:
                self.hits[(row, key)].append(make(bool(equal)))
                cells.add((row, key))
            for mirror in mirror_keys:
                mirror_value = self.cell(row, mirror)
                if mirror_value and mirror_value == self.cell(row, keys[0]):
                    self.hits[(row, mirror)].append(make(mirror_value == value))
                    cells.add((row, mirror))
        if empty:
            self.problem(
                "mismatch",
                f"{self.display[name]}: SDRF cell is empty; {claim['id']} says '{value}'"
                + (f" for analysis {scope['analysis']}" if scope.get("analysis") else ""),
                claim_ids=[claim["id"]], column=self.display[name], rows=empty,
            )
        return frozenset(cells)

    # -- states ----------------------------------------------------------------------------------

    @staticmethod
    def state(hits: list[_Hit]) -> tuple[str, set[str], set[str]]:
        """State of one cell, with the analyses whose claims match and differ."""
        plain = [h for h in hits if h.analysis is None]
        qualified = [h for h in hits if h.analysis is not None]
        matching = {h.analysis for h in qualified if h.match}
        differing = {h.analysis for h in qualified if not h.match} - matching
        values: dict[str | None, set[str]] = defaultdict(set)
        for hit in hits:
            values[hit.analysis].add(hit.value)
        if any(len(v) > 1 for v in values.values()):
            return "conflict", matching, differing
        if any(not h.match for h in plain) or (qualified and not matching):
            return "mismatch", matching, differing
        if plain:
            return ("claimed" if any(h.basis == "direct" for h in plain) else "inferred"), matching, differing
        return "context_only", matching, differing

    def count_cells(self) -> None:
        report = self.report
        counts = {state: 0 for state in STATES}
        counts["sentinel"] = 0
        text_locations = [_normalise(c["location"]) for c in self.claims if "scope" not in c]
        failing: dict[tuple[str, str, tuple[str, ...]], dict[str, Any]] = {}
        context: dict[tuple[str, tuple[str, ...], tuple[str, ...]], list[int]] = {}
        for name, keys in self.groups.items():
            if _exempt_reason(name):
                continue
            named_in_text = any(c in loc for c in [name, *_mirrors(name)] for loc in text_locations)
            column_counts = {state: 0 for state in STATES}
            column_counts["sentinel"] = 0
            for key in keys:
                for row in range(len(self.rows)):
                    value = self.cell(row, key)
                    if not value:
                        continue
                    hits = self.hits.get((row, key), [])
                    if not hits:
                        state = "sentinel" if value.lower() in SENTINELS else (
                            "text_only" if named_in_text else "unclaimed")
                    else:
                        state, matching, differing = self.state(hits)
                        if state in FAILING_STATES:
                            ids = tuple(dict.fromkeys(h.claim_id for h in hits))
                            entry = failing.setdefault((state, self.display[name], ids), {"rows": set(), "cells": set()})
                            entry["rows"].add(row + 1)
                            entry["cells"].add(value)
                            entry["claims"] = {h.claim_id: [h.value, h.analysis] for h in hits}
                        elif state == "context_only":
                            context.setdefault((self.display[name], tuple(sorted(matching)),
                                                tuple(sorted(differing))), set()).add(row + 1)
                            self.context_cells[row].append((self.display[name], matching))
                    column_counts[state] += 1
                    counts[state] += 1
                    if state != "sentinel":
                        report.cells[(row + 1, key)] = state
            shown = {state: n for state, n in column_counts.items() if n}
            if shown:
                report.columns[self.display[name]] = shown
        report.counts = counts
        for (state, column, ids), entry in failing.items():
            said = "; ".join(f"{cid} says '{v}'" + (f" for analysis {a}" if a else "")
                             for cid, (v, a) in entry["claims"].items())
            message = (f"{column}: SDRF has {', '.join(repr(v) for v in sorted(entry['cells']))}; {said}")
            if state == "conflict":
                message = f"{column}: claims for the same cells and analysis give different values; {said}"
            self.problem(state, message, claim_ids=list(ids), column=column, rows=sorted(entry["rows"]))
        report.context = [
            {"column": column, "matching_analyses": list(m), "differing_analyses": list(d), "rows": sorted(rows)}
            for (column, m, d), rows in context.items()
        ]

    # -- cross-cell checks -----------------------------------------------------------------------

    def check_mixed_analyses(self) -> None:
        for row, cells in sorted(self.context_cells.items()):
            if len(cells) < 2 or set.intersection(*(analyses for _, analyses in cells)):
                continue
            # Every context_only cell of the row, merged per column (a repeated column has several).
            merged: dict[str, set[str]] = {}
            for column, analyses in cells:
                merged.setdefault(column, set(analyses)).intersection_update(analyses)
            shown = "; ".join(f"{c} matches {', '.join(sorted(a)) or 'no common analysis'}"
                              for c, a in merged.items())
            self.problem(
                "mixed_analyses",
                f"no single analysis supports this row's combination of values: {shown}",
                column=", ".join(merged), rows=[row + 1],
                details={"analyses": {c: sorted(a) for c, a in merged.items()}},
            )

    def check_acquisition(self) -> None:
        data_keys = self.groups.get(DATA_FILE)
        if not data_keys:
            return
        # Files the manifest declares to hold several runs: a runs entry selects them by assay name.
        archives = {
            run["data_file"].strip() for claim in self.scoped for run in claim["scope"].get("runs", [])
            if "assay_name" in run
        }
        assay_keys = self.groups.get(ASSAY_NAME)
        by_file: dict[tuple[str, str], list[int]] = defaultdict(list)
        for row in range(len(self.rows)):
            data_file = self.cell(row, data_keys[0])
            if data_file:
                run = self.cell(row, assay_keys[0]) if assay_keys and data_file in archives else ""
                by_file[(data_file, run)].append(row)
        for name in ACQUISITION_COLUMNS:
            keys = self.groups.get(name)
            if not keys:
                continue
            for (data_file, run), rows in by_file.items():
                if len(rows) < 2:
                    continue
                values = {row: tuple(self.cell(row, k) for k in keys) for row in rows}
                if len(set(values.values())) > 1:
                    distinct = sorted({" | ".join(v) for v in values.values()})
                    self.problem(
                        "acquisition_conflict",
                        f"rows of {data_file}{f' (assay name {run})' if run else ''} disagree on {self.display[name]}: "
                        + ", ".join(repr(v) for v in distinct),
                        column=self.display[name], rows=[r + 1 for r in rows], runs=[data_file],
                        details={"values": distinct},
                    )

    def find_duplicates(self, resolved: dict[int, frozenset]) -> None:
        groups: dict[tuple, list[str]] = defaultdict(list)
        for index, cells in resolved.items():
            if not cells:
                continue
            claim = self.claims[index]
            scope = claim["scope"]
            key = (_normalise(scope["column"]), claim["value"].strip(), scope.get("analysis"), scope["basis"], cells)
            groups[key].append(claim["id"])
        self.report.duplicates = [ids for ids in groups.values() if len(ids) > 1]


def digest(path: str | Path) -> str:
    """`artifact_digest` of an SDRF, for writing artifact_sha256 or a provenance record outside git.
    Plain `sha256sum` differs on a CRLF checkout; this folds CRLF and a lone CR to LF as the review
    gate does."""
    path = Path(path)
    if not path.is_file():
        raise ScopeInputError(f"file not found: {path}")
    return artifact_digest(path)
