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
source, one claim per changed column quoting ``--note``).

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

SCHEMA_VERSION = 1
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
    for i, entry in enumerate(entries):
        where = f"entries[{i}]"
        step = entry["step"]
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


def _evidence_problems(evidence: Path, accepted: set[str], sdrf: Path, digest: str) -> list[str]:
    """`accepted`: the final digest, plus the digests a trailing run of stamps passed through."""
    if not evidence.is_file():
        return [f"evidence manifest not found: {evidence}"]
    manifest = load_json(evidence, "evidence manifest")
    problems = [f"{evidence.name}: {error}" for error in manifest_errors(manifest)]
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
    evidence_file = Path(evidence) if evidence else evidence_path_for(sdrf)
    if evidence or (require_review and evidence_file.exists()):
        report.problems.extend(_evidence_problems(evidence_file, {report.digest} | stamp_tail_digests(record),
                                                  sdrf, report.digest))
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


def _diff(before: str | Path, after: str | Path) -> tuple[dict[str, Any], dict[str, tuple[list[int], list[str]]]]:
    """`diff_tables`, plus per changed column (by header): the data rows (1-based, in `after`) of
    its changed cells and their distinct new values."""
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
    position = {key: r for r, key in enumerate(new_rows, start=1)}
    cells_by_column: dict[tuple[str, int], tuple[list[int], list[str]]] = defaultdict(lambda: ([], []))
    data_file = DATA_FILE
    changed_columns: list[tuple[str, int]] = []
    runs: list[str] = []
    cells = 0
    for row_key in row_order:
        old_row, new_row = old_rows.get(row_key), new_rows.get(row_key)
        row_changed = False
        for key in order:
            if _cell(old_row, old_at.get(key)) == _cell(new_row, new_at.get(key)):
                continue
            row_changed = True
            cells += 1
            rows, values = cells_by_column[key]
            value = _cell(new_row, new_at.get(key))
            if row_key in position and value is not None:
                rows.append(position[row_key])
                if value not in values:
                    values.append(value)
            if key not in changed_columns:
                changed_columns.append(key)
        if row_changed:
            run = (_cell(new_row, new_at.get(data_file)) if new_row is not None
                   else _cell(old_row, old_at.get(data_file)))
            if run is not None and run not in runs:
                runs.append(run)
    # An added or removed column with no data rows, or a header spelled differently, still
    # changed the file.
    changed_columns += [key for key in order if key not in changed_columns
                        and (key not in old_at or key not in new_at or old_names[key] != names[key])]
    changes: dict[str, Any] = {
        "columns": list(dict.fromkeys(names[key] for key in order if key in changed_columns)),
        "cells_changed": cells,
    }
    if runs:
        changes["runs"] = runs
    detail: dict[str, tuple[list[int], list[str]]] = {}
    for key in order:
        if key in changed_columns:
            rows, values = detail.setdefault(names[key], ([], []))
            more_rows, more_values = cells_by_column.get(key, ([], []))
            rows.extend(r for r in more_rows if r not in rows)
            values.extend(v for v in more_values if v not in values)
    return changes, detail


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
    keep = {"id", "severity", "category", "location", "claim_ids", "resolution", "resolved_in"}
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
    entry (or the base) is refused."""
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
    else:
        record = {"schema_version": SCHEMA_VERSION, "dataset": dataset or dataset_for(sdrf),
                  "artifact": sdrf.name, "entries": []}
        before = sdrf_digest(start) if start else None
        described = {before} if before else set()
        last = f"the published SDRF {start}"
        created = True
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

    entry: dict[str, Any] = {
        "index": len(record["entries"]),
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
        entry["changes"] = changes
    addresses = list(addresses)
    if addresses:
        entry["addresses"] = addresses
    if cost:
        entry["cost"] = cost
    if note:
        entry["note"] = note

    record["entries"].append(entry)
    errors = record_errors(record)
    if errors:
        raise ProvenanceInputError("the entry would make the record invalid: " + "; ".join(errors))
    if new_manifest is not None:
        _write_atomic(evidence_file, new_manifest)
    _write_atomic(record_file, (json.dumps(record, indent=2, ensure_ascii=False) + "\n").encode("utf-8"))
    if messages is not None:
        messages.extend(notes)
    return record_file, entry


def _row_ranges(rows: list[int]) -> str:
    """[1, 2, 3, 5] -> '1-3, 5'."""
    spans: list[list[int]] = []
    for row in sorted(set(rows)):
        if spans and row == spans[-1][1] + 1:
            spans[-1][1] = row
        else:
            spans.append([row, row])
    return ", ".join(str(a) if a == b else f"{a}-{b}" for a, b in spans)


def minimal_manifest(published: str | Path, sdrf: str | Path, dataset: str, digest: str, note: str) -> dict[str, Any]:
    """The evidence manifest `append` writes for a person's first correction of a published SDRF
    that has none: one source (the pull request description) and one claim per column that differs
    from `published`, its value the new values and its evidence the person's note."""
    _, detail = _diff(published, sdrf)
    claims = []
    for column, (rows, values) in detail.items():
        span = _row_ranges(rows)
        location = f"{column} {'row' if span.isdigit() else 'rows'} {span}" if rows else column
        claims.append({"location": location, "value": "; ".join(values), "source_ids": ["pr"], "evidence": note})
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
    cells_changed: int

    @classmethod
    def of(cls, path: str, record: dict[str, Any]) -> RecordSummary:
        entries = record["entries"]
        models: dict[str, set[str]] = defaultdict(set)
        agents: dict[str, set[str]] = defaultdict(set)
        for entry in entries:
            actor = entry["actor"]
            agents[actor["role"]].add(_actor_label(actor))
            if "model" in actor:
                models[actor["role"]].add(actor["model"])
        findings: dict[str, Counter[str]] = defaultdict(Counter)
        resolutions = effective_resolutions(record)
        for (i, k), resolution in resolutions.items():
            category = entries[i]["review"]["findings"][k]["category"].strip().lower()
            findings[category][resolution] += 1
        reviews = [e for e in entries if e["step"] == "review"]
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
            cells_changed=sum(e.get("changes", {}).get("cells_changed", 0) for e in entries),
        )

    def to_dict(self) -> dict[str, Any]:
        return dict(self.__dict__)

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
        lines.append(f"  cells changed (as recorded): {self.cells_changed}")
        for category, counts in self.findings.items():
            lines.append(f"  findings {category}: " + ", ".join(f"{k} {v}" for k, v in counts.items()))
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
        rounds: Counter[int] = Counter()
        for summary in self.records:
            for model in summary.models.get("producer", []):
                producing[model].add(summary.dataset)
            for model in summary.models.get("reviewer", []):
                reviewing[model].add(summary.dataset)
            rounds[summary.rounds] += 1
            for category, counts in summary.findings.items():
                findings[category].update(counts)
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
            "findings_by_category": {c: dict(sorted(r.items())) for c, r in sorted(findings.items())},
            "findings_fixed_by_category": {c: r["fixed"] for c, r in sorted(findings.items()) if r.get("fixed")},
            "cells_changed": sum(s.cells_changed for s in self.records),
        }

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
                               ("findings_fixed_by_category", "findings fixed per category")):
                if t[key]:
                    lines.append(f"  {title}: " + ", ".join(f"{k} {v}" for k, v in t[key].items()))
            lines.append(f"  cells changed: {t['cells_changed']}")
            blocks.append("\n".join(lines))
        for path, errors in self.invalid.items():
            blocks.append(f"{path}: not summarised, {len(errors)} problem(s):\n"
                          + "\n".join(f"  - {e}" for e in errors))
        blocks += [f"no *{RECORD_SUFFIX} found under {path}" for path in self.empty]
        return "\n\n".join(blocks)


def _count_sets(groups: dict[str, set[str]]) -> dict[str, int]:
    return dict(sorted(((k, len(v)) for k, v in groups.items()), key=lambda item: (-item[1], item[0])))


def summarise(paths: Iterable[str | Path]) -> CorpusSummary:
    """Summarise records, given as files or as directories searched recursively for *.provenance.json.
    Facts and counts only: no score."""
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
            corpus.records.append(RecordSummary.of(str(file), record))
    return corpus
