"""Which model makes which errors: attribute every review finding and every corrected value of a corpus of
provenance records to the entry that wrote it (`sdrf-tools provenance errors`).

The unit is the file (one record): a wrong instrument in 3,000 rows is one error of one file, and an error that
three review rounds report is still one file. Two kinds of evidence are kept apart:

* findings - what a reviewer reported, and what became of it (`FINDING_STATES`). A finding is an error of the
  producer when a later entry says it was fixed, or addresses it and changed a column it names. That an entry only
  lists a finding under `addresses` proves nothing: some pipelines list every finding of the review.
* corrections - the values a later `revise` or `manual-edit` changed, by kind (`CORRECTION_KINDS`). They need no
  finding. A `bulk-update` is counted apart: it applies a new convention to files that were right before.

An error belongs to the last entry before it that wrote the column. An `annotate` entry writes every column, unless
it changed nothing or lists its columns; every other step writes the columns in its `changes`. Content that was there
before the record starts (an `import`, or a first entry that corrects a published file) has no known author. People
are one group: this measures annotation runs, not colleagues.
"""
from __future__ import annotations

import re
from collections import Counter, defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from tools.json_schema import RESERVED_WORDS
from tools.provenance import (
    RECORD_SUFFIX,
    UNCLASSIFIED,
    ProvenanceInputError,
    _finding_position,
    column_name,
    effective_resolutions,
    load_json,
    record_errors,
)

#: What became of a finding.
FINDING_STATES = {
    "fixed": "a later entry says it was fixed or set to not available",
    "corrected": "a later entry addresses it, without saying how it ended, and changed a column it names",
    "addressed": "a later entry addresses it, but changed no column it names",
    "column-changed": "nothing addresses it, but a later entry changed a column it names",
    "reported": "nothing in the record acts on it",
    "deferred": "a later entry deferred it",
    "rejected": "a later entry rejected it",
}
#: The states that count as an error of the producer.
ERROR_STATES = ("fixed", "corrected")
#: The error class whose findings say that the SDRF value stands.
RECORD_CLASS = "record"
#: How a later entry changed a column. `not recorded`: the entry has no changes.values, or left the values out.
CORRECTION_KINDS = ("column added", "column removed", "column renamed", "value added", "value removed", "filled",
                    "replaced", "withdrawn", "rows added", "rows removed", "not recorded")
_CORRECTS = ("revise", "manual-edit")
UNKNOWN_ORIGIN = "origin not recorded"
PERSON = "a person"
WHOLE_FILE = "(manifest, record or whole file)"
ROWS = "(rows)"
_COLUMN = re.compile(r"(?:characteristics|comment|factor value)\s*\[[^\]]+\]|\b(?:source name|assay name|technology type)\b",
                     re.IGNORECASE)

_Pair = tuple["str | None", "str | None"]


def producer_label(entry: dict[str, Any] | None) -> str:
    """Who wrote the entry: the model, spelled one way; without one, the name of the agent or pipeline."""
    if entry is None or entry["step"] == "import":
        return UNKNOWN_ORIGIN
    actor = entry["actor"]
    if actor["kind"] == "human":
        return PERSON
    model = actor.get("model")
    if model and model != "unknown":
        return re.sub(r"\s+", "-", model.strip().lower())
    return f"{actor['name']} (model not recorded)" if actor["kind"] == "agent" else actor["name"]


def columns_named(text: str) -> list[str]:
    """The SDRF columns a finding's location names, normalised, each once; placeholders such as `comment[...]` are none."""
    names = (column_name(re.sub(r"\s*\[\s*", "[", m)) for m in _COLUMN.findall(text))
    return list(dict.fromkeys(n for n in names if "..." not in n and "|" not in n and "…" not in n and "*" not in n))


def _changed_columns(entry: dict[str, Any]) -> set[str]:
    return {column_name(c) for c in entry.get("changes", {}).get("columns", [])}


def _wrote(entry: dict[str, Any], column: str | None) -> bool:
    """Whether the entry wrote `column`; None asks for anything but a stamp."""
    step = entry["step"]
    if step == "review":
        return False
    if step == "import" or entry["sha256_before"] is None:
        return True
    if step == "annotate" and "changes" not in entry:
        return entry["sha256_before"] != entry["sha256_after"]
    if column is None:
        return step != "stamp" and bool(_changed_columns(entry))
    return column in _changed_columns(entry)


def writer(entries: list[dict[str, Any]], before: int, column: str | None) -> dict[str, Any] | None:
    """The entry whose version of `column` the content held just before entry `before`; None when the column was
    there before the record starts. Without a column: the last entry that wrote anything."""
    return next((e for e in reversed(entries[:before]) if _wrote(e, column)), None)


def _reserved(value: str) -> bool:
    return value.strip().lower() in RESERVED_WORDS


def corrections(entry: dict[str, Any]) -> tuple[dict[str, set[str]], dict[str, set[_Pair]]]:
    """(column -> kinds, column -> (from, to) pairs) of one revise or manual-edit entry. The values of a repeated
    column are compared as a set, so one modification inserted before another is one added value."""
    changes = entry.get("changes", {})
    kinds: dict[str, set[str]] = defaultdict(set)
    pairs: dict[str, set[_Pair]] = defaultdict(set)
    if "values" not in changes:
        return {c: {"not recorded"} for c in _changed_columns(entry)}, {}
    headers = {(column_name(g["column"]), g.get("occurrence", 0)) for g in changes["values"]
               if g.get("header") and None in (g["from"], g["to"])}
    left_out = {column_name(b["column"]) for b in changes.get("omitted", [])
                if (column_name(b["column"]), b.get("occurrence", 0)) not in headers}
    old: dict[str, Counter[str]] = defaultdict(Counter)
    new: dict[str, Counter[str]] = defaultdict(Counter)
    for group in changes["values"]:
        column, was, now = column_name(group["column"]), group["from"], group["to"]
        repeated = "occurrence" in group
        if group.get("header"):
            if not repeated:
                kinds[column].add("column added" if was is None else "column removed" if now is None else "column renamed")
        elif None in (was, now) and (column, group.get("occurrence", 0)) not in headers:
            kinds[ROWS].add("rows added" if was is None else "rows removed")
        elif repeated:
            for side, value in ((old, was), (new, now)):
                if value is not None and not _reserved(value):
                    side[column][value] += group["cells"]
        elif was is not None and now is not None:
            kinds[column].add("filled" if _reserved(was) and not _reserved(now)
                              else "withdrawn" if _reserved(now) and not _reserved(was) else "replaced")
            pairs[column].add((was, now))
    for column in old.keys() | new.keys():
        gone, come = old[column] - new[column], new[column] - old[column]
        if column in left_out or not (gone or come):
            continue
        kinds[column].add("replaced" if gone and come else "value added" if come else "value removed")
        if gone and come:
            if len(gone) == len(come) == 1:
                pairs[column].add((next(iter(gone)), next(iter(come))))
        else:
            pairs[column] |= {(None, v) for v in come} | {(v, None) for v in gone}
    for column in left_out:
        if not kinds.get(column):
            kinds[column].add("not recorded")
    return {c: k for c, k in kinds.items() if k}, pairs


def _finding_states(record: dict[str, Any]) -> Iterable[tuple[int, dict[str, Any], str, list[str]]]:
    """(entry index, finding, state, the columns it is about) for every finding. When the entry that acts on a
    finding changed some of the columns it names, it is about those: the others only say which rows are meant."""
    entries = record["entries"]
    acted: dict[tuple[int, int], dict[str, Any]] = {}
    for entry in entries:
        for address in entry.get("addresses", []):
            target = address["entry"]
            if 0 <= target < len(entries) and entries[target]["step"] == "review":
                position = _finding_position(entries[target]["review"]["findings"], address["finding"])
                if position is not None:
                    acted.setdefault((target, position), entry)
    for (i, k), resolution in effective_resolutions(record).items():
        finding = entries[i]["review"]["findings"][k]
        named = columns_named(finding["location"])
        by = acted.get((i, k))
        changed = [c for c in named if by is not None and c in _changed_columns(by)]
        if resolution in ("fixed", "set-not-available"):
            state = "fixed"
        elif resolution == "addressed":
            state = "corrected" if changed else "addressed"
        elif resolution == "open":
            later = set().union(*(_changed_columns(e) for e in entries[i + 1:] if e["step"] in _CORRECTS))
            state = "column-changed" if later & set(named) else "reported"
        else:
            state = resolution
        yield i, finding, state, changed or named


@dataclass
class ModelErrors:
    """What the corpus says about the content one model wrote. Sets hold record paths."""
    model: str
    #: Files whose first content this model wrote.
    files: set[str] = field(default_factory=set)
    #: Reviewer -> verdict of the first review of those files, when nothing changed them before it.
    first_review: dict[str, Counter[str]] = field(default_factory=lambda: defaultdict(Counter))
    #: Its files with a FAIL review that lists no finding: what was wrong is not in the record.
    failed_without_findings: set[str] = field(default_factory=set)
    #: State -> number of findings, without class `record`.
    findings: Counter[str] = field(default_factory=Counter)
    #: Findings of class `record` that were acted on: the SDRF value stood.
    record_findings: int = 0
    severities: Counter[str] = field(default_factory=Counter)
    classes: Counter[str] = field(default_factory=Counter)
    #: Column -> files with an error finding about it.
    finding_columns: dict[str, set[str]] = field(default_factory=lambda: defaultdict(set))
    #: (column, kind) -> files.
    corrections: dict[tuple[str, str], set[str]] = field(default_factory=lambda: defaultdict(set))
    #: (column, from, to) -> files.
    values: dict[tuple[str, str | None, str | None], set[str]] = field(default_factory=lambda: defaultdict(set))
    #: Files a bulk update changed (not errors).
    bulk_updated: set[str] = field(default_factory=set)

    @property
    def error_files(self) -> set[str]:
        return set().union(*self.finding_columns.values())

    @property
    def corrected_files(self) -> set[str]:
        return set().union(*self.corrections.values())

    @property
    def files_with_an_error(self) -> set[str]:
        """Its own files with an error finding or a correction: the numerator that belongs to `files`."""
        return (self.error_files | self.corrected_files) & self.files

    def to_dict(self, top: int | None = None) -> dict[str, Any]:
        by_column: dict[str, dict[str, set[str]]] = defaultdict(dict)
        for (column, kind), files in self.corrections.items():
            by_column[column][kind] = files
        touched = {c: len(set().union(*k.values())) for c, k in by_column.items()}
        own = self.files_with_an_error
        return {
            "model": self.model,
            "files": len(self.files),
            "files_with_an_error": len(own),
            "files_with_an_error_share": round(len(own) / len(self.files), 4) if self.files else None,
            "files_with_an_error_finding": len(self.error_files & self.files),
            "files_corrected": len(self.corrected_files & self.files),
            "files_with_an_error_started_by_others": len((self.error_files | self.corrected_files) - self.files),
            "files_failed_without_findings": len(self.failed_without_findings),
            "first_review": {r: dict(sorted(v.items())) for r, v in
                             sorted(self.first_review.items(), key=lambda x: (-sum(x[1].values()), x[0]))},
            "findings": {s: self.findings[s] for s in FINDING_STATES if self.findings[s]},
            "record_findings": self.record_findings,
            "error_findings_by_severity": _ranked(self.severities),
            "error_findings_by_class": _ranked(self.classes),
            "files_with_an_error_finding_by_column": _ranked(
                Counter({c: len(f) for c, f in self.finding_columns.items()}), top),
            "files_corrected_by_column": {
                c: {"files": touched[c], **{k: len(by_column[c][k]) for k in CORRECTION_KINDS if k in by_column[c]}}
                for c in sorted(by_column, key=lambda c: (-touched[c], c))[:top]},
            "corrected_values": [
                {"column": c, "from": a, "to": b, "files": len(f)} for (c, a, b), f in
                sorted(self.values.items(), key=lambda x: (-len(x[1]), x[0][0], x[0][1] or "", x[0][2] or ""))[:top]],
            "files_bulk_updated": len(self.bulk_updated),
        }


def _ranked(counts: Counter[str], top: int | None = None) -> dict[str, int]:
    return dict(sorted(((k, v) for k, v in counts.items() if v), key=lambda x: (-x[1], x[0]))[:top])


def _joined(counts: dict[str, int]) -> str:
    return ", ".join(f"{k} {n}" for k, n in counts.items())


NOTE = ("A file has an error when a finding on it was fixed or corrected, or when a later step changed a value. Compare two "
        "models only under the same reviewer: a stricter reviewer finds more, a format gate finds nothing, and content "
        "nobody reviewed looks clean.")


@dataclass
class ErrorStats:
    models: dict[str, ModelErrors] = field(default_factory=dict)
    records: int = 0
    invalid: dict[str, list[str]] = field(default_factory=dict)
    #: Directories without a record.
    empty: list[str] = field(default_factory=list)

    def of(self, model: str) -> ModelErrors:
        return self.models.setdefault(model, ModelErrors(model))

    def add(self, path: str, record: dict[str, Any]) -> None:
        """Attribute the findings and corrections of one record."""
        self.records += 1
        entries = record["entries"]
        starts = entries[0]["step"] == "import" or entries[0]["sha256_before"] is None or (
            entries[0]["step"] == "annotate" and "changes" not in entries[0])
        author = self.of(producer_label(entries[0] if starts else None))
        author.files.add(path)
        reviews = [e for e in entries if e["step"] == "review"]
        if author.model != UNKNOWN_ORIGIN and len(entries) > 1 and entries[1]["step"] == "review":
            author.first_review[producer_label(entries[1])][entries[1]["review"]["verdict"]] += 1
        if any(e["review"]["verdict"] == "FAIL" and not e["review"]["findings"] for e in reviews):
            author.failed_without_findings.add(path)
        for i, finding, state, columns in _finding_states(record):
            # One finding counts once per model, also when it is about several columns of that model.
            blamed: dict[str, list[str]] = defaultdict(list)
            for column in columns or [None]:
                blamed[producer_label(writer(entries, i, column))].append(column or WHOLE_FILE)
            error_class = finding.get("error_class", UNCLASSIFIED)
            for model, theirs in blamed.items():
                stats = self.of(model)
                if error_class == RECORD_CLASS:
                    stats.record_findings += state in ERROR_STATES
                    continue
                stats.findings[state] += 1
                if state in ERROR_STATES:
                    stats.severities[finding["severity"].strip().lower()] += 1
                    stats.classes[error_class] += 1
                    for column in theirs:
                        stats.finding_columns[column].add(path)
        for i, entry in enumerate(entries):
            if entry["step"] == "bulk-update":
                self.of(producer_label(writer(entries, i, None))).bulk_updated.add(path)
            if entry["step"] not in _CORRECTS:
                continue
            kinds, pairs = corrections(entry)
            for column, found in kinds.items():
                stats = self.of(producer_label(writer(entries, i, None if column == ROWS else column)))
                for kind in found:
                    stats.corrections[(column, kind)].add(path)
                for was, now in pairs.get(column, ()):
                    stats.values[(column, was, now)].add(path)

    def ranked(self, model: str | None = None, min_files: int = 0) -> list[ModelErrors]:
        return [m for m in sorted(self.models.values(), key=lambda m: (-len(m.files), -sum(m.findings.values()), m.model))
                if len(m.files) >= min_files and (model is None or model.lower() in m.model)]

    def to_dict(self, model: str | None = None, min_files: int = 0, top: int | None = None) -> dict[str, Any]:
        return {"records": self.records, "note": NOTE, "finding_states": FINDING_STATES, "invalid": self.invalid,
                "empty_directories": self.empty, "models": [m.to_dict(top) for m in self.ranked(model, min_files)]}

    def render(self, model: str | None = None, min_files: int = 0, top: int = 10) -> str:
        shown = self.ranked(model, min_files)
        lines = [f"Errors per producing model over {self.records} provenance record(s), in files unless a line says findings.",
                 NOTE]
        if shown:
            lines += ["", *_table(shown)]
        elif self.models:
            lines += ["", "No model matches --model and --min-files."]
        for m in shown:
            lines += _block(m, top)
        lines += [f"\n{path}: not counted, {len(errors)} problem(s): {errors[0]}" for path, errors in self.invalid.items()]
        lines += [f"\nno *{RECORD_SUFFIX} found under {path}" for path in self.empty]
        return "\n".join(lines)

    @property
    def exit_code(self) -> int:
        return 1 if self.invalid or not self.records else 0


def _table(shown: list[ModelErrors]) -> list[str]:
    rows = [("files", "first review failed", "corrected", "error finding", "either", "share", "model; first reviewer")]
    for m in shown:
        verdicts = sum(m.first_review.values(), Counter())
        reviewers = Counter({r: sum(v.values()) for r, v in m.first_review.items()})
        n = sum(reviewers.values())
        who = "-" if m.model == UNKNOWN_ORIGIN else "nobody" if not n else min(reviewers, key=lambda r: (-reviewers[r], r))
        d = m.to_dict()
        rows.append((str(len(m.files)), f"{verdicts['FAIL']} of {n}" if n else "-", str(d["files_corrected"]),
                     str(d["files_with_an_error_finding"]) + ("*" if m.failed_without_findings else ""),
                     str(d["files_with_an_error"]), f"{100 * len(m.files_with_an_error) / len(m.files):.0f}%" if m.files else "-",
                     f"{m.model}; {who}" + (f" ({reviewers[who]} of {n})" if len(reviewers) > 1 else "")))
    width = [max(len(r[c]) for r in rows) for c in range(len(rows[0]) - 1)]
    lines = ["  ".join(cell.rjust(width[c]) for c, cell in enumerate(row[:-1])) + "  " + row[-1] for row in rows]
    if any(m.failed_without_findings for m in shown):
        lines.append("* some of its failed reviews list no finding, so what they found is not in the record")
    return lines


def _block(m: ModelErrors, top: int) -> list[str]:
    d = m.to_dict(top)
    if not (d["findings"] or d["files_corrected_by_column"]):
        return []
    lines = ["", f"{m.model}: {d['files']} file(s) of its own"]
    if d["files_with_an_error_started_by_others"]:
        lines.append(f"  errors below also come from {d['files_with_an_error_started_by_others']} file(s) others started")
    lines += [f"  first review by {r}: {_joined(v)}" for r, v in list(d["first_review"].items())[:3]]
    if d["files_failed_without_findings"]:
        lines.append(f"  files with a failed review that lists no finding: {d['files_failed_without_findings']}")
    if d["findings"]:
        lines.append(f"  findings: {_joined(d['findings'])}"
                     + (f"; and {d['record_findings']} on the manifest or record only" if d["record_findings"] else ""))
    for key, title in (("error_findings_by_severity", "error findings (fixed, corrected) by severity"),
                       ("error_findings_by_class", "error findings by class"),
                       ("files_with_an_error_finding_by_column", "files with an error finding, by column")):
        if d[key]:
            lines.append(f"  {title}: {_joined(d[key])}")
    if d["files_corrected_by_column"]:
        lines.append("  files corrected later, by column:")
        lines += [f"    {v.pop('files')} {c} ({_joined(v)})" for c, v in d["files_corrected_by_column"].items()]
    if d["corrected_values"]:
        lines.append("  most frequent corrected values:")
        lines += [f"    {v['files']} {v['column']}: "
                  + (f"{v['to']} added" if v["from"] is None else f"{v['from']} removed" if v["to"] is None
                     else f"{v['from']} -> {v['to']}") for v in d["corrected_values"]]
    if d["files_bulk_updated"]:
        lines.append(f"  changed by a bulk update (a new convention, not an error): {d['files_bulk_updated']}")
    return lines


def collect(paths: Iterable[str | Path]) -> ErrorStats:
    """Read records, given as files or as directories searched recursively for *.provenance.json; each file once."""
    stats = ErrorStats()
    seen: set[Path] = set()
    for path in map(Path, paths):
        found = sorted(path.rglob("*" + RECORD_SUFFIX)) if path.is_dir() else [path]
        if not found:
            stats.empty.append(str(path))
        for file in found:
            if file.resolve() in seen:
                continue
            seen.add(file.resolve())
            try:
                record = load_json(file, "provenance record")
            except ProvenanceInputError as exc:
                stats.invalid[str(file)] = [str(exc)]
                continue
            errors = record_errors(record)
            if errors:
                stats.invalid[str(file)] = errors
            else:
                stats.add(str(file), record)
    return stats
