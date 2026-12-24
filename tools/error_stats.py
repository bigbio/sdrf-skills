"""Which model makes which errors: attribute every review finding and every corrected value of a corpus of
provenance records to the entry that wrote it (`sdrf-tools provenance errors`).

The unit is the file (one record), not the cell: a wrong instrument in 3,000 rows is one error of one file.
Two kinds of evidence are kept apart, because they answer different questions:

* findings - what a reviewer reported, and what became of it (`FINDING_STATES`). Only `confirmed` and
  `acted-on` count as errors; the rest is an opinion nobody acted on.
* corrections - the values a later `revise` or `manual-edit` changed, by kind (`CORRECTION_KINDS`). They need no
  finding. A `bulk-update` is counted apart: it applies a new convention to files that were right before.

An error belongs to the last entry before it that wrote the column: an `annotate` entry writes every column, a
`revise`, `manual-edit` or `bulk-update` the columns in its `changes`. Content that starts with an `import` has no
known author. People are one group: this measures annotation runs, not colleagues.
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
    column_name,
    effective_resolutions,
    load_json,
    record_errors,
)

#: What became of a finding. `acted-on`: a later entry addresses it without saying how it ended.
#: `column-changed`: nothing addresses it, but a later entry changed a column it names.
FINDING_STATES = ("confirmed", "acted-on", "column-changed", "reported", "deferred", "rejected")
#: The states that count as an error of the producer.
ERROR_STATES = ("confirmed", "acted-on")
_STATE_OF = {"fixed": "confirmed", "set-not-available": "confirmed", "addressed": "acted-on",
             "deferred": "deferred", "rejected": "rejected"}
#: How a later entry changed a value. `not recorded`: the entry is older than changes.values.
CORRECTION_KINDS = ("column added", "column removed", "column renamed", "filled", "replaced", "withdrawn",
                    "not recorded")
_WRITES = ("revise", "manual-edit", "bulk-update")
_CORRECTS = ("revise", "manual-edit")
UNKNOWN_ORIGIN = "origin not recorded (imported)"
PERSON = "a person"
_COLUMN = re.compile(r"(?:characteristics|comment|factor value)\s*\[[^\]]+\]|\b(?:source name|assay name|technology type)\b",
                     re.IGNORECASE)


def producer_label(entry: dict[str, Any]) -> str:
    """The model that wrote the entry; without one, the agent or pipeline name says who it was."""
    actor = entry["actor"]
    if entry["step"] == "import":
        return UNKNOWN_ORIGIN
    if actor["kind"] == "human":
        return PERSON
    model = actor.get("model")
    if model and model != "unknown":
        return model
    return f"{actor['name']} (model not recorded)" if actor["kind"] == "agent" else actor["name"]


def columns_named(text: str) -> list[str]:
    """The SDRF columns a finding's location names, normalised, each once."""
    return list(dict.fromkeys(column_name(re.sub(r"\s*\[\s*", "[", m)) for m in _COLUMN.findall(text)))


def _changed_columns(entry: dict[str, Any]) -> set[str]:
    return {column_name(c) for c in entry.get("changes", {}).get("columns", [])}


def writer(entries: list[dict[str, Any]], before: int, column: str | None) -> dict[str, Any]:
    """The entry whose version of `column` the content held just before entry `before`. Without a column (a finding
    on the manifest or on the whole file): the last entry that wrote anything."""
    for entry in reversed(entries[:before]):
        if entry["step"] in ("annotate", "import"):
            return entry
        if entry["step"] in _WRITES and (column is None or column in _changed_columns(entry)):
            return entry
    return entries[0]


def correction_kind(group: dict[str, Any]) -> str | None:
    """The kind of one changes.values group; None for the cells of an added or removed column, whose header counts."""
    old, new = group.get("from"), group.get("to")
    if group.get("header"):
        return "column added" if old is None else "column removed" if new is None else "column renamed"
    if old is None or new is None:
        return None
    was, is_ = old.strip().lower() in RESERVED_WORDS, new.strip().lower() in RESERVED_WORDS
    return "filled" if was and not is_ else "withdrawn" if is_ and not was else "replaced"


@dataclass
class ModelErrors:
    """What the corpus says about the content one model wrote. Every count is a number of files unless it says findings."""
    model: str
    #: Files whose first content this model wrote.
    files: int = 0
    #: Reviewer label -> verdict of the first review of those files.
    first_review: dict[str, Counter[str]] = field(default_factory=lambda: defaultdict(Counter))
    #: State -> number of findings.
    findings: Counter[str] = field(default_factory=Counter)
    #: Severity / error class -> number of findings that are errors.
    severities: Counter[str] = field(default_factory=Counter)
    classes: Counter[str] = field(default_factory=Counter)
    #: Column (or "(manifest, record or whole file)") -> files with an error finding on it.
    finding_columns: dict[str, set[str]] = field(default_factory=lambda: defaultdict(set))
    #: (column, kind) -> files.
    corrections: dict[tuple[str, str], set[str]] = field(default_factory=lambda: defaultdict(set))
    #: (column, from, to) of replaced, filled and withdrawn values -> files.
    values: dict[tuple[str, str, str], set[str]] = field(default_factory=lambda: defaultdict(set))
    #: Files a bulk-update changed (not errors).
    bulk_updated: set[str] = field(default_factory=set)

    @property
    def errors(self) -> int:
        return sum(self.findings[s] for s in ERROR_STATES)

    def to_dict(self, top: int | None = None) -> dict[str, Any]:
        columns: dict[str, Counter[str]] = defaultdict(Counter)
        for (column, kind), files in self.corrections.items():
            columns[column][kind] = len(files)
        touched = {c: len(set().union(*(f for (x, _), f in self.corrections.items() if x == c))) for c in columns}
        ranked = sorted(columns, key=lambda c: (-touched[c], c))[:top]
        return {
            "model": self.model,
            "files": self.files,
            "first_review": {r: dict(sorted(v.items())) for r, v in
                             sorted(self.first_review.items(), key=lambda x: (-sum(x[1].values()), x[0]))},
            "findings": {s: self.findings[s] for s in FINDING_STATES if self.findings[s]},
            "error_findings": self.errors,
            "error_findings_by_severity": _ranked(self.severities),
            "error_findings_by_class": _ranked(self.classes),
            "files_with_error_finding_by_column": _ranked(
                Counter({c: len(f) for c, f in self.finding_columns.items()}), top),
            "files_corrected_by_column": {c: {"files": touched[c],
                                              **{k: columns[c][k] for k in CORRECTION_KINDS if columns[c][k]}}
                                          for c in ranked},
            "corrected_values": [{"column": c, "from": a, "to": b, "files": len(f)} for (c, a, b), f in
                                 sorted(self.values.items(), key=lambda x: (-len(x[1]), x[0]))[:top]],
            "files_bulk_updated": len(self.bulk_updated),
        }


def _ranked(counts: Counter[str], top: int | None = None) -> dict[str, int]:
    return dict(sorted(((k, v) for k, v in counts.items() if v), key=lambda x: (-x[1], x[0]))[:top])


def _main_reviewer(m: ModelErrors) -> str:
    counts = Counter({reviewer: sum(v.values()) for reviewer, v in m.first_review.items()})
    if not counts:
        return "no review"
    reviewer, n = min(counts.items(), key=lambda x: (-x[1], x[0]))
    return reviewer + (f" ({n} of {sum(counts.values())})" if len(counts) > 1 else "")


WHOLE_FILE = "(manifest, record or whole file)"


@dataclass
class ErrorStats:
    models: dict[str, ModelErrors] = field(default_factory=dict)
    records: int = 0
    invalid: dict[str, list[str]] = field(default_factory=dict)

    def of(self, model: str) -> ModelErrors:
        return self.models.setdefault(model, ModelErrors(model))

    def add(self, path: str, record: dict[str, Any]) -> None:
        """Attribute the findings and corrections of one record."""
        self.records += 1
        entries = record["entries"]
        first = self.of(producer_label(entries[0]))
        first.files += 1
        review = next((e for e in entries if e["step"] == "review"), None)
        if review:
            first.first_review[producer_label(review)][review["review"]["verdict"]] += 1
        for (i, k), resolution in effective_resolutions(record).items():
            finding = entries[i]["review"]["findings"][k]
            named = columns_named(finding["location"])
            state = _STATE_OF.get(resolution, "reported")
            if state == "reported" and any(set(named) & _changed_columns(e) for e in entries[i + 1:]
                                           if e["step"] in _CORRECTS):
                state = "column-changed"
            # One finding counts once per model, also when it names several columns of that model.
            blamed: dict[str, list[str]] = defaultdict(list)
            for column in named or [None]:
                blamed[producer_label(writer(entries, i, column))].append(column or WHOLE_FILE)
            for model, columns in blamed.items():
                stats = self.of(model)
                stats.findings[state] += 1
                if state in ERROR_STATES:
                    stats.severities[finding["severity"].strip().lower()] += 1
                    stats.classes[finding.get("error_class", UNCLASSIFIED)] += 1
                    for column in columns:
                        stats.finding_columns[column].add(path)
        for i, entry in enumerate(entries):
            if entry["step"] == "bulk-update":
                self.of(producer_label(writer(entries, i, None))).bulk_updated.add(path)
            if entry["step"] not in _CORRECTS or "changes" not in entry:
                continue
            changes = entry["changes"]
            if "values" not in changes:
                for column in _changed_columns(entry):
                    self.of(producer_label(writer(entries, i, column))).corrections[(column, "not recorded")].add(path)
                continue
            for group in changes["values"]:
                kind = correction_kind(group)
                if kind is None:
                    continue
                column = column_name(group["column"])
                stats = self.of(producer_label(writer(entries, i, column)))
                stats.corrections[(column, kind)].add(path)
                if kind in ("filled", "replaced", "withdrawn"):
                    stats.values[(column, group["from"], group["to"])].add(path)

    def ranked(self, model: str | None = None, min_files: int = 0) -> list[ModelErrors]:
        return [m for m in sorted(self.models.values(), key=lambda m: (-m.files, -m.errors, m.model))
                if m.files >= min_files and (model is None or model.lower() in m.model.lower())]

    def to_dict(self, model: str | None = None, min_files: int = 0, top: int | None = None) -> dict[str, Any]:
        return {"records": self.records, "invalid": self.invalid,
                "models": [m.to_dict(top) for m in self.ranked(model, min_files)]}

    def render(self, model: str | None = None, min_files: int = 0, top: int = 10) -> str:
        shown = self.ranked(model, min_files)
        note = ("Error findings: a later entry fixed the finding (confirmed) or addressed it (acted-on). Compare two models "
                "only under the same reviewer: a stricter reviewer finds more, and a format gate finds none.")
        title = f"Errors per producing model, over {self.records} provenance record(s); counts are files unless they say findings."
        lines = [title, note, ""]
        head = ("files", "first review failed", "findings", "error findings", "per file", "blocker+important",
                "model; first reviewer")
        rows = []
        for m in shown:
            verdicts = Counter[str]()
            for v in m.first_review.values():
                verdicts.update(v)
            reviewed = sum(verdicts.values())
            rows.append((str(m.files), f"{verdicts['FAIL']} of {reviewed}" if reviewed else "-",
                         str(sum(m.findings.values())), str(m.errors),
                         f"{m.errors / m.files:.2f}" if m.files else "-",
                         str(sum(n for s, n in m.severities.items() if s != "minor")),
                         f"{m.model}; {_main_reviewer(m)}"))
        width = [max(len(r[c]) for r in [head, *rows]) for c in range(len(head) - 1)]
        for row in [head, *rows]:
            lines.append("  ".join(cell.rjust(width[c]) for c, cell in enumerate(row[:-1])) + "  " + row[-1])
        for m in shown:
            d = m.to_dict(top)
            if not (d["findings"] or d["files_corrected_by_column"]):
                continue
            lines += ["", f"{m.model}: {m.files} file(s)"]
            for reviewer, verdicts in list(d["first_review"].items())[:3]:
                lines.append(f"  first review by {reviewer}: " + ", ".join(f"{v} {n}" for v, n in verdicts.items()))
            if d["findings"]:
                lines.append("  findings: " + ", ".join(f"{s} {n}" for s, n in d["findings"].items()))
            for key, title in (("error_findings_by_severity", "error findings by severity"),
                               ("error_findings_by_class", "error findings by class"),
                               ("files_with_error_finding_by_column", "files with an error finding, by column")):
                if d[key]:
                    lines.append(f"  {title}: " + ", ".join(f"{k} {n}" for k, n in d[key].items()))
            if d["files_corrected_by_column"]:
                lines.append("  files corrected later, by column:")
                lines += [f"    {v['files']} {c} (" + ", ".join(f"{k} {n}" for k, n in v.items() if k != "files") + ")"
                          for c, v in d["files_corrected_by_column"].items()]
            if d["corrected_values"]:
                lines.append("  most frequent corrected values:")
                lines += [f"    {v['files']} {v['column']}: {v['from']} -> {v['to']}" for v in d["corrected_values"]]
            if d["files_bulk_updated"]:
                lines.append(f"  changed by a bulk update (a new convention, not counted as errors): {d['files_bulk_updated']}")
        lines += [f"\n{path}: not counted, {len(errors)} problem(s): {errors[0]}" for path, errors in self.invalid.items()]
        return "\n".join(lines)

    @property
    def exit_code(self) -> int:
        return 1 if self.invalid or not self.records else 0


def collect(paths: Iterable[str | Path]) -> ErrorStats:
    """Read records, given as files or as directories searched recursively for *.provenance.json."""
    stats = ErrorStats()
    for path in map(Path, paths):
        for file in sorted(path.rglob("*" + RECORD_SUFFIX)) if path.is_dir() else [path]:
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
