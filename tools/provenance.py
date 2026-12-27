"""Provenance records: the append-only history of one SDRF, published next to it.

An SDRF on its own says nothing about how it came about: which model produced it, which model
reviewed it, how many review rounds it took, and which findings were fixed. The review gate's
receipts live under the git directory of the producing checkout and are lost when the file is
contributed. The provenance record keeps that history in a file that travels with the SDRF:
``<stem>.provenance.json`` next to ``<stem>.sdrf.tsv`` (and ``<stem>.evidence.json``).

Each entry is one step (annotate, review, revise, stamp, manual-edit, import, bulk-update) with
its actor and the content digest of the SDRF before and after the step (``artifact_digest``, CRLF
and lone CR folded to LF, as review receipts and ``artifact_sha256`` use). The digests chain the
entries, so `check` can tell whether the record describes the file on disk and whether an update only appended
to the record it replaces. The record states facts for counting; it is not a quality score, and
what an entry says about its actor (model, independence) is declared by whoever wrote it.

`stamp` entries may change only ``source name`` and ``comment[sdrf annotation tool]`` (compared
without regard to case or surrounding space, as SDRF headers are). That is declared in
``changes.columns``, not verified: the record holds digests, not the file before the step.
``append --diff-from`` computes ``changes`` from the earlier file when the caller has it. A stamp
after the review leaves the evidence manifest bound to the reviewed content, so `check` accepts an
``artifact_sha256`` from anywhere in a trailing run of stamp entries.

A person may correct a reviewed or published SDRF later (for instance after feedback from the
original authors) with one ``manual-edit`` entry by ``actor.kind`` ``human``: ``append`` then moves
the evidence manifest's ``artifact_sha256`` to the new digest, and ``check --require-review``
accepts the edit without a new review entry, because the pull request's review by a maintainer is
its review. Such content is reported as having a person's edits that no review entry covers, and `summary`
does not count it as independently reviewed. Agent and pipeline changes still need a review.
When that edit is the first entry of a published SDRF with no sidecars, ``append`` starts the record
from ``--diff-from`` and writes a minimal evidence manifest (the pull request description as its
source, one claim per changed column quoting ``--note``, ids ``correction-1`` ...).

Why a value changed is recorded per change (schema_version 2; records with schema_version 1 stay
valid, and ``append`` raises them to 2 without touching their entries). Every entry ``append``
writes has ``entry_version`` 2. With ``--diff-from``, a changing step records ``changes.values``:
the changed cells grouped by column and old and new value (``value_groups``, capped at 20 groups
per column and 100 per entry, the rest counted in ``changes.omitted``), so the values add up to
``cells_changed``. Each group may carry a ``reason`` (a finding of an earlier review, a claim of
the evidence manifest, a rule id, a note), else the entry's ``changes.reason`` applies. A revise,
bulk-update or manual-edit needs a reason for every group. ``check`` recomputes the values when
the version before the entry is at hand (``--base-sdrf`` with one changing entry added, or
``--diff-from``), and ``summary`` groups the changed cells by reason (the decision trail).

An entry may carry a ``qc`` block (schema_version 3; ``append --qc <report.json>``): the metric values of
``sdrf-tools qc`` for the entry's ``sha256_after``, so the entries of one record form a QC series that
``summary`` prints. ``append`` validates the report against tools/schemas/qc-report.schema.json and
refuses one whose ``artifact_sha256`` is not the digest of the SDRF it records; it never computes the
metrics itself (that needs the template registry, which this module must not import).

A finding may carry an ``error_class`` (schema_version 4; ``ERROR_CLASSES`` in tools/json_schema.py), copied
from the review report: how the value went wrong, as opposed to ``category``, what the finding is about.
``summary`` counts the classes per resolution, findings without one as ``unclassified``. A class is what the
reviewer claimed; a finding is a confirmed error only once a later entry resolves it as ``fixed`` or
``set-not-available``.

This module is stdlib-only, like the review gate, so the check runs in a CI job that installed
the package with ``--no-deps``: it imports only the standard library, ``tools.json_schema``,
``tools.line_endings`` and ``tools.review_gate`` (and the stdlib-only modules ``manifest_errors`` loads when it runs).
"""

from __future__ import annotations

import csv
import io
import json
import os
import re
import tempfile
from collections import Counter, defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from tools.json_schema import load_schema, manifest_errors, schema_errors
from tools.line_endings import content_digest, fold_line_endings
from tools.review_gate import DELETED_DIGEST, artifact_digest

#: The schema_version `append` writes. Records with schema_version 1 stay valid.
SCHEMA_VERSION = 2
#: The entry_version of every entry `append` writes: the values and reasons rules apply to it.
ENTRY_VERSION = 2
#: The schema_version a record needs once any entry has a qc block.
QC_SCHEMA_VERSION = 3
#: The schema_version a record needs once any finding has an error_class.
ERROR_CLASS_SCHEMA_VERSION = 4
#: How `summary` counts findings without an error_class.
UNCLASSIFIED = "unclassified"
RECORD_SUFFIX = ".provenance.json"
EVIDENCE_SUFFIX = ".evidence.json"
SDRF_SUFFIXES = (".sdrf.tsv", ".sdrf")
STEPS = ("annotate", "review", "revise", "stamp", "manual-edit", "import", "bulk-update")
CHANGING_STEPS = {"revise", "stamp", "manual-edit", "bulk-update"}
STAMP_COLUMNS = {"source name", "comment[sdrf annotation tool]"}
#: Severities `check --require-review` treats as blocking when left open. The review report uses
#: blocker / important / minor; `major` is accepted for findings written by hand.
BLOCKING_SEVERITIES = {"blocker", "important", "major"}
RESOLUTIONS = ("fixed", "set-not-available", "rejected", "deferred", "open")
#: Overrides the clock in `append` (tests, reproducible pipelines). Same format as recorded_at.
NOW_ENV = "SDRF_PROVENANCE_NOW"
_TIME = re.compile(r"^(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2})(?:\.(\d+))?Z$")
_ACCESSION = re.compile(r"^(?:PXD|RPXD|PRD|MSV|IPX|JPST)\d+", re.IGNORECASE)


class ProvenanceInputError(ValueError):
    """A file cannot be read or parsed, or the arguments cannot produce a valid entry."""


# --- paths and loading ----------------------------------------------------------------------------

def stem(sdrf: str | Path) -> str:
    """``PXD1-tmt.sdrf.tsv`` -> ``PXD1-tmt``; the shared stem of the SDRF and its sibling files."""
    name = Path(sdrf).name
    for suffix in SDRF_SUFFIXES:
        if name.lower().endswith(suffix):
            return name[: -len(suffix)]
    return Path(name).stem


def record_path_for(sdrf: str | Path) -> Path:
    return Path(sdrf).with_name(stem(sdrf) + RECORD_SUFFIX)


def evidence_path_for(sdrf: str | Path) -> Path:
    return Path(sdrf).with_name(stem(sdrf) + EVIDENCE_SUFFIX)


def dataset_for(sdrf: str | Path) -> str:
    """The accession in the SDRF's stem, else in its folder name, else the stem itself."""
    path = Path(sdrf)
    for name in (stem(path), path.resolve().parent.name):
        match = _ACCESSION.match(name)
        if match:
            return match.group(0).upper()
    return stem(path)


def load_json(path: str | Path, what: str) -> Any:
    try:
        return json.loads(Path(path).read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ProvenanceInputError(f"cannot read {what} {path}: {exc}") from exc


def sdrf_digest(path: str | Path) -> str:
    if not Path(path).is_file():
        raise ProvenanceInputError(f"SDRF not found (or not a file): {path}")
    try:
        digest = artifact_digest(Path(path))
    except OSError as exc:
        raise ProvenanceInputError(f"cannot read SDRF {path}: {exc}") from exc
    if digest == DELETED_DIGEST:
        raise ProvenanceInputError(f"SDRF not found: {path}")
    return digest


def column_name(header: str) -> str:
    """An SDRF header as compared: case and surrounding space do not matter."""
    return header.strip().lower()


# --- rules ----------------------------------------------------------------------------------------

def parse_time(value: str) -> datetime | None:
    """recorded_at as an aware datetime, or None. Python 3.10's fromisoformat takes neither a Z
    nor fractions of other than 3 or 6 digits, so the fraction is parsed by hand."""
    match = _TIME.match(value) if isinstance(value, str) else None
    if not match:
        return None
    try:
        moment = datetime.strptime(match.group(1), "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc)
    except ValueError:
        return None
    fraction = match.group(2)
    if fraction:
        moment = moment.replace(microsecond=int((fraction + "000000")[:6]))
    return moment


def _finding_position(findings: list[dict[str, Any]], ref: Any) -> int | None:
    """Position of the finding a reference names: an id, or an index into findings."""
    if isinstance(ref, int) and not isinstance(ref, bool):
        return ref if 0 <= ref < len(findings) else None
    for position, finding in enumerate(findings):
        if finding.get("id") == ref:
            return position
    return None


def rule_errors(record: dict[str, Any]) -> list[str]:
    """The rules a JSON Schema cannot state. Call only on a record that passes the schema."""
    errors: list[str] = []
    entries = record["entries"]
    previous_time: datetime | None = None
    marked: int | None = None
    for i, entry in enumerate(entries):
        where = f"entries[{i}]"
        step = entry["step"]
        if "entry_version" in entry:
            if record["schema_version"] < ENTRY_VERSION:
                errors.append(f"{where}.entry_version needs schema_version {ENTRY_VERSION}")
            marked = i if marked is None else marked
            errors.extend(_value_errors(record, i))
        else:
            if marked is not None:
                errors.append(f"{where} has no entry_version, but entries[{marked}] has one; every entry after it "
                              "must have it too")
            extra = sorted({"values", "omitted", "reason"} & set(entry.get("changes", {})))
            if extra:
                errors.append(f"{where}.changes has {', '.join(extra)}, which only an entry with entry_version "
                              f"{ENTRY_VERSION} may have")
        if "qc" in entry:
            if record["schema_version"] < QC_SCHEMA_VERSION:
                errors.append(f"{where}.qc needs schema_version {QC_SCHEMA_VERSION}")
            if entry["qc"]["artifact_sha256"] != entry["sha256_after"]:
                errors.append(f"{where}.qc.artifact_sha256 does not equal its sha256_after; the QC report describes "
                              "another version of the SDRF")
        if record["schema_version"] < ERROR_CLASS_SCHEMA_VERSION:
            errors.extend(f"{where}.review.findings[{k}].error_class needs schema_version {ERROR_CLASS_SCHEMA_VERSION}"
                          for k, finding in enumerate(entry.get("review", {}).get("findings", []))
                          if "error_class" in finding)
        if entry["index"] != i:
            errors.append(f"{where}.index is {entry['index']}; entries must be numbered 0, 1, 2, ... in order")
        moment = parse_time(entry["recorded_at"])
        if moment is None:
            errors.append(f"{where}.recorded_at '{entry['recorded_at']}' is not a valid date and time")
        elif previous_time is not None and moment < previous_time:
            errors.append(f"{where}.recorded_at is earlier than the entry before it")
        if moment is not None:
            previous_time = moment
        before = entry["sha256_before"]
        if i == 0:
            pass
        elif before is None:
            errors.append(f"{where}.sha256_before is null; only the first entry may have no earlier digest")
        elif before != entries[i - 1]["sha256_after"]:
            errors.append(f"{where}.sha256_before does not equal entries[{i - 1}].sha256_after; "
                          "the SDRF changed between the two entries without a record of it")
        if step == "review" and before != entry["sha256_after"]:
            errors.append(f"{where} is a review but sha256_before differs from sha256_after; "
                          "a review does not change the SDRF")
        if step == "import" and i != 0:
            errors.append(f"{where} is an import; only the first entry may be one")
        if step == "stamp":
            extra = sorted({c for c in entry["changes"]["columns"] if column_name(c) not in STAMP_COLUMNS})
            if extra:
                errors.append(f"{where} is a stamp but changes columns other than "
                              f"{' and '.join(sorted(STAMP_COLUMNS))}: {', '.join(extra)}")
        findings = entry.get("review", {}).get("findings", [])
        ids = [f["id"] for f in findings if "id" in f]
        for duplicate in sorted({x for x in ids if ids.count(x) > 1}):
            errors.append(f"{where}.review.findings id '{duplicate}' is not unique")
        for k, finding in enumerate(findings):
            target = finding.get("resolved_in")
            if target is not None and not i < target < len(entries):
                errors.append(f"{where}.review.findings[{k}].resolved_in is {target}; "
                              "it must be the index of a later entry")
        for k, address in enumerate(entry.get("addresses", [])):
            target = address["entry"]
            label = f"{where}.addresses[{k}]"
            if not target < i:
                errors.append(f"{label}.entry is {target}; it must be an earlier entry")
            elif entries[target]["step"] != "review":
                errors.append(f"{label}.entry {target} is a {entries[target]['step']} entry, not a review")
            elif _finding_position(entries[target]["review"]["findings"], address["finding"]) is None:
                errors.append(f"{label}.finding {json.dumps(address['finding'])} is not a finding of entries[{target}]")
    return errors


def record_errors(record: Any) -> list[str]:
    """Schema errors, then (on a record that passes the schema) the rules beyond it."""
    errors = schema_errors(load_schema("provenance-record"), record)
    return errors or rule_errors(record)


# --- derived facts --------------------------------------------------------------------------------

def effective_resolutions(record: dict[str, Any]) -> dict[tuple[int, int], str]:
    """(entry, finding position) -> resolution, after later entries' `addresses`.

    An open finding that a later entry addresses takes that entry's resolution, or `addressed`
    when the entry did not say which. `addressed` is a summary-only value, outside the schema's
    resolution enum: the finding was acted on, but the record does not say whether it was fixed,
    so summaries do not count it as fixed. The record is append-only, so this is how a fix is
    recorded.
    """
    result: dict[tuple[int, int], str] = {}
    entries = record["entries"]
    for i, entry in enumerate(entries):
        for k, finding in enumerate(entry.get("review", {}).get("findings", [])):
            result[(i, k)] = finding["resolution"]
    for entry in entries:
        for address in entry.get("addresses", []):
            target = address["entry"]
            if not (0 <= target < len(entries)) or entries[target]["step"] != "review":
                continue
            position = _finding_position(entries[target]["review"]["findings"], address["finding"])
            if position is not None and result[(target, position)] == "open":
                result[(target, position)] = address.get("resolution", "addressed")
    return result


def reviewed_final(record: dict[str, Any]) -> int | None:
    """Index of the independent PASS review by a reviewer that covers the final digest, or None.

    It covers the final digest when its digest is the last entry's, or when only stamp entries
    follow it (a stamp renames samples after review and is declared to touch nothing else). A
    later FAIL review of the same content withdraws the PASS: the review must not be followed by
    any review with verdict FAIL.
    """
    entries = record["entries"]
    final = entries[-1]["sha256_after"]
    for i in range(len(entries) - 1, -1, -1):
        entry = entries[i]
        review = entry.get("review")
        if entry["step"] == "review" and review["verdict"] == "FAIL":
            return None
        if (entry["step"] == "review" and review["verdict"] == "PASS" and review["independent"]
                and entry["actor"]["role"] == "reviewer"
                and (entry["sha256_after"] == final or all(e["step"] == "stamp" for e in entries[i + 1:]))):
            return i
    return None


def is_human_edit(entry: dict[str, Any]) -> bool:
    """A correction by a person: step manual-edit, actor.kind human (any role)."""
    return entry["step"] == "manual-edit" and entry["actor"]["kind"] == "human"


def _independent_pass(entry: dict[str, Any]) -> bool:
    review = entry.get("review")
    return (entry["step"] == "review" and review["verdict"] == "PASS" and review["independent"]
            and entry["actor"]["role"] == "reviewer")


def review_before_human_edits(record: dict[str, Any]) -> int | None:
    """Index of the review `check --require-review` accepts for the final content, or None.

    That is `reviewed_final`, or else the last independent PASS review by a reviewer that only
    stamp entries, manual-edit entries by a person (actor.kind human) and further PASS reviews
    follow. A person's correction after the review is reviewed by the maintainer who approves the
    pull request, not by an entry in the record; agent or pipeline changes after the review
    (annotate, revise, bulk-update, manual-edit by an agent or pipeline, import) are not accepted.
    A later FAIL review withdraws the PASS, as in `reviewed_final`.
    """
    strict = reviewed_final(record)
    if strict is not None:
        return strict
    entries = record["entries"]
    for i in range(len(entries) - 1, -1, -1):
        entry = entries[i]
        if entry["step"] == "review" and entry["review"]["verdict"] == "FAIL":
            return None
        if _independent_pass(entry):
            return i
        if not (entry["step"] in ("stamp", "review") or is_human_edit(entry)):
            return None
    return None


def human_edits_after_review(record: dict[str, Any]) -> list[int]:
    """Indices of the manual-edit entries by a person after the last independent PASS review by a
    reviewer (after the start when there is none): content that only the pull request's review
    covers. Empty when `reviewed_final` holds."""
    if reviewed_final(record) is not None:
        return []
    entries = record["entries"]
    last = max((i for i, e in enumerate(entries) if _independent_pass(e)), default=-1)
    return [i for i in range(last + 1, len(entries)) if is_human_edit(entries[i])]


def stamp_tail_digests(record: dict[str, Any]) -> set[str]:
    """The final digest and, when the record ends with stamp entries, every digest in that run
    of stamps back to the content before the first of them (the content a review covered)."""
    entries = record["entries"]
    digests = {entries[-1]["sha256_after"]}
    for entry in reversed(entries):
        if entry["step"] != "stamp":
            break
        if entry["sha256_before"] is not None:
            digests.add(entry["sha256_before"])
    return digests


def open_blocking_findings(record: dict[str, Any]) -> list[str]:
    resolutions = effective_resolutions(record)
    problems = []
    for i, entry in enumerate(record["entries"]):
        for k, finding in enumerate(entry.get("review", {}).get("findings", [])):
            if finding["severity"].lower() in BLOCKING_SEVERITIES and resolutions[(i, k)] == "open":
                label = finding.get("id", k)
                problems.append(f"entries[{i}] finding {label} ({finding['severity']}, {finding['category']}, "
                                f"{finding['location']}) is still open")
    return problems


# --- check ----------------------------------------------------------------------------------------

@dataclass
class CheckReport:
    sdrf: str
    record: str
    digest: str | None = None
    entries: int = 0
    #: The independent PASS review that covers the final content with only stamps after it, or
    #: None. This, not `accepted_review`, is "independently reviewed".
    reviewed_entry: int | None = None
    #: The review `--require-review` accepted: `reviewed_entry`, or a review followed by a
    #: person's corrections (see `review_before_human_edits`).
    accepted_review: int | None = None
    #: Manual-edit entries by a person after the last review: the final content was changed by a
    #: person after it, and only the pull request's review covers that change.
    human_edits_after_review: list[int] = field(default_factory=list)
    #: With --base-sdrf: True when the review requirement was met because every entry the update
    #: adds to the published content is a person's manual-edit or a stamp.
    published_content_only_human_edits: bool = False
    #: Entries whose changes.values were compared with the real diff (--base-sdrf or --diff-from).
    values_verified: list[int] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)
    #: Remarks on the input that do not fail the check.
    remarks: list[str] = field(default_factory=list)

    @property
    def exit_code(self) -> int:
        return 1 if self.problems else 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "sdrf": self.sdrf,
            "record": self.record,
            "sha256": self.digest,
            "entries": self.entries,
            "reviewed_entry": self.reviewed_entry,
            "accepted_review": self.accepted_review,
            "human_edits_after_review": self.human_edits_after_review,
            "published_content_only_human_edits": self.published_content_only_human_edits,
            "values_verified": self.values_verified,
            "ok": not self.problems,
            "problems": self.problems,
            "remarks": self.remarks,
        }

    def render(self) -> str:
        head = (f"{self.record}: {self.entries} entr{'y' if self.entries == 1 else 'ies'} for {self.sdrf}"
                if self.entries else f"{self.record} for {self.sdrf}")
        notes = list(self.remarks)
        if self.human_edits_after_review:
            edits = ", ".join(map(str, self.human_edits_after_review))
            if self.accepted_review is not None:
                notes.append(f"the final content was changed by a person after the last review in "
                             f"entries[{self.accepted_review}] (entries {edits}); no review entry covers those "
                             "changes, the pull request review does")
            else:
                notes.append(f"the final content has changes by a person that no review entry in the record "
                             f"covers (entries {edits})")
        if self.values_verified:
            notes.append("changed values match the diff for entries " + ", ".join(map(str, self.values_verified)))
        if not self.problems:
            reviewed = ("" if self.reviewed_entry is None
                        else f"; final content reviewed in entries[{self.reviewed_entry}]")
            return "\n".join([f"{head}: OK{reviewed}"] + [f"  note: {n}" for n in notes])
        lines = [f"{head}: {len(self.problems)} problem(s):"]
        lines += [f"  - {problem}" for problem in self.problems]
        lines += [f"  note: {n}" for n in notes]
        return "\n".join(lines)


def _base_checks(record: dict[str, Any], base_sdrf: Path | None,
                 base_record: dict[str, Any] | None) -> tuple[list[str], int | None]:
    """Update checks: (problems, published), where `published` is how many leading entries
    describe content already published on the base (None without a base SDRF, or when the
    update does not continue from it). A base record comes with its base SDRF (`check` refuses
    one without the other), so the published record's own start is not checked again: it was
    checked when it was published, and its entries must be an exact prefix of the new ones.

    `published` is len(base record) with a base record; without one, 0 when entries[0] starts
    from the base digest, and 1 when entries[0] is an import whose sha256_after is the base
    digest (it describes the published file and adds no content)."""
    entries = record["entries"]
    problems: list[str] = []
    base_digest = sdrf_digest(base_sdrf) if base_sdrf is not None else None
    if base_record is not None:
        old = base_record.get("entries") if isinstance(base_record, dict) else None
        if not isinstance(old, list) or not old:
            return ["the base record has no entries"], None
        if len(old) > len(entries) or entries[: len(old)] != old:
            changed = next((i for i, (a, b) in enumerate(zip(old, entries)) if a != b), min(len(old), len(entries)))
            problems.append(f"the record does not start with the {len(old)} entries of the base record "
                            f"(first difference at entries[{changed}]); a record is only appended to. If the "
                            "published record changed since this PR branched: keep main's sidecars and append again")
        last = old[-1].get("sha256_after") if isinstance(old[-1], dict) else None
        if base_digest is not None and last != base_digest:
            problems.append("the base record's last sha256_after does not match the base SDRF; "
                            "the base file was changed without a provenance entry")
        return problems, (None if problems else len(old))
    first = entries[0]
    if base_digest is None:
        if first["sha256_before"] is not None:
            problems.append("entries[0].sha256_before is set, but there is no base SDRF: a new file's "
                            "first entry has sha256_before null (pass --base-sdrf for an update)")
        return problems, None
    if first["sha256_before"] == base_digest:
        return problems, 0
    if first["step"] == "import" and first["sha256_after"] == base_digest:
        return problems, 1
    if base_record is None and any(e["sha256_after"] == base_digest for e in entries):
        problems.append("this record continues a published record: pass it with --base-record "
                        "<published .provenance.json>")
        return problems, None
    message = ("entries[0] does not start from the base SDRF: its sha256_before must be the "
               "base digest, or it must be an import entry whose sha256_after is the base digest")
    if first["sha256_before"] is None:
        message += ("; the record was created without the published SDRF: if this record is not on main yet, "
                    "delete it and run append again with --diff-from <published SDRF>")
    elif base_record is None:
        message += (f"; this record starts from another version (sha256_before {first['sha256_before'][:12]}, "
                    f"base {base_digest[:12]}): if this record is not on main yet, delete both sidecars and run "
                    "append again with --diff-from the published SDRF (git show upstream/main:<SDRF> > "
                    "/tmp/published.sdrf.tsv)")
    problems.append(message)
    return problems, None


def _without_bom_digest(sdrf: Path) -> str | None:
    """The digest the SDRF would have without its UTF-8 byte order mark, or None if it has none."""
    raw = sdrf.read_bytes()
    if not raw.startswith(b"\xef\xbb\xbf"):
        return None
    return content_digest(raw[3:])


def _undeclared_columns(base_sdrf: Path, sdrf: Path, added: list[dict[str, Any]]) -> list[str]:
    """Columns that differ between the base SDRF and the SDRF but that no added manual-edit by a
    person declares and, when a stamp was added, that are not stamp columns."""
    allowed = {column_name(c) for e in added if is_human_edit(e) for c in e.get("changes", {}).get("columns", [])}
    if any(e["step"] == "stamp" for e in added):
        allowed |= STAMP_COLUMNS
    return [c for c in diff_tables(base_sdrf, sdrf)["columns"] if column_name(c) not in allowed]


def _values_problems(entries: list[dict[str, Any]], i: int, before: Path, after: Path) -> list[str]:
    """Compare entries[i].changes with the diff of `before` and `after` (the files it went between)."""
    changes = entries[i]["changes"]
    where = f"entries[{i}].changes"
    diffed = diff_tables(before, after)
    values, omitted = value_groups(before, after)
    problems = []
    if changes["cells_changed"] != diffed["cells_changed"]:
        problems.append(f"{where}.cells_changed is {changes['cells_changed']}, but {diffed['cells_changed']} cells "
                        f"differ between {before} and the SDRF")
    if changes["columns"] != diffed["columns"]:
        problems.append(f"{where}.columns is {json.dumps(changes['columns'])}, but the diff from {before} changes "
                        f"{json.dumps(diffed['columns'])}")
    fields = ("column", "occurrence", "header", "from", "to", "cells", "runs")
    recorded = [[group.get(k) for k in fields] for group in changes["values"]]
    actual = [[group.get(k) for k in fields] for group in values]
    if recorded != actual:
        k = next((n for n, (a, b) in enumerate(zip(recorded, actual)) if a != b), min(len(recorded), len(actual)))

        def shown(rows: list[list[Any]]) -> str:
            if k >= len(rows):
                return "nothing"
            group = {f: v for f, v in zip(fields, rows[k]) if v is not None or f in ("from", "to")}
            runs = f", runs {', '.join(group['runs'])}" if "runs" in group else ""
            return _describe(group) + runs
        problems.append(f"{where}.values do not match the diff from {before}: values[{k}] records "
                        f"{shown(recorded)}, the diff has {shown(actual)}")

    def totals(buckets: list[dict[str, Any]]) -> dict[tuple[str, int], list[int]]:
        result: dict[tuple[str, int], list[int]] = defaultdict(lambda: [0, 0])
        for bucket in buckets:
            counts = result[(bucket["column"], bucket.get("occurrence", 0))]
            counts[0] += bucket["groups"]
            counts[1] += bucket["cells"]
        return dict(result)
    if totals(changes.get("omitted", [])) != totals(omitted):
        problems.append(f"{where}.omitted does not match the diff from {before} (groups and cells per column)")
    return problems


def _check_values(report: CheckReport, entries: list[dict[str, Any]], sdrf: Path, diff_from: Path | None,
                  base_sdrf: Path | None, published: int | None, require_reasons: bool = False) -> None:
    """Verify changes.values against the real diff where the version before the entry is at hand.

    With `require_reasons`, a changing entry by an agent that records no reason is a problem, not a remark: the
    reasons are what ties a model's change to the finding or claim behind it."""
    candidates: list[tuple[int, Path]] = []
    if diff_from is not None:
        before = sdrf_digest(diff_from)
        found = [i for i, e in enumerate(entries) if e["sha256_before"] == before and e["sha256_after"] == report.digest]
        if not found:
            report.problems.append(f"no entry goes from {diff_from} (sha256 {before[:12]}) to the SDRF's current "
                                   "digest, so --diff-from verifies nothing")
        else:
            candidates.append((found[-1], diff_from))
    elif base_sdrf is not None and published is not None:
        base = sdrf_digest(base_sdrf)
        changing = [i for i in range(published, len(entries))
                    if entries[i]["sha256_before"] != entries[i]["sha256_after"]]
        if (len(changing) == 1 and entries[changing[0]]["sha256_before"] == base
                and entries[changing[0]]["sha256_after"] == report.digest):
            candidates.append((changing[0], base_sdrf))
    for i, before_file in candidates:
        if "values" not in entries[i].get("changes", {}):
            report.remarks.append(f"entries[{i}] records no changes.values to verify")
            continue
        problems = _values_problems(entries, i, before_file, sdrf)
        report.problems.extend(problems)
        if not problems:
            report.values_verified.append(i)
    scope = range(published, len(entries)) if base_sdrf is not None and published is not None else range(len(entries))
    unverified = [i for i in scope if "values" in entries[i].get("changes", {}) and i not in report.values_verified
                  and i not in {c for c, _ in candidates}]
    if unverified:
        report.remarks.append(f"values of {len(unverified)} entr{'y' if len(unverified) == 1 else 'ies'} not verified "
                              f"(entries {', '.join(map(str, unverified))}): no intermediate version (check "
                              "--diff-from <the SDRF before the entry> verifies the last one)")
    unreasoned = [i for i in scope if "entry_version" in entries[i] and entries[i]["step"] in REASON_STEPS
                  and "changes" in entries[i] and not any(True for _ in _cited(entries[i]["changes"]))]
    if require_reasons:
        agents = [i for i in unreasoned if entries[i]["actor"]["kind"] == "agent"]
        for i in agents:
            report.problems.append(f"entries[{i}] ({entries[i]['step']} by agent {entries[i]['actor']['name']}) "
                                   "records no reason for its changes; --require-reasons needs them: append with "
                                   "--reason / --reasons (with --diff-from) or --reason-default SPEC")
        unreasoned = [i for i in unreasoned if i not in agents]
    if unreasoned:
        report.remarks.append(f"{len(unreasoned)} entr{'y' if len(unreasoned) == 1 else 'ies'} record no reason for "
                              f"their changes (entries {', '.join(map(str, unreasoned))}): `provenance summary` "
                              "counts those cells as unrecorded")


def _claim_problems(report: CheckReport, entries: list[dict[str, Any]], evidence: Path) -> None:
    """Claims the reasons cite must be in the manifest: a problem for entries that digested this
    manifest, a remark for older ones (the manifest changes, and its history is not kept)."""
    if not evidence.is_file():
        return
    try:
        manifest = json.loads(evidence.read_bytes().decode("utf-8-sig"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return
    digest = artifact_digest(evidence)
    ids = _claim_ids(manifest)
    for i, entry in enumerate(entries):
        for claim in cited_claims(entry):
            if claim in ids:
                continue
            if entry.get("evidence_sha256") == digest:
                report.problems.append(f"claim {claim} cited by entries[{i}] is not in {evidence.name}, the manifest "
                                       "that entry digested")
            else:
                report.remarks.append(f"claim {claim} cited by entries[{i}] is no longer in {evidence.name}")


def _evidence_problems(evidence: Path, accepted: set[str], sdrf: Path, digest: str,
                       require_review: bool = False) -> list[str]:
    """`accepted`: the final digest, plus the digests a trailing run of stamps passed through. With
    `require_review`, the gate for publication, `blockers` left in the manifest are a problem too."""
    if not evidence.is_file():
        return [f"evidence manifest not found: {evidence}"]
    manifest = load_json(evidence, "evidence manifest")
    problems = [f"{evidence.name}: {error}" for error in manifest_errors(manifest)]
    if require_review and not problems and manifest.get("blockers"):
        reasons = ", ".join(entry["reason"] for entry in manifest["blockers"])
        problems.append(f"{evidence.name}: the manifest still lists blockers ({reasons}): resolve them and remove "
                        "the list, or keep the dataset in sandbox/")
    if isinstance(manifest, dict) and "artifact_sha256" in manifest and manifest["artifact_sha256"] not in accepted:
        stamps = " (or the digest before the trailing stamp entries)" if len(accepted) > 1 else ""
        problems.append(f"{evidence.name}: artifact_sha256 is not the SDRF's current digest: set it to "
                        f"{digest}{stamps} (sdrf-tools digest {sdrf})")
    return problems


def check(
    sdrf: str | Path,
    record_path: str | Path | None = None,
    evidence: str | Path | None = None,
    base_sdrf: str | Path | None = None,
    base_record: str | Path | None = None,
    require_review: bool = False,
    diff_from: str | Path | None = None,
    require_reasons: bool = False,
) -> CheckReport:
    """Check a record against its SDRF. Raises ProvenanceInputError on unreadable input.

    With `require_review`, the final content passes when one of these holds:

    1. An independent PASS review by a reviewer covers it (`reviewed_final`: only stamp entries
       after it, and no later FAIL review).
    2. Such a review is followed only by stamp entries, further PASS reviews and manual-edit
       entries by a person (actor.kind human, any role); no later FAIL review
       (`review_before_human_edits`). The maintainer's review of the pull request reviews those
       edits.
    3. With `base_sdrf` (an update of a published file), the update continues from the base
       without problems, and every entry it adds is a manual-edit by a person or a stamp. The
       entries it adds are those after the base record's entries; without a base record, all
       entries when entries[0].sha256_before is the base digest, or those after entries[0] when
       entries[0] is an import whose sha256_after is the base digest. Content already published
       is not gated again, whether or not a review in the published record covers it. The columns
       that really differ between the base SDRF and the SDRF must be among those the person's
       manual-edit entries declare, plus the stamp columns when a stamp was added, so that an
       agent's change recorded as a stamp does not pass unreviewed.

    Any other change after the last review (annotate, revise, bulk-update, import, manual-edit by an
    agent or pipeline) fails, and so does an open blocking finding in any entry, in all three cases.
    The report's `reviewed_entry` is only case 1; `human_edits_after_review` lists the person's
    edits that no review entry covers.

    `changes.values` are compared with the real diff when the version before the entry is at
    hand: `diff_from` (the entry from its digest to the current one), or `base_sdrf` when the
    update adds exactly one entry that changes the content. Other entries with values get a
    remark. The claims that reasons cite are checked against the evidence manifest when one is
    checked (see `_claim_problems`).
    """
    if base_record and not base_sdrf:
        raise ProvenanceInputError("--base-record needs --base-sdrf: pass the published SDRF with its record")
    sdrf = Path(sdrf)
    record_file = Path(record_path) if record_path else record_path_for(sdrf)
    report = CheckReport(sdrf=str(sdrf), record=str(record_file))
    report.digest = sdrf_digest(sdrf)
    if not record_file.is_file():
        report.problems.append(f"no provenance record: {record_file} does not exist")
        return report
    record = load_json(record_file, "provenance record")
    base = None
    if base_record and Path(base_record).is_file() and not Path(base_record).read_bytes().strip():
        # `git show upstream/main:<record> > file` leaves an empty file when main has no record.
        report.remarks.append(f"{base_record} is empty: main has no record for this SDRF, so it was checked "
                              "without --base-record")
    elif base_record:
        base = load_json(base_record, "base provenance record")
    errors = record_errors(record)
    if errors:
        report.problems.extend(errors)
        return report
    entries = record["entries"]
    report.entries = len(entries)
    old_entries = base.get("entries") if isinstance(base, dict) else None
    diverged = isinstance(old_entries, list) and entries[: len(old_entries)] != old_entries
    if entries[-1]["sha256_after"] != report.digest and _without_bom_digest(sdrf) == entries[-1]["sha256_after"]:
        report.problems.append("the SDRF changed after the last entry only by a byte order mark (a spreadsheet "
                               "saved it as \"UTF-8 with BOM\"): save it as UTF-8 without BOM")
    elif entries[-1]["sha256_after"] != report.digest:
        report.problems.append("the last entry's sha256_after is not the SDRF's current digest; the file changed "
                               + ("after the last entry" if diverged else "after the last entry (append one)")
                               + " or the record belongs to another file")
    base_problems, published = _base_checks(record, Path(base_sdrf) if base_sdrf else None, base)
    report.problems.extend(base_problems)
    report.reviewed_entry = reviewed_final(record)
    report.accepted_review = review_before_human_edits(record)
    report.human_edits_after_review = human_edits_after_review(record)
    if require_review:
        if report.accepted_review is None:
            added = entries[published:] if published is not None else None
            if added is not None and all(is_human_edit(e) or e["step"] == "stamp" for e in added):
                undeclared = _undeclared_columns(Path(base_sdrf), sdrf, added)
                if undeclared:
                    report.problems.append(
                        "the SDRF differs from the base SDRF in columns that no manual-edit entry by a person "
                        f"declares and a stamp may not change: {', '.join(undeclared)}")
                else:
                    report.published_content_only_human_edits = True
            elif not base_problems:
                # With a base problem the entries the update adds are unknown: that problem says what to fix.
                report.problems.append(
                    "no independent PASS review by a reviewer covers the final content (only stamp entries "
                    "and manual-edit entries by a person may follow it"
                    + (", or, for an update, the entries added to the published content)" if base_sdrf else ")"))
        report.problems.extend(open_blocking_findings(record))
    _check_values(report, entries, sdrf, Path(diff_from) if diff_from else None,
                  Path(base_sdrf) if base_sdrf else None, published if not base_problems else None,
                  require_reasons=require_reasons)
    evidence_file = Path(evidence) if evidence else evidence_path_for(sdrf)
    if evidence or (require_review and evidence_file.exists()):
        report.problems.extend(_evidence_problems(evidence_file, {report.digest} | stamp_tail_digests(record),
                                                  sdrf, report.digest, require_review))
        _claim_problems(report, entries, evidence_file)
    return report


# --- append ---------------------------------------------------------------------------------------

def now_utc() -> str:
    override = os.environ.get(NOW_ENV)
    if override:
        return override
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _read_table(path: Path) -> list[list[str]]:
    try:
        text = fold_line_endings(path.read_bytes().decode("utf-8-sig"))
    except (OSError, UnicodeDecodeError) as exc:
        raise ProvenanceInputError(f"cannot read SDRF {path} as UTF-8 text: {exc}") from exc
    return [row for row in csv.reader(io.StringIO(text), delimiter="\t") if row]


def _column_keys(header: list[str]) -> list[tuple[str, int]]:
    """(name, occurrence) per column: repeated columns such as comment[modification parameters] are
    matched by their order among columns of the same name, not by position in the file."""
    seen: Counter[str] = Counter()
    keys = []
    for name in header:
        normalised = column_name(name)
        keys.append((normalised, seen[normalised]))
        seen[normalised] += 1
    return keys


DATA_FILE = ("comment[data file]", 0)
LABEL = ("comment[label]", 0)


def _labels_per_file(table: list[list[str]], at: dict[tuple[str, int], int]) -> dict[str | None, Counter[str | None]]:
    groups: dict[str | None, Counter[str | None]] = defaultdict(Counter)
    for row in table[1:]:
        groups[_cell(row, at[DATA_FILE])][_cell(row, at[LABEL])] += 1
    return dict(groups)


def _row_keys(table: list[list[str]], at: dict[tuple[str, int], int], by_label: bool) -> list[tuple[Any, ...]]:
    """One key per data row, so that reordered rows still match: (data file, label, occurrence)
    when `by_label`, (data file, occurrence) when there is a data file column, else the position."""
    if DATA_FILE not in at:
        return [(r,) for r in range(1, len(table))]
    seen: Counter[tuple[Any, ...]] = Counter()
    keys = []
    for row in table[1:]:
        base: tuple[Any, ...] = (_cell(row, at[DATA_FILE]),)
        if by_label:
            base += (_cell(row, at[LABEL]),)
        keys.append((*base, seen[base]))
        seen[base] += 1
    return keys


def diff_tables(before: str | Path, after: str | Path) -> dict[str, Any]:
    """`changes` between two SDRFs: the columns with a changed cell, the number of changed cells,
    and the data files of changed rows.

    Columns are matched by name (case and surrounding space aside) and rows by data file, so
    reordering rows or columns changes nothing. Within a data file, rows are matched by label when
    both sides have a label column and every data file keeps the same labels; otherwise (a label
    column added or removed, a label renamed) by their order within the file, so the label edit
    counts as the cells it changed rather than as removed and re-added rows. Without a data file
    column, rows are matched by position. A cell present on one side only (an added or removed
    row or column) counts as changed, and so does a header whose spelling changed.
    """
    return _diff(before, after)[0]


@dataclass
class _Comparison:
    """Two SDRFs with their columns and rows matched (see `diff_tables`)."""
    #: Column keys (name, occurrence): the after file's, then the columns only the before file has.
    order: list[tuple[str, int]]
    #: Header per key as written in the after file (in the before file for a removed column).
    names: dict[tuple[str, int], str]
    old_names: dict[tuple[str, int], str]
    new_keys: set[tuple[str, int]]
    #: Row keys: the after file's rows, then the rows only the before file has.
    row_order: list[tuple[Any, ...]]
    #: Data row number (1-based) in the after file.
    position: dict[tuple[Any, ...], int]
    #: Data file of each row (after file, else before file); None without a data file column.
    run_of: dict[tuple[Any, ...], str | None]
    #: Every changed cell: (column key, row key, before, after), by row then column.
    cells: list[tuple[tuple[str, int], tuple[Any, ...], str | None, str | None]]

    def header_changed(self, key: tuple[str, int]) -> bool:
        return key not in self.old_names or key not in self.new_keys or self.old_names[key] != self.names[key]


def _compare(before: str | Path, after: str | Path) -> _Comparison:
    old, new = _read_table(Path(before)), _read_table(Path(after))
    if not old or not new:
        raise ProvenanceInputError("cannot diff an empty SDRF")
    old_keys, new_keys = _column_keys(old[0]), _column_keys(new[0])
    old_names = dict(zip(old_keys, old[0]))
    names = {**old_names, **dict(zip(new_keys, new[0]))}
    order = new_keys + [key for key in old_keys if key not in set(new_keys)]
    old_at = {key: c for c, key in enumerate(old_keys)}
    new_at = {key: c for c, key in enumerate(new_keys)}
    by_position = DATA_FILE not in old_at or DATA_FILE not in new_at
    by_label = (not by_position and LABEL in old_at and LABEL in new_at
                and _labels_per_file(old, old_at) == _labels_per_file(new, new_at))
    old_rows = dict(zip(_row_keys(old, {} if by_position else old_at, by_label), old[1:]))
    new_rows = dict(zip(_row_keys(new, {} if by_position else new_at, by_label), new[1:]))
    row_order = list(new_rows) + [key for key in old_rows if key not in new_rows]
    run_of: dict[tuple[Any, ...], str | None] = {}
    cells = []
    for row_key in row_order:
        old_row, new_row = old_rows.get(row_key), new_rows.get(row_key)
        run_of[row_key] = (_cell(new_row, new_at.get(DATA_FILE)) if new_row is not None
                           else _cell(old_row, old_at.get(DATA_FILE)))
        for key in order:
            was, now = _cell(old_row, old_at.get(key)), _cell(new_row, new_at.get(key))
            if was != now:
                cells.append((key, row_key, was, now))
    return _Comparison(order=order, names=names, old_names=old_names, new_keys=set(new_keys),
                       row_order=row_order, position={key: r for r, key in enumerate(new_rows, start=1)},
                       run_of=run_of, cells=cells)


def _diff(before: str | Path, after: str | Path) -> tuple[dict[str, Any], dict[str, tuple[list[int], list[str]]]]:
    """`diff_tables`, plus per changed column (by header): the data rows (1-based, in `after`) of
    its changed cells and their distinct new values."""
    # Ordered sets (dicts with None values) throughout: a large SDRF can change tens of thousands
    # of distinct cells, and list membership tests made this quadratic.
    cmp = _compare(before, after)
    cells_by_column: dict[tuple[str, int], tuple[dict[int, None], dict[str, None]]] = defaultdict(lambda: ({}, {}))
    changed_columns: dict[tuple[str, int], None] = {}
    runs: dict[str, None] = {}
    for key, row_key, _, value in cmp.cells:
        rows, values = cells_by_column[key]
        if row_key in cmp.position and value is not None:
            rows[cmp.position[row_key]] = None
            values[value] = None
        changed_columns[key] = None
        run = cmp.run_of[row_key]
        if run is not None:
            runs[run] = None
    # An added or removed column with no data rows, or a header spelled differently, still
    # changed the file.
    for key in cmp.order:
        if key not in changed_columns and cmp.header_changed(key):
            changed_columns[key] = None
    names = cmp.names
    changes: dict[str, Any] = {
        "columns": list(dict.fromkeys(names[key] for key in cmp.order if key in changed_columns)),
        "cells_changed": len(cmp.cells),
    }
    if runs:
        changes["runs"] = list(runs)
    merged: dict[str, tuple[dict[int, None], dict[str, None]]] = {}
    for key in cmp.order:
        if key in changed_columns:
            rows, values = merged.setdefault(names[key], ({}, {}))
            more_rows, more_values = cells_by_column.get(key, ({}, {}))
            rows.update(more_rows)
            values.update(more_values)
    detail = {name: (list(rows), list(values)) for name, (rows, values) in merged.items()}
    return changes, detail


# --- values and reasons ---------------------------------------------------------------------------

#: Caps on `changes.values`: groups beyond them are counted in `changes.omitted`.
GROUPS_PER_COLUMN = 20
GROUPS_PER_ENTRY = 100
#: A group lists its data files only up to this many.
RUNS_PER_GROUP = 20
#: Steps whose entries (with entry_version 2) need a reason for every changed value.
REASON_STEPS = {"revise", "bulk-update", "manual-edit"}
_RULE_ID = re.compile(r"^[a-z0-9][a-z0-9_.:/-]*$")
_REASON_KINDS = ("finding", "claim", "rule", "note")

_Group = tuple[tuple[str, int], dict[str, Any]]


def _null_first(value: str | None) -> tuple[bool, str]:
    return (value is not None, value or "")


def _groups(cmp: _Comparison) -> list[_Group]:
    """Every group of changed cells, uncapped, in the order of `changes.values`: (column key, group)."""
    counts = Counter(name for name, _ in cmp.order)
    index = {key: i for i, key in enumerate(cmp.order)}
    all_rows = set(cmp.row_order)
    found: dict[tuple[tuple[str, int], str | None, str | None], list[tuple[Any, ...]]] = {}
    for key, row_key, was, now in cmp.cells:
        found.setdefault((key, was, now), []).append(row_key)
    groups: list[tuple[tuple[Any, ...], tuple[str, int], dict[str, Any]]] = []

    def start(key: tuple[str, int]) -> dict[str, Any]:
        group: dict[str, Any] = {"column": cmp.names[key]}
        if counts[key[0]] > 1:
            group["occurrence"] = key[1]
        return group

    for key in cmp.order:
        if cmp.header_changed(key):
            group = start(key)
            group.update({"header": True, "from": cmp.old_names.get(key),
                          "to": cmp.names[key] if key in cmp.new_keys else None, "cells": 0})
            groups.append(((index[key], 0, 0, _null_first(group["from"]), _null_first(group["to"])), key, group))
    for (key, was, now), rows in found.items():
        group = start(key)
        group.update({"from": was, "to": now, "cells": len(rows)})
        runs = list(dict.fromkeys(run for run in (cmp.run_of[row] for row in rows) if run is not None))
        if runs and set(rows) != all_rows and len(runs) <= RUNS_PER_GROUP:
            group["runs"] = runs
        groups.append(((index[key], 1, -len(rows), _null_first(was), _null_first(now)), key, group))
    groups.sort(key=lambda item: item[0])
    return [(key, group) for _, key, group in groups]


def _cap(groups: list[_Group]) -> tuple[list[_Group], list[_Group]]:
    """(kept, dropped): at most GROUPS_PER_COLUMN groups per column and GROUPS_PER_ENTRY in all.
    Header groups are always kept and not counted."""
    kept: list[_Group] = []
    dropped: list[_Group] = []
    per_column: Counter[tuple[str, int]] = Counter()
    total = 0
    for key, group in groups:
        if group.get("header"):
            kept.append((key, group))
        elif per_column[key] < GROUPS_PER_COLUMN and total < GROUPS_PER_ENTRY:
            per_column[key] += 1
            total += 1
            kept.append((key, group))
        else:
            dropped.append((key, group))
    return kept, dropped


def _buckets(dropped: list[_Group]) -> list[dict[str, Any]]:
    """`changes.omitted`: the dropped groups counted per column and (own) reason."""
    buckets: dict[tuple[tuple[str, int], str], dict[str, Any]] = {}
    for key, group in dropped:
        reason = group.get("reason")
        # Most dropped groups have no reason of their own: skip serialising None for each of them.
        identity = "" if reason is None else json.dumps(reason, sort_keys=True)
        bucket = buckets.get((key, identity))
        if bucket is None:
            bucket = {"column": group["column"]}
            if "occurrence" in group:
                bucket["occurrence"] = group["occurrence"]
            bucket.update({"groups": 0, "cells": 0})
            if reason is not None:
                bucket["reason"] = reason
            buckets[(key, identity)] = bucket
        bucket["groups"] += 1
        bucket["cells"] += group["cells"]
    return list(buckets.values())


def value_groups(before: str | Path, after: str | Path) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """(`changes.values`, `changes.omitted`) between two SDRFs, without reasons.

    Rows and columns are matched as in `diff_tables`, so the cells add up to its cells_changed.
    One group per column and (from, to) pair of raw cell strings, null for a cell that does not
    exist on that side; a header added, removed or spelled differently is a group with
    ``header: true`` and 0 cells. Groups beyond GROUPS_PER_COLUMN per column or GROUPS_PER_ENTRY
    per entry are counted per column in the second list."""
    kept, dropped = _cap(_groups(_compare(before, after)))
    return [group for _, group in kept], _buckets(dropped)


def _reason_schema() -> dict[str, Any]:
    return load_schema("provenance-record")["properties"]["entries"]["items"]["properties"]["changes"][
        "properties"]["values"]["items"]["properties"]["reason"]


def parse_reason(spec: str) -> dict[str, Any]:
    """A reason from ``finding:ENTRY:FINDING``, ``claim:ID``, ``rule:ID`` and ``note:TEXT`` joined
    with ``+``. FINDING is a position, an id, or ``id:ID``; ``note:`` takes the rest of the string."""
    reason: dict[str, Any] = {}
    rest = spec.strip()
    while rest:
        if rest.startswith("note:"):
            token, rest = rest, ""
        else:
            token, _, rest = rest.partition("+")
            token, rest = token.strip(), rest.strip()
        kind, _, value = token.partition(":")
        if kind not in _REASON_KINDS or not value.strip():
            raise ProvenanceInputError(f"reason '{spec}': '{token}' must be finding:ENTRY:FINDING, claim:ID, rule:ID "
                                       "or note:TEXT (joined with +)")
        if kind in reason:
            raise ProvenanceInputError(f"reason '{spec}' gives {kind} twice")
        if kind == "finding":
            if not re.match(r"^\d+:.+$", value):
                raise ProvenanceInputError(f"reason '{spec}': finding must be finding:ENTRY:FINDING")
            address = parse_address(value)
            if "resolution" in address:
                raise ProvenanceInputError(f"reason '{spec}': a finding reason takes no resolution "
                                           "(give it in --addresses)")
            reason["finding"] = address
        elif kind == "rule" and not _RULE_ID.match(value):
            raise ProvenanceInputError(f"reason '{spec}': rule '{value}' must match {_RULE_ID.pattern}")
        else:
            reason[kind] = value
    if not reason:
        raise ProvenanceInputError("a reason must not be empty")
    return reason


def parse_reason_rule(text: str) -> dict[str, Any]:
    """``COLUMN=SPEC`` (``--reason``): a reason for every changed value of the column."""
    column, sep, spec = text.partition("=")
    if not sep or not column.strip():
        raise ProvenanceInputError(f"--reason '{text}' must be COLUMN=SPEC, e.g. 'characteristics[age]=finding:1:0'")
    return {"column": column.strip(), "reason": parse_reason(spec)}


_RULE_KEYS = {"column", "occurrence", "from", "to", "reason"}
#: Keys `--reasons-template` writes for the reader; ignored when the file is read.
_INFO_KEYS = {"cells", "header", "omitted_groups"}


def load_reasons(path: str | Path) -> list[dict[str, Any]]:
    """A reasons file: a JSON list (or {"reasons": [...]}) of {column, occurrence?, from?, to?, reason}."""
    rules = load_json(path, "reasons file")
    if isinstance(rules, dict) and isinstance(rules.get("reasons"), list):
        rules = rules["reasons"]
    if not isinstance(rules, list):
        raise ProvenanceInputError(f"{path} must hold a list of {{column, from, to, reason}}")
    schema = _reason_schema()
    result = []
    for n, rule in enumerate(rules):
        where = f"{path} item {n}"
        if not isinstance(rule, dict):
            raise ProvenanceInputError(f"{where} must be an object")
        unknown = set(rule) - _RULE_KEYS - _INFO_KEYS
        if unknown:
            raise ProvenanceInputError(f"{where}: unknown key(s) {', '.join(sorted(unknown))}")
        if not isinstance(rule.get("column"), str) or not rule["column"].strip():
            raise ProvenanceInputError(f"{where}: column is required")
        occurrence = rule.get("occurrence", 0)
        if not isinstance(occurrence, int) or isinstance(occurrence, bool) or occurrence < 0:
            raise ProvenanceInputError(f"{where}: occurrence must be a number from 0")
        for side in ("from", "to"):
            if side in rule and not (rule[side] is None or isinstance(rule[side], str)):
                raise ProvenanceInputError(f"{where}: {side} must be a string or null")
        if rule.get("reason") == {}:
            raise ProvenanceInputError(f"{where} ({rule['column']}): fill in its reason, or delete the item")
        errors = schema_errors(schema, rule.get("reason"), "reason")
        if errors:
            raise ProvenanceInputError(f"{where}: " + "; ".join(errors))
        result.append({k: v for k, v in rule.items() if k in _RULE_KEYS})
    return result


def _apply_reasons(groups: list[_Group], rules: list[dict[str, Any]]) -> set[int]:
    """Give each group the reason of the most specific rule that matches it: (column, from, to),
    then (column, to), then (column, from), then the column; a rule with an occurrence beats the
    same rule without. Returns the indices of the rules that match a group (whether or not a more
    specific rule gave that group its reason)."""
    used: set[int] = set()
    for key, group in groups:
        best: tuple[tuple[bool, ...], int] | None = None
        tied = False
        for n, rule in enumerate(rules):
            if column_name(rule["column"]) != key[0]:
                continue
            if "occurrence" in rule and rule["occurrence"] != key[1]:
                continue
            if any(side in rule and rule[side] != group[side] for side in ("from", "to")):
                continue
            used.add(n)
            rank = ("from" in rule and "to" in rule, "to" in rule, "from" in rule, "occurrence" in rule)
            if best is None or rank > best[0]:
                best, tied = (rank, n), False
            elif rank == best[0] and rule["reason"] != rules[best[1]]["reason"]:
                tied = True
        if best is None:
            continue
        if tied:
            raise ProvenanceInputError(f"two reasons with different content match {_describe(group)} equally; "
                                       "give from and to to tell them apart")
        group["reason"] = rules[best[1]]["reason"]
    return used


def _describe(group: dict[str, Any]) -> str:
    column = group["column"] + (f" (occurrence {group['occurrence']})" if "occurrence" in group else "")
    if group.get("header"):
        return f"the header of {column}: {json.dumps(group['from'])} -> {json.dumps(group['to'])}"
    return f"{column}: {json.dumps(group['from'])} -> {json.dumps(group['to'])} ({group['cells']} cells)"


def reasons_template(before: str | Path, after: str | Path) -> list[dict[str, Any]]:
    """A reasons file to fill in: one item per group `append` would record in `changes.values`, and
    one column-wide item per column with omitted groups. Every reason is empty."""
    kept, dropped = _cap(_groups(_compare(before, after)))
    items = []
    for _, group in kept:
        item = {k: group[k] for k in ("column", "occurrence", "header", "from", "to", "cells") if k in group}
        items.append({**item, "reason": {}})
    rest: dict[tuple[str, int], dict[str, Any]] = {}
    for key, group in dropped:
        item = rest.setdefault(key, {"column": group["column"], **({"occurrence": group["occurrence"]}
                                                                  if "occurrence" in group else {}),
                                     "omitted_groups": 0, "cells": 0, "reason": {}})
        item["omitted_groups"] += 1
        item["cells"] += group["cells"]
    return items + list(rest.values())


def effective_reason(item: dict[str, Any], changes: dict[str, Any]) -> dict[str, Any] | None:
    """The reason of a group or omitted bucket: its own, else the entry's `changes.reason`."""
    return item.get("reason") or changes.get("reason")


def _cited(changes: dict[str, Any]) -> Iterable[tuple[str, dict[str, Any]]]:
    """(where, reason) for every reason in `changes`."""
    if "reason" in changes:
        yield "changes.reason", changes["reason"]
    for part in ("values", "omitted"):
        for k, item in enumerate(changes.get(part, [])):
            if "reason" in item:
                yield f"changes.{part}[{k}].reason", item["reason"]


def cited_claims(entry: dict[str, Any]) -> list[str]:
    return list(dict.fromkeys(r["claim"] for _, r in _cited(entry.get("changes", {})) if "claim" in r))


def _value_errors(record: dict[str, Any], i: int) -> list[str]:
    """The rules for an entry with entry_version 2."""
    entries = record["entries"]
    entry = entries[i]
    where = f"entries[{i}]"
    changes = entry.get("changes")
    if changes is None:
        return []
    errors: list[str] = []
    values = changes.get("values")
    if "omitted" in changes and values is None:
        errors.append(f"{where}.changes.omitted needs changes.values")
    if values is not None:
        columns = set(changes["columns"])
        named = [item["column"] for item in values + changes.get("omitted", [])]
        for column in sorted(set(named) - columns):
            errors.append(f"{where}.changes.values names column '{column}', which changes.columns does not list")
        for column in [c for c in changes["columns"] if c not in set(named)]:
            errors.append(f"{where}.changes.columns lists '{column}', which no group in changes.values or "
                          "changes.omitted has")
        seen: set[str] = set()
        for k, group in enumerate(values):
            if group.get("header") and group["cells"] != 0:
                errors.append(f"{where}.changes.values[{k}] is a header group; its cells must be 0")
            elif not group.get("header") and group["cells"] < 1:
                errors.append(f"{where}.changes.values[{k}].cells is 0; only a header group has no cells")
            identity = json.dumps([column_name(group["column"]), group.get("occurrence", 0), bool(group.get("header")),
                                   group["from"], group["to"]])
            if identity in seen:
                errors.append(f"{where}.changes.values[{k}] repeats an earlier group ({_describe(group)})")
            seen.add(identity)
        total = sum(item["cells"] for item in values + changes.get("omitted", []))
        if total != changes["cells_changed"]:
            errors.append(f"{where}.changes: values and omitted hold {total} cells, but cells_changed is "
                          f"{changes['cells_changed']}")
    addressed: dict[tuple[int, int], str | None] = {}
    for address in entry.get("addresses", []):
        target = address["entry"]
        if 0 <= target < i and entries[target]["step"] == "review":
            position = _finding_position(entries[target]["review"]["findings"], address["finding"])
            if position is not None:
                addressed[(target, position)] = address.get("resolution")
    for label, reason in _cited(changes):
        if "finding" not in reason:
            continue
        target, ref = reason["finding"]["entry"], reason["finding"]["finding"]
        if not target < i or entries[target]["step"] != "review":
            errors.append(f"{where}.{label} cites entries[{target}], which is not an earlier review entry")
            continue
        position = _finding_position(entries[target]["review"]["findings"], ref)
        if position is None:
            errors.append(f"{where}.{label} cites finding {json.dumps(ref)}, which entries[{target}] does not have")
        elif (target, position) not in addressed:
            errors.append(f"{where}.{label} cites finding {json.dumps(ref)} of entries[{target}], which "
                          f"{where}.addresses does not list: add --addresses {target}:{ref}=RESOLUTION")
        elif addressed[(target, position)] == "rejected":
            errors.append(f"{where}.{label} cites finding {json.dumps(ref)} of entries[{target}], which this entry "
                          "rejected: a rejected finding changes no cell, so it is not a reason for one")
    if entry["step"] in REASON_STEPS:
        # Reasons are all or nothing: an entry without any (a caller that passes none, such as an
        # older pipeline) stays valid and counts as unrecorded; one with some must give them all.
        groups = (values or []) + changes.get("omitted", [])
        missing = [item for item in groups if not effective_reason(item, changes)]
        if missing and len(missing) < len(groups):
            errors.append(f"{where} is a {entry['step']} and {len(missing)} of its groups have no reason "
                          "(neither their own nor changes.reason): give every group a reason, or none")
    return errors


def _cell(row: list[str] | None, column: int | None) -> str | None:
    if row is None or column is None or column >= len(row):
        return None
    return row[column]


def _review_from_report(report_path: Path, digest: str) -> dict[str, Any]:
    from tools.review_gate import ReviewGateError, report_schema_errors

    report = load_json(report_path, "review report")
    try:
        errors = report_schema_errors(report)
    except ReviewGateError as exc:
        raise ProvenanceInputError(str(exc)) from exc
    if errors:
        raise ProvenanceInputError(f"{report_path} is not a valid review report: " + "; ".join(errors))
    if report["artifact_sha256"] != digest:
        raise ProvenanceInputError(f"{report_path} reviewed another version of the SDRF: its artifact_sha256 "
                                   "is not the current digest")
    return {
        "verdict": report["verdict"],
        "independent": report["reviewer_context"]["independent"] is True,
        "report_sha256": artifact_digest(report_path),
        "findings": [
            {"severity": f["severity"].lower(), "category": f["category"], "location": f["location"],
             **({"error_class": f["error_class"]} if "error_class" in f else {}),
             "resolution": "open"}
            for f in report["findings"]
        ],
    }


def _findings_from_file(path: Path) -> list[dict[str, Any]]:
    findings = load_json(path, "findings file")
    if isinstance(findings, dict) and isinstance(findings.get("findings"), list):
        findings = findings["findings"]
    if not isinstance(findings, list):
        raise ProvenanceInputError(f"{path} must hold a list of findings")
    keep = {"id", "severity", "category", "error_class", "location", "claim_ids", "resolution", "resolved_in"}
    return [{"resolution": "open", **{k: v for k, v in f.items() if k in keep}} if isinstance(f, dict) else f
            for f in findings]


def parse_address(text: str) -> dict[str, Any]:
    """``ENTRY:FINDING[=RESOLUTION]``. FINDING is a position when it is all digits, else an id;
    ``id:FINDING`` is always an id, for findings whose id is all digits."""
    match = re.match(r"^(\d+):([^=]+)(?:=(.+))?$", text)
    if not match:
        raise ProvenanceInputError(f"--addresses '{text}' must be ENTRY:FINDING or ENTRY:FINDING=RESOLUTION")
    finding: str | int = match.group(2)
    if finding.startswith("id:") and len(finding) > 3:
        finding = finding[3:]
    elif finding.isdigit():
        finding = int(finding)
    address: dict[str, Any] = {"entry": int(match.group(1)), "finding": finding}
    if match.group(3):
        address["resolution"] = match.group(3)
    return address


#: Steps after which `append` moves the evidence manifest's artifact_sha256 to the new digest.
EVIDENCE_FOLLOWS = {"manual-edit", "bulk-update"}
_DIGEST_FIELD = re.compile(rb'("artifact_sha256"\s*:\s*")([0-9a-f]{64})(")')


def _write_atomic(path: Path, data: bytes) -> None:
    """Write through a temporary file in the same directory and replace, keeping the file's mode.
    A symbolic link is kept: the file it points to is replaced."""
    path = path.resolve()
    fd, tmp = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
        if path.exists():
            os.chmod(tmp, path.stat().st_mode & 0o7777)
        else:
            umask = os.umask(0)
            os.umask(umask)
            os.chmod(tmp, 0o666 & ~umask)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def _json_indent(text: str) -> str | int | None:
    """The indentation of a JSON document's first nested line: a tab, a number of spaces, or None."""
    match = re.search(r"[\r\n]([ \t]+)\S", text)
    if not match:
        return None
    return "\t" if match.group(1).startswith("\t") else len(match.group(1))


def _manifest_with_digest(raw: bytes, manifest: dict[str, Any], digest: str) -> bytes:
    """The manifest file with artifact_sha256 set to `digest`. Only the digest's characters change
    when the field can be found once in the text; otherwise the JSON is written again with its key
    order, its indentation and its trailing newline (and with \\u escapes when the file was ASCII)."""
    old = manifest["artifact_sha256"].encode()
    hits = [m for m in _DIGEST_FIELD.finditer(raw) if m.group(2) == old]
    if len(hits) == 1:
        hit = hits[0]
        updated = raw[: hit.start(2)] + digest.encode() + raw[hit.end(2):]
        try:
            if json.loads(updated.decode("utf-8-sig")) == {**manifest, "artifact_sha256": digest}:
                return updated
        except (UnicodeDecodeError, json.JSONDecodeError):
            pass
    text = raw.decode("utf-8-sig")
    out = json.dumps({**manifest, "artifact_sha256": digest}, indent=_json_indent(text),
                     ensure_ascii=raw.isascii())
    for ending in ("\r\n", "\n", "\r"):
        if text.endswith(ending):
            out += ending
            break
    return (b"\xef\xbb\xbf" if raw.startswith(b"\xef\xbb\xbf") else b"") + out.encode("utf-8")


def append(
    sdrf: str | Path,
    *,
    step: str,
    actor: dict[str, Any],
    record_path: str | Path | None = None,
    base_sdrf: str | Path | None = None,
    dataset: str | None = None,
    review_report: str | Path | None = None,
    verdict: str | None = None,
    independent: bool = False,
    findings: str | Path | None = None,
    changes: dict[str, Any] | None = None,
    diff_from: str | Path | None = None,
    addresses: Iterable[dict[str, Any]] = (),
    evidence: str | Path | None = None,
    cost: dict[str, Any] | None = None,
    note: str | None = None,
    recorded_at: str | None = None,
    keep_evidence_digest: bool = False,
    reasons: Iterable[dict[str, Any]] = (),
    reason_default: dict[str, Any] | None = None,
    qc: str | Path | None = None,
    messages: list[str] | None = None,
) -> tuple[Path, dict[str, Any]]:
    """Append one entry (creating the record if needed) and write the record back.

    Refuses, with ProvenanceInputError and nothing written, when the result would fail
    `record_errors`: for instance a review appended after the SDRF changed without an entry.

    For a manual-edit or bulk-update (`EVIDENCE_FOLLOWS`), when the evidence manifest exists and
    its artifact_sha256 describes the version just edited (it equals the entry's sha256_before, or,
    after a trailing run of stamp entries, a digest `check` accepts for it), `append` sets
    artifact_sha256 to the new digest and records evidence_sha256 of the updated manifest. Both
    edits leave the sources and claims as they were: the change needs no new source. A manifest
    bound to an older version is left alone (`check` reports it as before), and so is any manifest
    with `keep_evidence_digest`. Other steps never touch the manifest: a stamp keeps it on the
    reviewed digest, and annotate, review, revise and import leave it to the producer, who
    re-checks the claims against the rebuilt table. Both files are written through a temporary file
    and a rename. Notes on the manifest are added to `messages`.

    A new record starts from `base_sdrf`, else from `diff_from` (the published SDRF a correction
    was diffed against). When that first entry is a manual-edit by a person and no evidence
    manifest exists, `append` writes a minimal one (`minimal_manifest`): the pull request
    description is its source and `note` the evidence of one claim per changed column.

    A changing step (revise, stamp, manual-edit, bulk-update) that changed nothing since the last
    entry (or the base) is refused.

    Every entry gets entry_version 2, and the record schema_version 2 (an older record is raised to
    2; its entries stay as they were). A changing step with `diff_from` (and no `changes` given by
    hand) records `changes.values`, the changed cells grouped by column and old and new value
    (`value_groups`). `reasons` are rules {column, occurrence?, from?, to?, reason} (`load_reasons`,
    `parse_reason_rule`): the most specific rule that matches a group gives its reason, and a rule
    that matches no group is refused. `reason_default` becomes `changes.reason`, the reason of every
    group without its own. A revise, bulk-update or manual-edit given some reasons is refused unless
    every group has one; given none at all (an older caller), it is written without reasons and a
    warning goes to `messages` (`provenance summary` counts its cells as unrecorded). Defaults: a person's
    manual-edit gets its note, a stamp ``{"rule": "stamp"}``, and the groups of a person's first
    correction cite the claims of the minimal manifest (``correction-1`` ...). A finding reason must
    also be in `addresses`, and a claim reason must name a claim id of the evidence manifest.

    `qc` is a report of `sdrf-tools qc --json` for the SDRF as it is now: it must pass the qc-report
    schema and its artifact_sha256 must be the SDRF's digest; the entry stores its metric values
    (`qc_block`) and the record gets schema_version 3; a finding with an error_class raises it to 4."""
    sdrf = Path(sdrf)
    record_file = Path(record_path) if record_path else record_path_for(sdrf)
    evidence_file = Path(evidence) if evidence else evidence_path_for(sdrf)
    digest = sdrf_digest(sdrf)
    if any(line.startswith((b"<<<<<<< ", b">>>>>>> ")) for line in sdrf.read_bytes().splitlines()):
        raise ProvenanceInputError(f"{sdrf} has git conflict markers (<<<<<<< ... >>>>>>>): resolve the conflict "
                                   "in the SDRF first")
    start = Path(base_sdrf or diff_from) if (base_sdrf or diff_from) else None
    if record_file.exists():
        if base_sdrf:
            raise ProvenanceInputError("--base-sdrf applies only when the record is created; "
                                       f"{record_file} already exists (if this record is not on main yet, "
                                       "delete it and run append again)")
        record = load_json(record_file, "provenance record")
        errors = record_errors(record)
        if errors:
            raise ProvenanceInputError(f"{record_file} is not valid: " + "; ".join(errors))
        before = record["entries"][-1]["sha256_after"]
        described = stamp_tail_digests(record)
        last = f"entries[{len(record['entries']) - 1}]"
        created = False
        old_version = record["schema_version"]
    else:
        record = {"schema_version": SCHEMA_VERSION, "dataset": dataset or dataset_for(sdrf),
                  "artifact": sdrf.name, "entries": []}
        old_version = None
        before = sdrf_digest(start) if start else None
        described = {before} if before else set()
        last = f"the published SDRF {start}"
        created = True
    qc_entry = qc_block(qc, digest) if qc else None
    target_version = max(record["schema_version"], SCHEMA_VERSION, QC_SCHEMA_VERSION if qc_entry else 0)
    raised = old_version is not None and old_version != target_version
    record["schema_version"] = target_version
    person = step == "manual-edit" and actor.get("kind") == "human"
    restore = (f"restore the sidecars from main (git checkout upstream/main -- {record_file} {evidence_file}; "
               "delete them if main has none)")
    # Never suggest writing the published copy over the SDRF itself.
    target = diff_from if diff_from and Path(diff_from).resolve() != sdrf.resolve() else "/tmp/published.sdrf.tsv"
    fetch = f"git show upstream/main:{sdrf} > {target}"
    if step in CHANGING_STEPS:
        if digest == before:
            message = f"nothing changed since {last}; edit the SDRF first"
            if person and created:
                message += (f". If you did edit it, {start} is not the published SDRF: take it with {fetch} "
                            f"(if git diff upstream/main -- {sdrf} is empty, your edit is already on main)")
            elif person:
                message += (f". If you already ran append, the sidecars describe this SDRF: commit them with it "
                            f"(git add {sdrf} {record_file} {evidence_file}). To change the entry (its note, say), "
                            f"{restore} and append again. If git diff upstream/main -- {sdrf} is empty, your edit "
                            "is already on main")
            raise ProvenanceInputError(message)
        if not diff_from and not changes:
            raise ProvenanceInputError(f"--step {step} records what changed: pass --diff-from <SDRF before your edit> "
                                       "(or --columns with --cells-changed)")
    if diff_from and before is not None:
        from_digest = sdrf_digest(diff_from)
        if from_digest == digest:
            raise ProvenanceInputError(
                f"--diff-from {diff_from} is the edited SDRF itself (sha256 {digest[:12]}): it must be the version "
                f"before your edit. Take the published one with {fetch}")
        if from_digest != before:
            recorded = {e.get(k) for e in record["entries"] for k in ("sha256_before", "sha256_after")}
            message = (f"--diff-from {diff_from} (sha256 {from_digest[:12]}) is not the version the last entry "
                       f"recorded ({last}.sha256_after {before[:12]}). ")
            if from_digest in recorded:
                message += f"To record all your edits as one entry, {restore} and append again with --diff-from " \
                           "the published SDRF"
            else:
                message += (f"--diff-from must be the published SDRF ({fetch}). If it is, your sidecars are not "
                            f"main's: {restore} and append again")
            raise ProvenanceInputError(message)
    write_manifest = created and before is not None and person and not evidence_file.exists()
    if write_manifest and not (note and note.strip()):
        raise ProvenanceInputError("a person's first correction of a published SDRF writes a minimal evidence "
                                   f"manifest ({evidence_file}) whose claims quote --note: pass --note \"<what changed "
                                   "and why>; see the PR description\"")
    if person and not (note and note.strip()):
        raise ProvenanceInputError("a person's manual-edit records why: pass --note \"<what changed and why>; see the "
                                   "PR description\"")
    diffed = diff_tables(diff_from, sdrf) if diff_from else None
    if person and diffed is not None and not diffed["columns"] and not diffed["cells_changed"]:
        raise ProvenanceInputError(f"{sdrf} differs from {diff_from} in no cell (only in its encoding, such as a "
                                   "byte order mark or line endings): nothing to record as a correction")
    rules = list(reasons)
    kept: list[_Group] = []
    dropped: list[_Group] = []
    with_values = diffed is not None and step in CHANGING_STEPS and not changes
    if with_values:
        assert diff_from is not None
        kept, dropped = _cap(_groups(_compare(diff_from, sdrf)))
        used = _apply_reasons(kept + dropped, rules)
        stale = [rule for n, rule in enumerate(rules) if n not in used]
        if stale:
            raise ProvenanceInputError(
                "reason(s) that match no changed value: " + "; ".join(_describe_rule(r) for r in stale)
                + f" (columns changed: {', '.join(diffed['columns']) or 'none'}; --reasons-template lists the "
                "changed values)")
        if write_manifest:
            assert start is not None and note is not None
            claim_for = {column: claim["id"] for column, claim in _correction_claims(start, sdrf, note)}
            for _, group in kept + dropped:
                if "reason" not in group and group["column"] in claim_for:
                    group["reason"] = {"claim": claim_for[group["column"]]}
    elif rules:
        raise ProvenanceInputError("--reason and --reasons give reasons for changed values, which append computes for "
                                   "a revise, stamp, manual-edit or bulk-update with --diff-from; otherwise give "
                                   "--reason-default")
    default = reason_default
    if default is None and person:
        default = {"note": note}
    elif default is None and step == "stamp":
        default = {"rule": "stamp"}
    unreasoned: str | None = None
    if step in REASON_STEPS and reason_default is None:
        missing = [group for _, group in kept + dropped if "reason" not in group]
        how = ("Pass --reason 'COLUMN=finding:ENTRY:FINDING[+claim:ID]', --reasons FILE (the same command with "
               "--reasons-template prints one to fill in) or --reason-default SPEC")
        if with_values and missing and default is None:
            shown = "; ".join(_describe(group) for group in missing[:10])
            more = f" and {len(missing) - 10} more" if len(missing) > 10 else ""
            if rules:
                # Some reasons were given: the rest is an oversight, not a caller that records none.
                raise ProvenanceInputError(
                    f"--step {step} records why each value changed, and {len(missing)} changed value(s) have no "
                    f"reason: {shown}{more}. {how}")
            unreasoned = (f"warning: this {step} records no reason for its {len(missing)} changed value(s) "
                          f"({shown}{more}); `provenance summary` counts them as unrecorded. {how}")
        if not with_values and default is None:
            unreasoned = (f"warning: this {step} records no reason for its changes; `provenance summary` counts "
                          "them as unrecorded. Pass --reason-default SPEC (e.g. 'rule:fix:<pattern>' or 'note:<why>')")

    entry: dict[str, Any] = {
        "index": len(record["entries"]),
        "entry_version": ENTRY_VERSION,
        "step": step,
        "recorded_at": recorded_at or now_utc(),
        "actor": {k: v for k, v in actor.items() if v is not None},
        "sha256_before": before,
        "sha256_after": digest,
    }
    new_manifest: bytes | None = None
    notes: list[str] = []
    if write_manifest:
        assert start is not None and note is not None
        manifest = minimal_manifest(start, sdrf, record["dataset"], digest, note)
        if not manifest["claims"]:
            raise ProvenanceInputError(f"{sdrf} differs from {start} in no cell (only in its encoding, such as a "
                                       "byte order mark): nothing to record as a correction")
        errors = manifest_errors(manifest)
        if errors:
            raise ProvenanceInputError("cannot write a minimal evidence manifest: " + "; ".join(errors))
        new_manifest = (json.dumps(manifest, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
        entry["evidence_sha256"] = content_digest(new_manifest)
        notes.append(f"wrote minimal evidence manifest {evidence_file}")
    elif evidence or evidence_file.is_file():
        if not evidence_file.is_file():
            raise ProvenanceInputError(f"evidence manifest not found: {evidence_file}")
        entry["evidence_sha256"] = artifact_digest(evidence_file)
        if step in EVIDENCE_FOLLOWS and digest != before and keep_evidence_digest:
            notes.append(f"{evidence_file}: artifact_sha256 left as it was (--keep-evidence-digest)")
        elif step in EVIDENCE_FOLLOWS and digest != before:
            new_manifest, evidence_note = _follow_evidence(evidence_file, described, digest)
            if evidence_note:
                notes.append(evidence_note)
            if new_manifest is not None:
                entry["evidence_sha256"] = content_digest(new_manifest)
    if review_report:
        if verdict is not None:
            raise ProvenanceInputError("give --review-report or --verdict, not both")
        entry["review"] = _review_from_report(Path(review_report), digest)
        if findings:
            entry["review"]["findings"] = _findings_from_file(Path(findings))
    elif verdict is not None:
        entry["review"] = {"verdict": verdict, "independent": independent,
                           "findings": _findings_from_file(Path(findings)) if findings else []}
    elif findings:
        raise ProvenanceInputError("--findings needs --review-report or --verdict")
    if diffed is not None:
        changes = {**diffed, **(changes or {})}
    if changes:
        changes = dict(changes)
        if default is not None:
            changes["reason"] = default
        if with_values:
            changes["values"] = [group for _, group in kept]
            omitted = _buckets(dropped)
            if omitted:
                changes["omitted"] = omitted
        entry["changes"] = changes
    elif reason_default is not None:
        raise ProvenanceInputError(f"--reason-default gives the reason for changes, and this {step} entry records none")
    claims = cited_claims(entry)
    if claims:
        if new_manifest is not None:
            manifest_doc = json.loads(new_manifest.decode("utf-8-sig"))
        elif evidence_file.is_file():
            manifest_doc = load_json(evidence_file, "evidence manifest")
        else:
            raise ProvenanceInputError(f"the reasons cite claim(s) {', '.join(claims)}, but there is no evidence "
                                       f"manifest ({evidence_file}) to find them in")
        unknown = [c for c in claims if c not in _claim_ids(manifest_doc)]
        if unknown:
            raise ProvenanceInputError(f"the reasons cite claim(s) {', '.join(unknown)}, which {evidence_file.name} does "
                                       "not have (a claim needs an id to be cited)")
    if unreasoned and "changes" in entry:
        notes.append(unreasoned)
    # Findings and addresses may be malformed here: record_errors reports that below, and only then come their notes.
    classified = any(isinstance(f, dict) and "error_class" in f for f in entry.get("review", {}).get("findings", []))
    if classified and record["schema_version"] < ERROR_CLASS_SCHEMA_VERSION:
        target_version = record["schema_version"] = ERROR_CLASS_SCHEMA_VERSION
        raised = old_version is not None
    if raised:
        notes.append(f"{record_file}: schema_version raised to {target_version}; its entries are unchanged")
    addresses = list(addresses)
    if addresses:
        entry["addresses"] = addresses
    if qc_entry:
        entry["qc"] = qc_entry
    if cost:
        entry["cost"] = cost
    if note:
        entry["note"] = note

    record["entries"].append(entry)
    errors = record_errors(record)
    if errors:
        raise ProvenanceInputError("the entry would make the record invalid: " + "; ".join(errors))
    found = entry.get("review", {}).get("findings", [])
    unclassified = sum("error_class" not in f for f in found)
    if unclassified:
        notes.append(f"warning: {unclassified} of {len(found)} finding(s) have no error_class; `provenance summary` "
                     f"counts them as {UNCLASSIFIED}")
    silent = [f"{a['entry']}:{a['finding']}" for a in addresses if "resolution" not in a]
    if silent:
        notes.append(f"warning: --addresses {', '.join(silent)} give(s) no resolution, so `provenance summary` counts "
                     "neither a fix nor a rejection; write ENTRY:FINDING=fixed (set-not-available, rejected, deferred)")
    if new_manifest is not None:
        _write_atomic(evidence_file, new_manifest)
    _write_atomic(record_file, (json.dumps(record, indent=2, ensure_ascii=False) + "\n").encode("utf-8"))
    if messages is not None:
        messages.extend(notes)
    return record_file, entry


def qc_block(report_path: str | Path, digest: str) -> dict[str, Any]:
    """The qc block of an entry from a `sdrf-tools qc --json` report of the SDRF with content digest `digest`."""
    path = Path(report_path)
    try:
        raw = path.read_bytes()
    except OSError as exc:
        raise ProvenanceInputError(f"cannot read QC report {path}: {exc}") from exc
    try:
        report = json.loads(raw.decode("utf-8-sig"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ProvenanceInputError(f"QC report {path} is not JSON: {exc}") from exc
    errors = schema_errors(load_schema("qc-report"), report)
    if errors:
        raise ProvenanceInputError(f"QC report {path} is not valid (run sdrf-tools qc --json again): "
                                   + "; ".join(errors[:10]))
    if report["artifact_sha256"] != digest:
        raise ProvenanceInputError(
            f"QC report {path} describes sha256 {report['artifact_sha256'][:12]}, not the SDRF this entry records "
            f"({digest[:12]}): run sdrf-tools qc on the SDRF as it is now")
    return {
        "metric_version": report["metric_version"],
        "artifact_sha256": report["artifact_sha256"],
        "templates": [{"name": t["name"], "version": t["version"]} for t in report["templates"]],
        "values": {name: metric["value"] for name, metric in report["metrics"].items()},
        # what ran: a pass with parse_sdrf not run, or a structural ontology share, is not the same
        # observation as a full or OLS-checked one, so the series must say which it was
        "context": {
            "ontology_mode": report["metrics"]["ontology.valid"]["mode"],
            "validators": {name: report["metrics"]["validation"][name]["status"] for name in ("check", "parse_sdrf")},
            **({"pins_not_honoured": report["metrics"]["validation"]["parse_sdrf"]["pins_not_honoured"]}
               if report["metrics"]["validation"]["parse_sdrf"].get("pins_not_honoured") else {}),
        },
        "report_sha256": content_digest(raw),
        **({"evidence_sha256": report["evidence_manifest"]["sha256"]} if report["evidence_manifest"] else {}),
    }


def _row_ranges(rows: list[int]) -> str:
    """[1, 2, 3, 5] -> '1-3, 5'."""
    spans: list[list[int]] = []
    for row in sorted(set(rows)):
        if spans and row == spans[-1][1] + 1:
            spans[-1][1] = row
        else:
            spans.append([row, row])
    return ", ".join(str(a) if a == b else f"{a}-{b}" for a, b in spans)


def _correction_claims(published: str | Path, sdrf: str | Path, note: str) -> list[tuple[str, dict[str, Any]]]:
    """(column, claim) per changed column for `minimal_manifest`, with ids correction-1, correction-2, ..."""
    _, detail = _diff(published, sdrf)
    claims = []
    for n, (column, (rows, values)) in enumerate(detail.items(), start=1):
        span = _row_ranges(rows)
        location = f"{column} {'row' if span.isdigit() else 'rows'} {span}" if rows else column
        claims.append((column, {"id": f"correction-{n}", "location": location, "value": "; ".join(values),
                                "source_ids": ["pr"], "evidence": note}))
    return claims


def _claim_ids(manifest: Any) -> set[str]:
    claims = manifest.get("claims") if isinstance(manifest, dict) else None
    return {c["id"] for c in claims or [] if isinstance(c, dict) and isinstance(c.get("id"), str)}


def _describe_rule(rule: dict[str, Any]) -> str:
    sides = "".join(f" {side} {json.dumps(rule[side])}" for side in ("from", "to") if side in rule)
    occurrence = f" (occurrence {rule['occurrence']})" if "occurrence" in rule else ""
    return f"{rule['column']}{occurrence}{sides}"


def minimal_manifest(published: str | Path, sdrf: str | Path, dataset: str, digest: str, note: str) -> dict[str, Any]:
    """The evidence manifest `append` writes for a person's first correction of a published SDRF
    that has none: one source (the pull request description) and one claim per column that differs
    from `published` (id correction-1, correction-2, ...), its value the new values and its evidence
    the person's note."""
    claims = [claim for _, claim in _correction_claims(published, sdrf, note)]
    return {
        "schema_version": 1,
        "artifact": Path(sdrf).name,
        "artifact_sha256": digest,
        "dataset": dataset,
        "sources": [{"id": "pr", "kind": "correction", "location": "pull request description"}],
        "claims": claims,
    }


def _follow_evidence(evidence_file: Path, described: set[str], digest: str) -> tuple[bytes | None, str | None]:
    """(new manifest bytes or None, a note for the user or None); see `append`."""
    try:
        raw = evidence_file.read_bytes()
        manifest = json.loads(raw.decode("utf-8-sig"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ProvenanceInputError(f"cannot read evidence manifest {evidence_file}: {exc}") from exc
    current = manifest.get("artifact_sha256") if isinstance(manifest, dict) else None
    if not isinstance(current, str):
        return None, None
    if current == digest:
        return None, f"{evidence_file}: artifact_sha256 already is the new digest {digest[:12]}"
    if current not in described:
        return None, (f"{evidence_file}: artifact_sha256 left as it was; it does not describe the version "
                      "just edited (check reports it)")
    return (_manifest_with_digest(raw, manifest, digest),
            f"{evidence_file}: artifact_sha256 updated to {digest[:12]} (was {current[:12]})")


# --- summary --------------------------------------------------------------------------------------

def _actor_label(actor: dict[str, Any]) -> str:
    return actor["name"] if "version" not in actor else f"{actor['name']} {actor['version']}"


#: Kinds `summary` counts cells by; a reason's kind is the first of finding, claim, rule, note it
#: has, and a rule `stamp` (or a stamp entry without a reason) is `stamp`.
REASON_KINDS = ("finding", "claim", "rule", "note", "stamp", "unrecorded")
_STAMP_REASON = {"rule": "stamp"}


def reason_kind(reason: dict[str, Any] | None) -> str:
    if not reason:
        return "unrecorded"
    for kind in ("finding", "claim"):
        if kind in reason:
            return kind
    if "rule" in reason:
        return "stamp" if reason["rule"] == "stamp" else "rule"
    return "note" if "note" in reason else "unrecorded"


def reason_label(reason: dict[str, Any] | None, record: dict[str, Any], resolutions: dict[tuple[int, int], str],
                 manifest: dict[str, Any] | None = None) -> str:
    """A reason for people: the finding with its review entry, category, severity and resolution;
    the claim with its sources (kind: location) from the manifest; the rule; the note."""
    if not reason:
        return "unrecorded"
    entries = record["entries"]
    parts = []
    if "finding" in reason:
        target, ref = reason["finding"]["entry"], reason["finding"]["finding"]
        findings = entries[target].get("review", {}).get("findings", []) if 0 <= target < len(entries) else []
        position = _finding_position(findings, ref)
        if position is None:
            parts.append(f"finding {ref} of entries[{target}]")
        else:
            finding = findings[position]
            parts.append(f"finding {ref} of review entries[{target}] ({finding['category']}, {finding['severity']}, "
                         f"{resolutions.get((target, position), finding['resolution'])})")
    if "claim" in reason:
        claim = reason["claim"]
        if manifest is None:
            parts.append(f"claim {claim}")
        else:
            found = next((c for c in manifest.get("claims", []) if isinstance(c, dict) and c.get("id") == claim), None)
            if found is None:
                parts.append(f"claim {claim} (not in the evidence manifest)")
            else:
                sources = {s.get("id"): s for s in manifest.get("sources", []) if isinstance(s, dict)}
                cited = [sources.get(sid, {"kind": "?", "location": sid}) for sid in found.get("source_ids", [])]
                where = "; ".join(f"{s.get('kind')}: {s.get('location')}" for s in cited)
                parts.append(f"claim {claim} ({where})" if where else f"claim {claim}")
    if "rule" in reason:
        parts.append("stamp" if reason["rule"] == "stamp" else f"rule {reason['rule']}")
    if "note" in reason:
        parts.append(f"note {json.dumps(reason['note'], ensure_ascii=False)}")
    return " + ".join(parts)


def _attributed(entry: dict[str, Any]) -> list[tuple[dict[str, Any] | None, int, str, dict[str, Any] | None]]:
    """(reason, cells, column, group or None) for the changes of one entry: per group and omitted
    bucket when it has values, else its cells_changed with changes.reason. A stamp without a
    reason counts as stamp; any other change without one as unrecorded (reason None)."""
    changes = entry.get("changes")
    if not changes:
        return []
    fallback = _STAMP_REASON if entry["step"] == "stamp" else None
    if "values" not in changes:
        reason = changes.get("reason") or fallback
        columns = changes["columns"] or ["(no column)"]
        # The cells are not split by column: all of them go to the first.
        return [(reason, changes["cells_changed"] if n == 0 else 0, column, None) for n, column in enumerate(columns)]
    return [(effective_reason(item, changes) or fallback, item["cells"], item["column"], item)
            for item in changes["values"] + changes.get("omitted", [])]


@dataclass
class RecordSummary:
    path: str
    dataset: str
    artifact: str
    entries: int
    steps: dict[str, int]
    rounds: int
    models: dict[str, list[str]]
    agents: dict[str, list[str]]
    final_verdict: str | None
    #: An independent review covers the final content with only stamps after it.
    final_reviewed: bool
    #: Manual-edit entries by a person after the last independent PASS review (`human_edits_after_review`).
    human_edits_after_review: list[int]
    findings: dict[str, dict[str, int]]
    #: error_class (or `unclassified`) -> resolution -> count.
    findings_by_error_class: dict[str, dict[str, int]]
    cells_changed: int
    #: One item per distinct reason over all entries: {reason, kind, label, cells, columns, entries}.
    decisions: list[dict[str, Any]] = field(default_factory=list)
    #: Changed cells per reason kind (REASON_KINDS); they add up to cells_changed.
    cells_by_reason_kind: dict[str, int] = field(default_factory=dict)
    #: Changed cells whose old and new values the record does not hold (entries without
    #: changes.values, and omitted groups), so no check can compare them with a diff.
    cells_unverifiable_values: int = 0
    #: With `trail`: every group and omitted bucket, with its entry, actor and reason.
    trail: list[dict[str, Any]] | None = None
    #: The qc block of every entry that has one: {entry, step, actor, metric_version, values}.
    qc: list[dict[str, Any]] = field(default_factory=list)
    #: Severity (lower-cased) -> resolution -> count, over every finding of every review.
    findings_by_severity: dict[str, dict[str, int]] = field(default_factory=dict)
    #: Number of revise entries: how many times the producer answered a review.
    revise_rounds: int = 0
    #: Producer models and actor versions (bundle version and commit) of the entries before the last qc
    #: block, the month of that block, and what the block observed (its context and templates): the
    #: groups `CorpusSummary.qc_final` aggregates by. Not written by to_dict.
    qc_final_groups: dict[str, list[str]] = field(default_factory=dict)

    @classmethod
    def of(cls, path: str, record: dict[str, Any], manifest: dict[str, Any] | None = None,
           trail: bool = False) -> RecordSummary:
        entries = record["entries"]
        models: dict[str, set[str]] = defaultdict(set)
        agents: dict[str, set[str]] = defaultdict(set)
        for entry in entries:
            actor = entry["actor"]
            agents[actor["role"]].add(_actor_label(actor))
            if "model" in actor:
                models[actor["role"]].add(actor["model"])
        findings: dict[str, Counter[str]] = defaultdict(Counter)
        classes: dict[str, Counter[str]] = defaultdict(Counter)
        severities: dict[str, Counter[str]] = defaultdict(Counter)
        resolutions = effective_resolutions(record)
        for (i, k), resolution in resolutions.items():
            finding = entries[i]["review"]["findings"][k]
            findings[finding["category"].strip().lower()][resolution] += 1
            classes[finding.get("error_class", UNCLASSIFIED)][resolution] += 1
            severities[finding["severity"].strip().lower()][resolution] += 1
        reviews = [e for e in entries if e["step"] == "review"]
        decisions: dict[str, dict[str, Any]] = {}
        kinds: Counter[str] = Counter({kind: 0 for kind in REASON_KINDS})
        unverifiable = 0
        lines: list[dict[str, Any]] = []
        for i, entry in enumerate(entries):
            changes = entry.get("changes")
            if not changes:
                continue
            if "values" not in changes:
                unverifiable += changes["cells_changed"]
            for reason, cells, column, item in _attributed(entry):
                kinds[reason_kind(reason)] += cells
                if item is not None and "groups" in item:
                    unverifiable += cells
                if reason is not None:
                    decision = decisions.setdefault(json.dumps(reason, sort_keys=True), {
                        "reason": reason, "kind": reason_kind(reason),
                        "label": reason_label(reason, record, resolutions, manifest),
                        "cells": 0, "columns": [], "entries": []})
                    decision["cells"] += cells
                    if column not in decision["columns"]:
                        decision["columns"].append(column)
                    if i not in decision["entries"]:
                        decision["entries"].append(i)
                if trail and item is not None:
                    line = {"entry": i, "step": entry["step"], "actor": _actor_label(entry["actor"]),
                            **{k: v for k, v in item.items() if k != "reason"},
                            "reason": reason, "label": reason_label(reason, record, resolutions, manifest)}
                    lines.append(line)
                elif trail and cells:
                    lines.append({"entry": i, "step": entry["step"], "actor": _actor_label(entry["actor"]),
                                  "column": ", ".join(changes["columns"]), "cells": cells, "reason": reason,
                                  "label": reason_label(reason, record, resolutions, manifest)})
        return cls(
            path=path,
            dataset=record["dataset"],
            artifact=record["artifact"],
            entries=len(entries),
            steps=dict(Counter(e["step"] for e in entries)),
            rounds=len(reviews),
            models={role: sorted(v) for role, v in sorted(models.items())},
            agents={role: sorted(v) for role, v in sorted(agents.items())},
            final_verdict=reviews[-1]["review"]["verdict"] if reviews else None,
            final_reviewed=reviewed_final(record) is not None,
            human_edits_after_review=human_edits_after_review(record),
            findings={c: dict(sorted(r.items())) for c, r in sorted(findings.items())},
            findings_by_error_class={c: dict(sorted(r.items())) for c, r in sorted(classes.items())},
            cells_changed=sum(e.get("changes", {}).get("cells_changed", 0) for e in entries),
            decisions=sorted(decisions.values(), key=lambda d: (-d["cells"], d["label"])),
            cells_by_reason_kind=dict(kinds),
            cells_unverifiable_values=unverifiable,
            trail=lines if trail else None,
            qc=[{"entry": i, "step": e["step"], "actor": _actor_label(e["actor"]),
                 "metric_version": e["qc"]["metric_version"], "values": e["qc"]["values"],
                 **({"context": e["qc"]["context"]} if "context" in e["qc"] else {})}
                for i, e in enumerate(entries) if "qc" in e],
            findings_by_severity={s: dict(sorted(r.items())) for s, r in sorted(severities.items())},
            revise_rounds=sum(e["step"] == "revise" for e in entries),
            qc_final_groups=_qc_final_groups(entries),
        )

    def to_dict(self) -> dict[str, Any]:
        # qc_final_groups is internal: CorpusSummary.qc_final reports what it is used for
        return {k: v for k, v in self.__dict__.items()
                if not (k == "trail" and v is None) and k != "qc_final_groups"}

    def _render_decisions(self) -> list[str]:
        if not self.cells_changed and not self.decisions:
            return []
        changing = {e for d in self.decisions for e in d["entries"]}
        columns = {c for d in self.decisions for c in d["columns"]}
        unrecorded = self.cells_by_reason_kind.get("unrecorded", 0)
        reasoned = sum(d["cells"] for d in self.decisions)
        lines = [f"  decisions: {self.cells_changed} cells changed"
                 + (f"; {reasoned} of them with a reason, in {len(columns)} column{'' if len(columns) == 1 else 's'} "
                    f"by {len(changing)} entr{'y' if len(changing) == 1 else 'ies'}" if self.decisions else "")]
        for decision in self.decisions:
            lines.append(f"    {decision['cells']} cells ({', '.join(decision['columns'])}): {decision['label']}")
        lines.append(f"    unrecorded (no reason in the record): {unrecorded} cells")
        if self.cells_unverifiable_values:
            lines.append(f"    cells whose values the record does not hold: {self.cells_unverifiable_values}")
        return lines

    def _render_qc(self) -> list[str]:
        if not self.qc:
            return []
        names = list(dict.fromkeys(name for item in self.qc for name in item["values"]))
        lines = ["  qc series (" + ", ".join(sorted({item["metric_version"] for item in self.qc})) + "):"]
        for item in self.qc:
            shown = []
            for name in names:
                value = item["values"].get(name)
                text = ("-" if value is None else ("pass" if value else "FAIL") if isinstance(value, bool)
                        else f"{value:.3f}")
                shown.append(f"{name} {text}")
            context = item.get("context")
            if context:
                v = context["validators"]
                pins = (f"; parse_sdrf did not honour {', '.join(context['pins_not_honoured'])}"
                        if context.get("pins_not_honoured") else "")
                shown.append(f"[ontology {context['ontology_mode']}; check {v['check']}, parse_sdrf {v['parse_sdrf']}{pins}]")
            lines.append(f"    entries[{item['entry']}] {item['step']} by {item['actor']}: " + ", ".join(shown))
        return lines

    def _render_trail(self) -> list[str]:
        lines = ["  trail:"]
        for item in self.trail or []:
            head = f"    entries[{item['entry']}] {item['step']} by {item['actor']}: {item['column']}"
            if "occurrence" in item:
                head += f" (occurrence {item['occurrence']})"
            if "groups" in item:
                change = f"{item['groups']} more groups, {item['cells']} cells (values not recorded)"
            elif item.get("header"):
                change = f"header {json.dumps(item['from'])} -> {json.dumps(item['to'])}"
            elif "from" in item:
                change = (f"{json.dumps(item['from'], ensure_ascii=False)} -> "
                          f"{json.dumps(item['to'], ensure_ascii=False)} ({item['cells']} cells)")
            else:
                change = f"{item['cells']} cells (values not recorded)"
            lines.append(f"{head}: {change}; {item['label']}")
        return lines

    def render(self) -> str:
        lines = [f"{self.dataset} ({self.artifact}): {self.entries} entries, {self.rounds} review round(s)"]
        for role in sorted(set(self.agents) | set(self.models)):
            models = ", ".join(self.models.get(role, [])) or "-"
            lines.append(f"  {role}: {', '.join(self.agents.get(role, []))}; models: {models}")
        reviewed = "independently reviewed" if self.final_reviewed else "NOT independently reviewed"
        lines.append(f"  final verdict: {self.final_verdict or 'none'}; final content {reviewed}")
        if self.human_edits_after_review:
            lines.append("  final content has a person's edits that no review entry covers: entries "
                         + ", ".join(map(str, self.human_edits_after_review)))
        if self.revise_rounds:
            lines.append(f"  revise rounds: {self.revise_rounds}")
        lines.append(f"  cells changed (as recorded): {self.cells_changed}")
        for severity, counts in self.findings_by_severity.items():
            lines.append(f"  findings by severity {severity}: " + ", ".join(f"{k} {v}" for k, v in counts.items()))
        for category, counts in self.findings.items():
            lines.append(f"  findings {category}: " + ", ".join(f"{k} {v}" for k, v in counts.items()))
        if set(self.findings_by_error_class) - {UNCLASSIFIED}:  # an older record has nothing to show
            for error_class, counts in self.findings_by_error_class.items():
                lines.append(f"  error class {error_class}: " + ", ".join(f"{k} {v}" for k, v in counts.items()))
        lines += self._render_decisions()
        lines += self._render_qc()
        if self.trail is not None:
            lines += self._render_trail()
        return "\n".join(lines)


@dataclass
class CorpusSummary:
    records: list[RecordSummary] = field(default_factory=list)
    invalid: dict[str, list[str]] = field(default_factory=dict)
    #: Directories searched that held no record, so an empty summary is not silent.
    empty: list[str] = field(default_factory=list)

    def totals(self) -> dict[str, Any]:
        # Datasets, not records: one dataset may have several SDRFs (PXD1-tmt, PXD1-silac).
        producing: dict[str, set[str]] = defaultdict(set)
        reviewing: dict[str, set[str]] = defaultdict(set)
        findings: dict[str, Counter[str]] = defaultdict(Counter)
        classes: dict[str, Counter[str]] = defaultdict(Counter)
        rounds: Counter[int] = Counter()
        revise_rounds: Counter[int] = Counter()
        severities: dict[str, Counter[str]] = defaultdict(Counter)
        for summary in self.records:
            revise_rounds[summary.revise_rounds] += 1
            for severity, counts in summary.findings_by_severity.items():
                severities[severity].update(counts)
            for model in summary.models.get("producer", []):
                producing[model].add(summary.dataset)
            for model in summary.models.get("reviewer", []):
                reviewing[model].add(summary.dataset)
            rounds[summary.rounds] += 1
            for category, counts in summary.findings.items():
                findings[category].update(counts)
            for error_class, counts in summary.findings_by_error_class.items():
                classes[error_class].update(counts)
        reviewed = sum(s.final_reviewed for s in self.records)
        # A dataset counts as reviewed when the final content of every one of its records was.
        dataset_reviewed: dict[str, bool] = {}
        for summary in self.records:
            dataset_reviewed[summary.dataset] = dataset_reviewed.get(summary.dataset, True) and summary.final_reviewed
        reviewed_datasets = sum(dataset_reviewed.values())
        # Not independently reviewed, but with a person's edits that no review entry covers: counted apart,
        # never as reviewed. A dataset counts when any of its records is.
        human = sum(bool(s.human_edits_after_review) for s in self.records)
        human_datasets = len({s.dataset for s in self.records if s.human_edits_after_review})
        by_kind = {kind: sum(s.cells_by_reason_kind.get(kind, 0) for s in self.records) for kind in REASON_KINDS}
        cells = sum(by_kind.values())
        return {
            "records": len(self.records),
            "invalid_records": len(self.invalid),
            "datasets": len({s.dataset for s in self.records}),
            "datasets_per_producing_model": _count_sets(producing),
            "datasets_per_reviewing_model": _count_sets(reviewing),
            "records_per_review_rounds": {str(k): v for k, v in sorted(rounds.items())},
            "records_final_content_independently_reviewed": reviewed,
            "datasets_final_content_independently_reviewed": reviewed_datasets,
            "datasets_final_content_independently_reviewed_share": (
                round(reviewed_datasets / len(dataset_reviewed), 4) if dataset_reviewed else None),
            "records_final_content_human_edited_after_review": human,
            "datasets_final_content_human_edited_after_review": human_datasets,
            "datasets_final_content_human_edited_after_review_share": (
                round(human_datasets / len(dataset_reviewed), 4) if dataset_reviewed else None),
            "records_per_revise_rounds": {str(k): v for k, v in sorted(revise_rounds.items())},
            "findings_by_category": {c: dict(sorted(r.items())) for c, r in sorted(findings.items())},
            "findings_by_severity": {c: dict(sorted(r.items())) for c, r in sorted(severities.items())},
            "findings_by_error_class": {c: dict(sorted(r.items())) for c, r in sorted(classes.items())},
            "findings_fixed_by_category": {c: r["fixed"] for c, r in sorted(findings.items()) if r.get("fixed")},
            "cells_changed": sum(s.cells_changed for s in self.records),
            "cells_changed_by_reason_kind": by_kind,
            "cells_with_recorded_reason_share": (
                round((cells - by_kind["unrecorded"]) / cells, 4) if cells else None),
            "qc_final": self.qc_final(),
        }

    def qc_final(self) -> dict[str, Any]:
        """The last qc block of each record, aggregated per metric_version and per observation (the
        block's context and templates; see _qc_observation): values of different versions or
        observations are not comparable and are never averaged together. Within one, over all records
        and per group (QC_GROUPINGS). Means are unweighted per record; a record with several producer
        models or versions counts in each of their groups, so the groups need not add up to `all`."""
        out: dict[str, dict[str, Any]] = {}
        by_key: dict[tuple[str, str], list[RecordSummary]] = defaultdict(list)
        for summary in self.records:
            if summary.qc:
                by_key[(summary.qc[-1]["metric_version"], summary.qc_final_groups["observation"][0])].append(summary)
        for (version, observation), summaries in sorted(by_key.items()):
            result: dict[str, Any] = {"all": _qc_means([s.qc[-1] for s in summaries])}
            for grouping in QC_GROUPINGS:
                groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
                for s in summaries:
                    for group in s.qc_final_groups.get(grouping, ["none"]):
                        groups[group].append(s.qc[-1])
                result[grouping] = {g: _qc_means(blocks) for g, blocks in sorted(groups.items())}
            out.setdefault(version, {})[observation] = result
        return out

    def to_dict(self) -> dict[str, Any]:
        return {"totals": self.totals(), "records": [s.to_dict() for s in self.records], "invalid": self.invalid,
                "empty_directories": self.empty}

    @property
    def exit_code(self) -> int:
        return 1 if self.invalid else 0

    def render(self) -> str:
        blocks = [s.render() for s in self.records]
        if len(self.records) > 1 or self.invalid:
            t = self.totals()
            lines = [f"Corpus: {t['records']} record(s) for {t['datasets']} dataset(s)"]
            if t["records"]:
                lines.append(f"  datasets whose final content was independently reviewed (every record): "
                             f"{t['datasets_final_content_independently_reviewed']} of {t['datasets']}")
                lines.append(f"  records whose final content was independently reviewed: "
                             f"{t['records_final_content_independently_reviewed']} of {t['records']}")
                lines.append(f"  datasets whose final content has a person's edits that no review entry covers "
                             f"(not counted as reviewed): {t['datasets_final_content_human_edited_after_review']} "
                             f"of {t['datasets']}")
            for key, title in (("datasets_per_producing_model", "datasets per producing model"),
                               ("datasets_per_reviewing_model", "datasets per reviewing model"),
                               ("records_per_review_rounds", "records per number of review rounds"),
                               ("records_per_revise_rounds", "records per number of revise rounds"),
                               ("findings_fixed_by_category", "findings fixed per category")):
                if t[key]:
                    lines.append(f"  {title}: " + ", ".join(f"{k} {v}" for k, v in t[key].items()))
            if set(t["findings_by_error_class"]) - {UNCLASSIFIED}:
                lines.append("  findings per error class: " + "; ".join(
                    f"{c} " + ", ".join(f"{k} {v}" for k, v in r.items())
                    for c, r in t["findings_by_error_class"].items()))
            if t["findings_by_severity"]:
                lines.append("  findings per severity: " + "; ".join(
                    f"{c} " + ", ".join(f"{k} {v}" for k, v in r.items()) for c, r in t["findings_by_severity"].items()))
            lines.append(f"  cells changed: {t['cells_changed']}")
            lines += _render_qc_final(t["qc_final"])
            if t["cells_with_recorded_reason_share"] is not None:
                lines.append("  cells changed per reason kind: " + ", ".join(
                    f"{k} {v}" for k, v in t["cells_changed_by_reason_kind"].items() if v)
                    + f" (share with a recorded reason: {t['cells_with_recorded_reason_share']})")
            blocks.append("\n".join(lines))
        for path, errors in self.invalid.items():
            blocks.append(f"{path}: not summarised, {len(errors)} problem(s):\n"
                          + "\n".join(f"  - {e}" for e in errors))
        blocks += [f"no *{RECORD_SUFFIX} found under {path}" for path in self.empty]
        return "\n\n".join(blocks)


def _qc_final_groups(entries: list[dict[str, Any]]) -> dict[str, list[str]]:
    """The groups the last qc block of a record is aggregated by: the producer models and producer
    versions (``actor.version``: for an sdrf-* agent the bundle version plus the commit) of the entries
    up to it, and the month (YYYY-MM) it was recorded. Empty when no entry has a qc block."""
    last = max((i for i, e in enumerate(entries) if "qc" in e), default=None)
    if last is None:
        return {}
    producers = [e["actor"] for e in entries[: last + 1] if e["actor"]["role"] == "producer"]
    return {
        "producing_model": sorted({a["model"] for a in producers if "model" in a}) or ["none"],
        "producer_version": sorted({f"{a['name']} {a['version']}" for a in producers if "version" in a}) or ["none"],
        "month": [entries[last]["recorded_at"][:7]],
        "observation": [_qc_observation(entries[last]["qc"])],
    }


def _qc_observation(qc: dict[str, Any]) -> str:
    """What a qc block observed, as a label: the ontology.valid mode, whether each validator ran (pass
    and fail both mean it ran; `not run` and `error` are kept apart), pins parse_sdrf did not honour,
    and the templates. The schema calls values with different contexts different observations, and
    the templates set what completeness counts, so qc_final never averages across these labels. A
    block from before the context was recorded is `context not recorded`."""
    context = qc.get("context")
    if context is None:
        label = "context not recorded"
    else:
        ran = {name: "ran" if status in ("pass", "fail") else status
               for name, status in context["validators"].items()}
        label = f"ontology {context['ontology_mode']}; check {ran['check']}, parse_sdrf {ran['parse_sdrf']}"
        if context.get("pins_not_honoured"):
            label += "; parse_sdrf pins not honoured"
    templates = sorted(f"{t['name']} {t['version']}" for t in qc.get("templates", []))
    return label + "; templates " + (", ".join(templates) if templates else "none")


#: The groupings of `CorpusSummary.qc_final`.
QC_GROUPINGS = ("producing_model", "producer_version", "month")


def _qc_means(blocks: list[dict[str, Any]]) -> dict[str, Any]:
    """Per metric: the mean of the numeric values, or for a pass/fail metric the share that passed, over
    the blocks that have a value; `n` per metric says how many had one."""
    names = list(dict.fromkeys(name for block in blocks for name in block["values"]))
    means: dict[str, Any] = {}
    for name in names:
        values = [b["values"].get(name) for b in blocks]
        values = [float(v) for v in values if v is not None and not isinstance(v, str)]
        means[name] = {"mean": round(sum(values) / len(values), 4) if values else None, "n": len(values)}
    return {"records": len(blocks), "metrics": means}


def _render_qc_final(qc_final: dict[str, Any]) -> list[str]:
    def means(block: dict[str, Any]) -> str:
        shown = [f"{name} {'-' if m['mean'] is None else format(m['mean'], '.3f')}"
                 for name, m in block["metrics"].items()]
        return f"{block['records']} record(s): " + ", ".join(shown)
    lines = []
    for version, observations in qc_final.items():
        for observation, result in observations.items():
            lines.append(f"  qc of the final entry ({version}; {observation}), mean or pass share; "
                         f"all {means(result['all'])}")
            for grouping in QC_GROUPINGS:
                for group, block in result[grouping].items():
                    lines.append(f"    {grouping} {group}: {means(block)}")
    return lines


def _count_sets(groups: dict[str, set[str]]) -> dict[str, int]:
    return dict(sorted(((k, len(v)) for k, v in groups.items()), key=lambda item: (-item[1], item[0])))


def _sibling_manifest(record_file: Path) -> dict[str, Any] | None:
    """The evidence manifest next to a record (<stem>.evidence.json), or None."""
    name = record_file.name
    if not name.endswith(RECORD_SUFFIX):
        return None
    manifest_file = record_file.with_name(name[: -len(RECORD_SUFFIX)] + EVIDENCE_SUFFIX)
    try:
        manifest = json.loads(manifest_file.read_bytes().decode("utf-8-sig"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return None
    return manifest if isinstance(manifest, dict) else None


def summarise(paths: Iterable[str | Path], trail: bool = False) -> CorpusSummary:
    """Summarise records, given as files or as directories searched recursively for *.provenance.json.
    Facts and counts only: no score. Claims in reasons are labelled from the sibling evidence
    manifest when there is one; `trail` lists every changed-value group."""
    files: list[Path] = []
    corpus = CorpusSummary()
    for path in map(Path, paths):
        if path.is_dir():
            found = sorted(path.rglob("*" + RECORD_SUFFIX))
            if not found:
                corpus.empty.append(str(path))
            files.extend(found)
        else:
            files.append(path)
    for file in files:
        try:
            record = load_json(file, "provenance record")
        except ProvenanceInputError as exc:
            corpus.invalid[str(file)] = [str(exc)]
            continue
        errors = record_errors(record)
        if errors:
            corpus.invalid[str(file)] = errors
        else:
            corpus.records.append(RecordSummary.of(str(file), record, _sibling_manifest(file), trail=trail))
    return corpus
