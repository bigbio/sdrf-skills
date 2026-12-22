"""Tests for the provenance record (tools/provenance.py, `sdrf-tools provenance`)."""

from __future__ import annotations

import ast
import copy
import json
import subprocess
import sys
from pathlib import Path

import pytest

from tools import provenance
from tools.json_schema import load_schema, schema_errors
from tools.provenance import (
    ProvenanceInputError,
    append,
    check,
    diff_tables,
    effective_resolutions,
    parse_address,
    record_errors,
    reviewed_final,
    summarise,
)
from tools.review_gate import artifact_digest

REPO = Path(__file__).resolve().parent.parent
A, B, C = "a" * 64, "b" * 64, "c" * 64
HEADER = ["source name", "characteristics[organism]", "assay name", "comment[data file]"]
ROWS = [["S1", "Homo sapiens", "run 1", "r1.raw"], ["S2", "Homo sapiens", "run 2", "r2.raw"]]
AGENT = {"kind": "agent", "name": "sdrf-annotate", "model": "claude-opus-5-5", "role": "producer"}
REVIEWER = {"kind": "agent", "name": "sdrf-adversarial-review", "model": "unknown", "role": "reviewer"}
STAMPER = {"kind": "pipeline", "name": "sdrf-agentic-annotator", "version": "1.0", "role": "producer"}


def entry(index, step, before, after, actor=None, **extra) -> dict:
    result = {
        "index": index, "step": step, "recorded_at": f"2026-12-21T10:00:{index:02d}Z",
        "actor": copy.deepcopy(actor or (REVIEWER if step == "review" else AGENT)),
        "sha256_before": before, "sha256_after": after,
    }
    if step == "review":
        result["review"] = {"verdict": "PASS", "independent": True, "findings": []}
    if step in provenance.CHANGING_STEPS:
        result["changes"] = {"columns": ["source name"], "cells_changed": 1}
    result.update(extra)
    return result


def failing_review(index, digest) -> dict:
    return entry(index, "review", digest, digest, review={
        "verdict": "FAIL", "independent": True,
        "findings": [{"id": "F1", "severity": "blocker", "category": "sample_assignment",
                      "location": "source name rows 1-2", "claim_ids": ["samples"], "resolution": "open"},
                     {"severity": "minor", "category": "provenance", "location": "file", "resolution": "deferred"}],
    })


def record(*entries) -> dict:
    return {"schema_version": 1, "dataset": "PXD000001", "artifact": "PXD000001.sdrf.tsv", "entries": list(entries)}


def full_record() -> dict:
    """annotate -> review FAIL -> revise addressing F1 -> review PASS -> stamp."""
    return record(
        entry(0, "annotate", None, A),
        failing_review(1, A),
        entry(2, "revise", A, B, addresses=[{"entry": 1, "finding": "F1", "resolution": "fixed"}]),
        entry(3, "review", B, B),
        entry(4, "stamp", B, C, actor=STAMPER,
              changes={"columns": ["source name", "comment[sdrf annotation tool]"], "cells_changed": 4}),
    )


def write_sdrf(path: Path, rows=ROWS, header=HEADER, newline="\n") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = ["\t".join(header)] + ["\t".join(row) for row in rows]
    path.write_bytes((newline.join(lines) + newline).encode())
    return path


# --- schema and rules ------------------------------------------------------------------------------

def test_schema_is_valid_draft_2020_12():
    jsonschema = pytest.importorskip("jsonschema")
    jsonschema.Draft202012Validator.check_schema(load_schema("provenance-record"))


def test_full_record_is_valid():
    assert record_errors(full_record()) == []


def _mutate(path, value):
    def build():
        doc = full_record()
        target = doc
        for key in path[:-1]:
            target = target[key]
        if value is _DELETE:
            del target[path[-1]]
        else:
            target[path[-1]] = value
        return doc
    return build


_DELETE = object()

SCHEMA_CASES = {
    "no entries": _mutate(("entries",), []),
    "unknown step": _mutate(("entries", 0, "step"), "polish"),
    "local time": _mutate(("entries", 0, "recorded_at"), "2026-12-21T10:00:00+01:00"),
    "agent without model": _mutate(("entries", 0, "actor", "model"), _DELETE),
    "unknown role": _mutate(("entries", 0, "actor", "role"), "author"),
    "uppercase digest": _mutate(("entries", 0, "sha256_after"), "A" * 64),
    "null after": _mutate(("entries", 0, "sha256_after"), None),
    "review without review": _mutate(("entries", 3, "review"), _DELETE),
    "review block on annotate": _mutate(("entries", 0, "review"), {"verdict": "PASS", "independent": True, "findings": []}),
    "revise without changes": _mutate(("entries", 2, "changes"), _DELETE),
    "stamp without changes": _mutate(("entries", 4, "changes"), _DELETE),
    "unknown resolution": _mutate(("entries", 1, "review", "findings", 0, "resolution"), "ignored"),
    "finding without category": _mutate(("entries", 1, "review", "findings", 0, "category"), _DELETE),
    "independent not boolean": _mutate(("entries", 3, "review", "independent"), "yes"),
    "negative cells": _mutate(("entries", 2, "changes", "cells_changed"), -1),
    "unknown key": _mutate(("entries", 0, "comment"), "x"),
    "address resolution open": _mutate(("entries", 2, "addresses", 0, "resolution"), "open"),
    "negative usd": _mutate(("entries", 0, "cost"), {"usd": -1}),
}

RULE_CASES = {
    "index out of order": (_mutate(("entries", 2, "index"), 5), "must be numbered"),
    "time goes back": (_mutate(("entries", 2, "recorded_at"), "2026-12-21T09:00:00Z"), "earlier than"),
    "invalid date": (_mutate(("entries", 0, "recorded_at"), "2026-02-30T10:00:00Z"), "not a valid date"),
    "broken chain": (_mutate(("entries", 2, "sha256_before"), C), "changed between the two entries"),
    "null before later": (_mutate(("entries", 2, "sha256_before"), None), "only the first entry"),
    "review changes the file": (_mutate(("entries", 3, "sha256_after"), C), "a review does not change"),
    "import not first": (_mutate(("entries", 2, "step"), "import"), "only the first entry may be one"),
    "resolved_in earlier": (_mutate(("entries", 1, "review", "findings", 0, "resolved_in"), 0), "later entry"),
    "resolved_in past the end": (_mutate(("entries", 1, "review", "findings", 0, "resolved_in"), 9), "later entry"),
    "address to a later entry": (_mutate(("entries", 2, "addresses", 0, "entry"), 3), "earlier entry"),
    "address to a non-review": (_mutate(("entries", 2, "addresses", 0, "entry"), 0), "not a review"),
    "address to an unknown id": (_mutate(("entries", 2, "addresses", 0, "finding"), "F9"), "is not a finding"),
    "address to an unknown position": (_mutate(("entries", 2, "addresses", 0, "finding"), 2), "is not a finding"),
    "duplicate finding id": (_mutate(("entries", 1, "review", "findings", 1, "id"), "F1"), "not unique"),
    "stamp changes another column": (_mutate(("entries", 4, "changes", "columns"), ["Source Name", "assay name"]),
                                     "changes columns other than"),
}


@pytest.mark.parametrize("case", sorted(SCHEMA_CASES))
def test_schema_rejects(case):
    assert schema_errors(load_schema("provenance-record"), SCHEMA_CASES[case]())


@pytest.mark.parametrize("case", sorted(RULE_CASES))
def test_rules_reject(case):
    build, message = RULE_CASES[case]
    doc = build()
    assert schema_errors(load_schema("provenance-record"), doc) == []
    errors = record_errors(doc)
    assert any(message in e for e in errors), errors


@pytest.mark.parametrize(
    "factory", [full_record, *SCHEMA_CASES.values(), *(b for b, _ in RULE_CASES.values())]
)
def test_validator_agrees_with_reference_implementation(factory):
    jsonschema = pytest.importorskip("jsonschema")
    document = factory()
    schema = load_schema("provenance-record")
    assert (schema_errors(schema, document) == []) == jsonschema.Draft202012Validator(schema).is_valid(document)


def test_positive_rule_variants():
    doc = full_record()
    doc["entries"][0]["recorded_at"] = "2026-12-21T10:00:00.5Z"
    doc["entries"][1]["recorded_at"] = "2026-12-21T10:00:00.75Z"  # later, though shorter as a string
    doc["entries"][1]["review"]["findings"][0]["resolved_in"] = 2
    doc["entries"][2]["addresses"] = [{"entry": 1, "finding": 0}]
    doc["entries"].insert(0, entry(0, "import", None, "d" * 64, actor={"kind": "human", "name": "curator",
                                                                    "role": "maintainer"}))
    doc["entries"][1]["step"] = "manual-edit"
    doc["entries"][1]["sha256_before"] = "d" * 64
    doc["entries"][1]["changes"] = {"columns": ["characteristics[organism]"], "cells_changed": 2, "runs": ["r1.raw"]}
    for index, item in enumerate(doc["entries"]):
        item["index"] = index
        for address in item.get("addresses", []):
            address["entry"] += 1
        for finding in item.get("review", {}).get("findings", []):
            if "resolved_in" in finding:
                finding["resolved_in"] += 1
    assert record_errors(doc) == []


def test_effective_resolution_follows_addresses():
    doc = full_record()
    assert effective_resolutions(doc) == {(1, 0): "fixed", (1, 1): "deferred"}
    del doc["entries"][2]["addresses"][0]["resolution"]
    assert effective_resolutions(doc)[(1, 0)] == "addressed"
    summary = summarise_one(doc)
    assert summary.findings["sample_assignment"] == {"addressed": 1}


def test_reviewed_final_allows_only_stamps_after_the_review():
    doc = full_record()
    assert reviewed_final(doc) == 3
    doc["entries"][4]["step"] = "manual-edit"
    assert reviewed_final(doc) is None
    doc = full_record()
    doc["entries"][3]["actor"]["role"] = "producer"
    assert reviewed_final(doc) is None
    doc = full_record()
    doc["entries"][3]["review"]["independent"] = False
    assert reviewed_final(doc) is None


def test_a_later_fail_of_the_same_content_withdraws_the_pass(tmp_path):
    later_fail = entry(2, "review", A, A, actor={**REVIEWER, "name": "second-reviewer"},
                       review={"verdict": "FAIL", "independent": True, "findings": []})
    doc = record(entry(0, "annotate", None, A), entry(1, "review", A, A), later_fail)
    assert reviewed_final(doc) is None
    summary = summarise_one(doc)
    assert summary.final_verdict == "FAIL" and summary.final_reviewed is False
    # A FAIL on earlier content, followed by a revise and a PASS, does not.
    assert reviewed_final(full_record()) == 3
    # Nor does a later non-independent PASS.
    self_check = entry(2, "review", A, A, actor=AGENT, review={"verdict": "PASS", "independent": False, "findings": []})
    doc = record(entry(0, "annotate", None, A), entry(1, "review", A, A), self_check)
    assert record_errors(doc) == [] and reviewed_final(doc) == 1


def summarise_one(doc):
    from tools.provenance import RecordSummary
    return RecordSummary.of("x", doc)


# --- check ----------------------------------------------------------------------------------------

def _publish(tmp_path, doc, final_rows=ROWS) -> Path:
    """Write an SDRF and a record whose digests are rewritten to match real files."""
    sdrf = write_sdrf(tmp_path / "PXD000001" / "PXD000001.sdrf.tsv", final_rows)
    digest = artifact_digest(sdrf)
    for item in doc["entries"]:
        for key in ("sha256_before", "sha256_after"):
            if item[key] == C:
                item[key] = digest
    (sdrf.parent / "PXD000001.provenance.json").write_text(json.dumps(doc), encoding="utf-8")
    return sdrf


def test_check_new_file_ok(tmp_path):
    sdrf = _publish(tmp_path, full_record())
    report = check(sdrf, require_review=True)
    assert report.problems == [] and report.exit_code == 0
    assert report.reviewed_entry == 3


def test_check_missing_record(tmp_path):
    sdrf = write_sdrf(tmp_path / "PXD000001.sdrf.tsv")
    report = check(sdrf)
    assert "does not exist" in report.problems[0]
    assert "0 entries" not in report.render()


def test_check_stale_digest(tmp_path):
    sdrf = _publish(tmp_path, full_record())
    write_sdrf(sdrf, [["S9", "Homo sapiens", "run 1", "r1.raw"]])
    assert any("not the SDRF's current digest" in p for p in check(sdrf).problems)


def test_check_new_file_must_start_from_null(tmp_path):
    doc = full_record()
    doc["entries"][0]["sha256_before"] = B
    assert any("there is no base SDRF" in p for p in check(_publish(tmp_path, doc)).problems)


def test_check_require_review_variants(tmp_path):
    doc = full_record()
    doc["entries"][4]["step"] = "manual-edit"
    doc["entries"][4]["actor"] = copy.deepcopy(AGENT)
    sdrf = _publish(tmp_path / "manual", doc)
    assert check(sdrf).problems == []
    problems = check(sdrf, require_review=True).problems
    assert any("no independent PASS review" in p for p in problems)

    doc = full_record()
    del doc["entries"][2]["addresses"]
    problems = check(_publish(tmp_path / "open", doc), require_review=True).problems
    assert problems == ["entries[1] finding F1 (blocker, sample_assignment, source name rows 1-2) is still open"]

    doc = full_record()
    doc["entries"][1]["review"]["findings"][0]["severity"] = "Major"
    doc["entries"][2]["addresses"][0]["resolution"] = "rejected"
    assert check(_publish(tmp_path / "rejected", doc), require_review=True).problems == []


def test_check_update_from_base_sdrf(tmp_path):
    base = write_sdrf(tmp_path / "base" / "PXD000001.sdrf.tsv", [["X", "Mus musculus", "run 1", "r1.raw"]])
    base_digest = artifact_digest(base)
    doc = full_record()
    doc["entries"][0]["sha256_before"] = base_digest
    sdrf = _publish(tmp_path / "new", doc)
    assert check(sdrf, base_sdrf=base).problems == []
    assert any("no base SDRF" in p for p in check(sdrf).problems)

    doc = full_record()  # import of the published file, then the skills' work
    doc["entries"][0]["step"] = "import"
    doc["entries"][0]["sha256_after"] = base_digest
    for item in doc["entries"][1:]:
        item["sha256_before"] = base_digest if item["sha256_before"] == A else item["sha256_before"]
        item["sha256_after"] = base_digest if item["sha256_after"] == A else item["sha256_after"]
    assert check(_publish(tmp_path / "import", doc), base_sdrf=base).problems == []

    doc = full_record()
    doc["entries"][0]["sha256_before"] = B
    problems = check(_publish(tmp_path / "wrong", doc), base_sdrf=base).problems
    assert any("does not start from the base SDRF" in p for p in problems)


def test_check_base_record_must_be_a_prefix(tmp_path):
    base_doc = record(*full_record()["entries"][:2])
    base_path = tmp_path / "base.provenance.json"
    base_path.write_text(json.dumps(base_doc), encoding="utf-8")
    sdrf = _publish(tmp_path / "ok", full_record())
    with pytest.raises(ProvenanceInputError, match="needs --base-sdrf"):
        check(sdrf, base_record=base_path)
    published = write_sdrf(tmp_path / "published.sdrf.tsv")
    doc = full_record()
    base_doc = record(*copy.deepcopy(doc["entries"][:2]))
    for item in base_doc["entries"] + doc["entries"]:
        for key in ("sha256_before", "sha256_after"):
            if item[key] == A:
                item[key] = artifact_digest(published)
    base_path.write_text(json.dumps(base_doc), encoding="utf-8")
    assert check(_publish(tmp_path / "ok2", doc), base_record=base_path, base_sdrf=published).problems == []

    doc = full_record()
    doc["entries"][1]["review"]["findings"][0]["resolution"] = "fixed"  # history rewritten
    for item in doc["entries"]:
        for key in ("sha256_before", "sha256_after"):
            if item[key] == A:
                item[key] = artifact_digest(published)
    problems = check(_publish(tmp_path / "rewritten", doc), base_record=base_path, base_sdrf=published).problems
    assert any("first difference at entries[1]" in p for p in problems)

    base_sdrf = write_sdrf(tmp_path / "base.sdrf.tsv", [["X", "Mus musculus", "run 1", "r1.raw"]])
    problems = check(sdrf, base_record=base_path, base_sdrf=base_sdrf).problems
    assert any("does not match the base SDRF" in p for p in problems)


def test_check_evidence(tmp_path):
    sdrf = _publish(tmp_path, full_record())
    evidence = sdrf.with_name("PXD000001.evidence.json")
    assert any("evidence manifest not found" in p for p in check(sdrf, evidence=evidence).problems)
    manifest = {"schema_version": 1, "artifact": sdrf.name, "dataset": "PXD000001",
                "sources": [{"id": "pride", "kind": "repository", "location": "https://example.org"}],
                "claims": [{"location": "characteristics[organism]", "value": "Homo sapiens",
                            "source_ids": ["pride"], "evidence": "record"}],
                "artifact_sha256": artifact_digest(sdrf)}
    evidence.write_text(json.dumps(manifest), encoding="utf-8")
    assert check(sdrf, require_review=True).problems == []
    manifest["artifact_sha256"] = A
    manifest["claims"][0]["source_ids"] = ["paper"]
    evidence.write_text(json.dumps(manifest), encoding="utf-8")
    problems = check(sdrf, require_review=True).problems
    assert any("cites 'paper'" in p for p in problems)
    assert any("artifact_sha256 is not the SDRF's current digest" in p for p in problems)


def test_check_accepts_an_evidence_manifest_bound_to_the_content_before_the_stamp(tmp_path):
    """The stamp renames samples after the review; the manifest stays bound to the reviewed digest."""
    reviewed = write_sdrf(tmp_path / "reviewed.sdrf.tsv")
    doc = full_record()
    for item in doc["entries"]:
        for key in ("sha256_before", "sha256_after"):
            if item[key] == B:
                item[key] = artifact_digest(reviewed)
    sdrf = _publish(tmp_path / "pub", doc, final_rows=[["PXD000001-" + r[0], *r[1:]] for r in ROWS])
    manifest = {"schema_version": 1, "artifact": sdrf.name, "dataset": "PXD000001",
                "sources": [{"id": "pride", "kind": "repository", "location": "https://example.org"}],
                "claims": [{"location": "characteristics[organism]", "value": "Homo sapiens",
                            "source_ids": ["pride"], "evidence": "record"}],
                "artifact_sha256": artifact_digest(reviewed)}
    evidence = sdrf.with_name("PXD000001.evidence.json")
    evidence.write_text(json.dumps(manifest), encoding="utf-8")
    report = check(sdrf, require_review=True)
    assert report.problems == [] and report.reviewed_entry == 3
    # Bound to an older digest (before the revise), it is still stale.
    manifest["artifact_sha256"] = A
    evidence.write_text(json.dumps(manifest), encoding="utf-8")
    assert any("artifact_sha256" in p for p in check(sdrf, require_review=True).problems)
    # Without a trailing stamp only the final digest is accepted.
    doc["entries"][4]["step"] = "manual-edit"
    manifest["artifact_sha256"] = artifact_digest(reviewed)
    evidence.write_text(json.dumps(manifest), encoding="utf-8")
    _publish(tmp_path / "pub", doc, final_rows=[["PXD000001-" + r[0], *r[1:]] for r in ROWS])
    assert any("artifact_sha256" in p for p in check(sdrf, evidence=evidence).problems)


def test_unreadable_sdrf_is_an_input_error(tmp_path):
    folder = tmp_path / "x.sdrf.tsv"
    folder.mkdir()
    with pytest.raises(ProvenanceInputError):
        check(folder)
    with pytest.raises(ProvenanceInputError):
        append(folder, step="annotate", actor=AGENT)
    latin = tmp_path / "latin.sdrf.tsv"
    latin.write_bytes("source name\tcomment[data file]\nS\xe9\tr1.raw\n".encode("latin-1"))
    with pytest.raises(ProvenanceInputError):
        diff_tables(latin, write_sdrf(tmp_path / "ok.sdrf.tsv"))


def test_check_unreadable_record(tmp_path):
    sdrf = write_sdrf(tmp_path / "PXD000001.sdrf.tsv")
    sdrf.with_name("PXD000001.provenance.json").write_text("{", encoding="utf-8")
    with pytest.raises(ProvenanceInputError):
        check(sdrf)


def test_crlf_copy_has_the_same_digest(tmp_path):
    sdrf = _publish(tmp_path, full_record())
    write_sdrf(sdrf, newline="\r\n")
    assert check(sdrf).problems == []


# --- append ---------------------------------------------------------------------------------------

def _review_report(sdrf: Path, verdict="FAIL") -> dict:
    status = "pass" if verdict == "PASS" else "fail"
    checks = {name: {"status": "pass", "evidence": "e"} for name in (
        "spec_compliance", "ontology_integrity", "source_evidence", "file_mapping",
        "design_consistency", "omission_safety", "deterministic_validation")}
    checks["design_consistency"]["status"] = status
    findings = [] if verdict == "PASS" else [
        {"severity": "Blocker", "category": "sample_assignment", "location": "source name rows 1-2",
         "message": "S1 and S2 are swapped", "evidence": "Table 1"}]
    return {"schema_version": 1, "artifact": sdrf.name, "artifact_sha256": artifact_digest(sdrf),
            "verdict": verdict, "summary": "s", "reviewer_context": {"independent": True, "context": "fresh"},
            "checks": checks, "findings": findings}


def _times(monkeypatch):
    ticks = iter(f"2026-12-21T10:00:{s:02d}Z" for s in range(60))
    monkeypatch.setattr(provenance, "now_utc", lambda: next(ticks))


def test_append_round_trip(tmp_path, monkeypatch):
    _times(monkeypatch)
    sdrf = write_sdrf(tmp_path / "PXD000001" / "PXD000001-tmt.sdrf.tsv")
    path, first = append(sdrf, step="annotate", actor=AGENT)
    assert path.name == "PXD000001-tmt.provenance.json"
    assert first["sha256_before"] is None and first["sha256_after"] == artifact_digest(sdrf)

    report = tmp_path / "report.json"
    report.write_text(json.dumps(_review_report(sdrf)), encoding="utf-8")
    _, review = append(sdrf, step="review", actor=REVIEWER, review_report=report)
    assert review["review"]["verdict"] == "FAIL" and review["review"]["independent"] is True
    assert review["review"]["findings"] == [{"severity": "blocker", "category": "sample_assignment",
                                            "location": "source name rows 1-2", "resolution": "open"}]
    assert review["review"]["report_sha256"] == artifact_digest(report)

    before = tmp_path / "before.sdrf.tsv"
    before.write_bytes(sdrf.read_bytes())
    write_sdrf(sdrf, [["S2", "Homo sapiens", "run 1", "r1.raw"], ["S1", "Homo sapiens", "run 2", "r2.raw"]])
    _, revise = append(sdrf, step="revise", actor=AGENT, diff_from=before,
                       addresses=[parse_address("1:0=fixed")])
    assert revise["changes"] == {"columns": ["source name"], "cells_changed": 2, "runs": ["r1.raw", "r2.raw"]}

    report.write_text(json.dumps(_review_report(sdrf, "PASS")), encoding="utf-8")
    append(sdrf, step="review", actor=REVIEWER, review_report=report)

    before.write_bytes(sdrf.read_bytes())
    write_sdrf(sdrf, [["PXD000001-S2", "Homo sapiens", "run 1", "r1.raw"],
                      ["PXD000001-S1", "Homo sapiens", "run 2", "r2.raw"]])
    append(sdrf, step="stamp", actor=STAMPER, diff_from=before)

    doc = json.loads(path.read_text(encoding="utf-8"))
    assert doc["dataset"] == "PXD000001" and doc["artifact"] == "PXD000001-tmt.sdrf.tsv"
    assert [e["step"] for e in doc["entries"]] == ["annotate", "review", "revise", "review", "stamp"]
    assert record_errors(doc) == []
    result = check(sdrf, require_review=True)
    assert result.problems == [] and result.reviewed_entry == 3


def test_append_refuses_invalid_entries(tmp_path, monkeypatch):
    _times(monkeypatch)
    sdrf = write_sdrf(tmp_path / "PXD000001.sdrf.tsv")
    with pytest.raises(ProvenanceInputError, match="model is required"):
        append(sdrf, step="annotate", actor={k: v for k, v in AGENT.items() if k != "model"})
    assert not sdrf.with_name("PXD000001.provenance.json").exists()
    path, _ = append(sdrf, step="annotate", actor=AGENT)
    report = _review_report(sdrf)
    write_sdrf(sdrf, [["S9", "Homo sapiens", "run 1", "r1.raw"]])
    stored = path.read_text(encoding="utf-8")
    with pytest.raises(ProvenanceInputError, match="a review does not change"):
        append(sdrf, step="review", actor=REVIEWER, verdict="PASS", independent=True)
    report_file = tmp_path / "r.json"
    report_file.write_text(json.dumps(report), encoding="utf-8")
    with pytest.raises(ProvenanceInputError, match="reviewed another version"):
        append(sdrf, step="review", actor=REVIEWER, review_report=report_file)
    with pytest.raises(ProvenanceInputError, match="pass --diff-from <SDRF before your edit>"):
        append(sdrf, step="revise", actor=AGENT)
    with pytest.raises(ProvenanceInputError, match="only the first entry may be one"):
        append(sdrf, step="import", actor=AGENT)
    with pytest.raises(ProvenanceInputError, match="is the edited SDRF itself"):
        append(sdrf, step="revise", actor=AGENT, diff_from=sdrf)
    assert path.read_text(encoding="utf-8") == stored


def test_append_starts_from_a_base_sdrf(tmp_path, monkeypatch):
    _times(monkeypatch)
    base = write_sdrf(tmp_path / "base.sdrf.tsv", [["X", "Mus musculus", "run 1", "r1.raw"]])
    sdrf = write_sdrf(tmp_path / "PXD000001" / "PXD000001.sdrf.tsv")
    _, first = append(sdrf, step="annotate", actor=AGENT, base_sdrf=base)
    assert first["sha256_before"] == artifact_digest(base)
    assert check(sdrf, base_sdrf=base).problems == []
    with pytest.raises(ProvenanceInputError, match="only when the record is created"):
        append(sdrf, step="annotate", actor=AGENT, base_sdrf=base)


def test_append_records_the_evidence_digest(tmp_path, monkeypatch):
    _times(monkeypatch)
    sdrf = write_sdrf(tmp_path / "PXD000001.sdrf.tsv")
    evidence = sdrf.with_name("PXD000001.evidence.json")
    evidence.write_text("{}\r\n", encoding="utf-8")
    _, first = append(sdrf, step="annotate", actor=AGENT)
    assert first["evidence_sha256"] == artifact_digest(evidence)


def test_diff_tables_counts_added_rows_and_columns(tmp_path):
    old = write_sdrf(tmp_path / "old.tsv")
    new = write_sdrf(tmp_path / "new.tsv", ROWS + [["S3", "Homo sapiens", "run 3", "r3.raw"]])
    assert diff_tables(old, new) == {"columns": HEADER, "cells_changed": 4, "runs": ["r3.raw"]}
    assert diff_tables(old, old) == {"columns": [], "cells_changed": 0}


def test_diff_tables_matches_columns_by_name(tmp_path):
    old = write_sdrf(tmp_path / "old.tsv")
    order = [3, 0, 2, 1]
    moved = write_sdrf(tmp_path / "moved.tsv", [[row[i] for i in order] for row in ROWS], [HEADER[i] for i in order])
    assert diff_tables(old, moved) == {"columns": [], "cells_changed": 0}
    swapped = write_sdrf(tmp_path / "swapped.tsv", ROWS[::-1])
    assert diff_tables(old, swapped) == {"columns": [], "cells_changed": 0}
    no_files = [h for h in HEADER if h != "comment[data file]"]
    by_position = write_sdrf(tmp_path / "p1.tsv", [r[:3] for r in ROWS], no_files)
    assert diff_tables(by_position, write_sdrf(tmp_path / "p2.tsv", [r[:3] for r in ROWS[::-1]], no_files)) == {
        "columns": ["source name", "assay name"], "cells_changed": 4}
    header = HEADER + ["comment[modification parameters]", "comment[modification parameters]"]
    rows = [row + ["NT=Oxidation", "NT=Phospho"] for row in ROWS]
    two = write_sdrf(tmp_path / "two.tsv", rows, header)
    rows[1][5] = "NT=Acetyl"
    changed = write_sdrf(tmp_path / "changed.tsv", rows, header)
    assert diff_tables(two, changed) == {"columns": ["comment[modification parameters]"], "cells_changed": 1,
                                         "runs": ["r2.raw"]}
    assert diff_tables(old, two)["columns"] == ["comment[modification parameters]"]
    assert diff_tables(old, two)["cells_changed"] == 4


def test_diff_tables_label_column_added_or_renamed(tmp_path):
    header = ["source name", "characteristics[organism]", "comment[data file]"]
    rows = [["S1", "Homo sapiens", "r1.raw"], ["S2", "Homo sapiens", "r2.raw"]]
    old = write_sdrf(tmp_path / "old.tsv", rows, header)
    labelled = write_sdrf(tmp_path / "labelled.tsv", [r + ["label free sample"] for r in rows],
                          header + ["comment[label]"])
    assert diff_tables(old, labelled) == {"columns": ["comment[label]"], "cells_changed": 2,
                                          "runs": ["r1.raw", "r2.raw"]}
    tmt = ["source name", "characteristics[organism]", "comment[data file]", "comment[label]"]
    t_rows = [["S1", "Homo sapiens", "f1.raw", "TMT126"], ["S2", "Homo sapiens", "f1.raw", "TMT127"],
              ["S3", "Homo sapiens", "f2.raw", "TMT126"], ["S4", "Homo sapiens", "f2.raw", "TMT127"]]
    t1 = write_sdrf(tmp_path / "t1.tsv", t_rows, tmt)
    renamed = copy.deepcopy(t_rows)
    renamed[0][3] = "TMT126C"
    assert diff_tables(t1, write_sdrf(tmp_path / "t2.tsv", renamed, tmt)) == {
        "columns": ["comment[label]"], "cells_changed": 1, "runs": ["f1.raw"]}
    # Same labels per file: rows still match by label, whatever their order.
    assert diff_tables(t1, write_sdrf(tmp_path / "t3.tsv", t_rows[::-1], tmt)) == {"columns": [], "cells_changed": 0}


def test_diff_tables_and_stamp_ignore_header_case(tmp_path, monkeypatch):
    header = ["Source Name", "comment[data file]"]
    old = write_sdrf(tmp_path / "c1.tsv", [["S1", "r1.raw"]], header)
    lower = write_sdrf(tmp_path / "c2.tsv", [["S1", "r1.raw"]], ["source name", "comment[data file]"])
    assert diff_tables(old, lower) == {"columns": ["source name"], "cells_changed": 0}
    _times(monkeypatch)
    sdrf = write_sdrf(tmp_path / "PXD3" / "PXD3.sdrf.tsv", [["S1", "r1.raw"]], header)
    before = tmp_path / "before.tsv"
    before.write_bytes(sdrf.read_bytes())
    append(sdrf, step="annotate", actor=AGENT)
    write_sdrf(sdrf, [["PXD3-S1", "r1.raw"]], header)
    _, stamp = append(sdrf, step="stamp", actor=STAMPER, diff_from=before)
    assert stamp["changes"]["columns"] == ["Source Name"]


def test_parse_address():
    assert parse_address("1:F1") == {"entry": 1, "finding": "F1"}
    assert parse_address("1:id:1=fixed") == {"entry": 1, "finding": "1", "resolution": "fixed"}
    assert parse_address("1:1") == {"entry": 1, "finding": 1}
    assert parse_address("1:0=set-not-available") == {"entry": 1, "finding": 0, "resolution": "set-not-available"}
    with pytest.raises(ProvenanceInputError):
        parse_address("F1")


def test_dataset_from_stem_or_folder(tmp_path):
    assert provenance.dataset_for(tmp_path / "PXD038505-phospho.sdrf.tsv") == "PXD038505"
    assert provenance.dataset_for(tmp_path / "MSV000081234" / "study.sdrf.tsv") == "MSV000081234"
    assert provenance.stem("x/PXD1-tmt.sdrf.tsv") == "PXD1-tmt"


# --- corrections by a person ----------------------------------------------------------------------

HUMAN = {"kind": "human", "name": "curator", "role": "maintainer"}


def human_edit(index, before, after, actor=HUMAN) -> dict:
    return entry(index, "manual-edit", before, after, actor=actor,
                 changes={"columns": ["characteristics[organism]"], "cells_changed": 1})


def reviewed_then(*later) -> dict:
    """annotate -> independent PASS review of A -> the given entries (indices 2, 3, ...)."""
    return record(entry(0, "annotate", None, A), entry(1, "review", A, A), *later)


@pytest.mark.parametrize("name,later,edits", [
    ("human edit", [human_edit(2, A, C)], [2]),
    ("human edit then stamp", [human_edit(2, A, B), entry(3, "stamp", B, C, actor=STAMPER)], [2]),
    ("two human edits", [human_edit(2, A, B), human_edit(3, B, C, actor={**HUMAN, "role": "producer"})], [2, 3]),
])
def test_check_accepts_a_persons_correction_after_the_review(tmp_path, name, later, edits):
    report = check(_publish(tmp_path, reviewed_then(*later)), require_review=True)
    assert report.problems == []
    assert report.reviewed_entry is None and report.accepted_review == 1
    assert report.human_edits_after_review == edits
    assert report.to_dict()["human_edits_after_review"] == edits
    assert "changed by a person after the last review" in report.render()


@pytest.mark.parametrize("name,later", [
    ("agent manual-edit", [human_edit(2, A, C, actor=AGENT)]),
    ("pipeline manual-edit", [human_edit(2, A, C, actor=STAMPER)]),
    ("revise", [entry(2, "revise", A, C)]),
    ("bulk-update", [entry(2, "bulk-update", A, C, actor=STAMPER)]),
    ("human edit then agent revise", [human_edit(2, A, B), entry(3, "revise", B, C)]),
    ("PASS, FAIL, human edit", [failing_review(2, A), human_edit(3, A, C)]),
    ("PASS, human edit, FAIL", [human_edit(2, A, C), failing_review(3, C)]),
])
def test_check_still_requires_a_review_of_agent_changes(tmp_path, name, later):
    doc = reviewed_then(*later)
    for item in doc["entries"]:
        for finding in item.get("review", {}).get("findings", []):
            finding["resolution"] = "deferred"  # only the review rule is under test
    report = check(_publish(tmp_path, doc), require_review=True)
    assert any("no independent PASS review" in p for p in report.problems), report.problems
    assert report.accepted_review is None


def test_open_blocking_findings_still_fail_after_a_persons_correction(tmp_path):
    doc = record(entry(0, "annotate", None, A), failing_review(1, A), entry(2, "revise", A, B),
                 entry(3, "review", B, B), human_edit(4, B, C))
    problems = check(_publish(tmp_path, doc), require_review=True).problems
    assert problems == ["entries[1] finding F1 (blocker, sample_assignment, source name rows 1-2) is still open"]


def _published(tmp_path, base_entries):
    """A published SDRF (digest P) and, if entries are given, its record; P replaces A."""
    base = write_sdrf(tmp_path / "base" / "PXD000001.sdrf.tsv", [["S1", "Mus musculus", "run 1", "r1.raw"], ROWS[1]])
    digest = artifact_digest(base)
    base_record = None
    if base_entries:
        doc = record(*copy.deepcopy(base_entries))
        for item in doc["entries"]:
            for key in ("sha256_before", "sha256_after"):
                if item[key] == A:
                    item[key] = digest
        base_record = tmp_path / "base" / "PXD000001.provenance.json"
        base_record.write_text(json.dumps(doc), encoding="utf-8")
    return base, digest, base_record


def _update(tmp_path, digest, *entries_) -> Path:
    doc = record(*copy.deepcopy(entries_))
    for item in doc["entries"]:
        for key in ("sha256_before", "sha256_after"):
            if item[key] == A:
                item[key] = digest
    return _publish(tmp_path / "pr", doc)


def test_correction_of_a_published_record_without_a_review(tmp_path):
    published = [entry(0, "annotate", None, A)]
    base, digest, base_record = _published(tmp_path, published)
    sdrf = _update(tmp_path, digest, *published, human_edit(1, A, C))
    report = check(sdrf, require_review=True, base_sdrf=base, base_record=base_record)
    assert report.problems == [] and report.published_content_only_human_edits
    assert report.reviewed_entry is None and report.human_edits_after_review == [1]
    assert "changes by a person that no review entry in the record covers (entries 1)" in report.render()
    assert "after the last review" not in report.render()
    # Without the base the same record needs a review.
    assert any("no independent PASS review" in p for p in check(sdrf, require_review=True).problems)


def test_agent_change_to_a_published_record_still_needs_a_review(tmp_path):
    published = [entry(0, "annotate", None, A)]
    base, digest, base_record = _published(tmp_path, published)
    sdrf = _update(tmp_path, digest, *published, entry(1, "revise", A, C))
    report = check(sdrf, require_review=True, base_sdrf=base, base_record=base_record)
    assert any("no independent PASS review" in p for p in report.problems)
    assert not report.published_content_only_human_edits
    sdrf = _update(tmp_path, digest, *published, human_edit(1, A, B), entry(2, "revise", B, C))
    report = check(sdrf, require_review=True, base_sdrf=base, base_record=base_record)
    assert any("no independent PASS review" in p for p in report.problems)


def test_first_record_of_a_published_sdrf_with_only_a_persons_edit(tmp_path):
    base, digest, _ = _published(tmp_path, [])
    sdrf = _update(tmp_path, digest, human_edit(0, A, C))
    report = check(sdrf, require_review=True, base_sdrf=base)
    assert report.problems == [] and report.published_content_only_human_edits
    # An import of the published file adds no content either.
    sdrf = _update(tmp_path, digest, entry(0, "import", None, A, actor=HUMAN), human_edit(1, A, C))
    assert check(sdrf, require_review=True, base_sdrf=base).problems == []
    # An agent's first entry does not pass without a review.
    sdrf = _update(tmp_path, digest, entry(0, "annotate", A, C))
    assert any("no independent PASS review" in p for p in check(sdrf, require_review=True, base_sdrf=base).problems)


def test_a_stamp_cannot_hide_other_changes_to_a_published_sdrf(tmp_path):
    published = [entry(0, "annotate", None, A)]
    base, digest, base_record = _published(tmp_path, published)
    # The organism changed (base: Mus musculus in row 1), but the stamp declares only source name.
    sdrf = _update(tmp_path, digest, *published, entry(1, "stamp", A, C, actor=STAMPER))
    report = check(sdrf, require_review=True, base_sdrf=base, base_record=base_record)
    assert any("characteristics[organism]" in p and "no manual-edit" in p for p in report.problems), report.problems
    assert not report.published_content_only_human_edits
    # Declared by a person's manual-edit, the same change passes, with or without a stamp after it.
    for later in ([human_edit(1, A, C)], [human_edit(1, A, B), entry(2, "stamp", B, C, actor=STAMPER)]):
        sdrf = _update(tmp_path, digest, *published, *later)
        assert check(sdrf, require_review=True, base_sdrf=base, base_record=base_record).problems == []
    # A person's entry that declares other columns does not cover it either.
    wrong = human_edit(1, A, C)
    wrong["changes"]["columns"] = ["assay name"]
    sdrf = _update(tmp_path, digest, *published, wrong)
    assert check(sdrf, require_review=True, base_sdrf=base, base_record=base_record).problems


def test_summary_does_not_count_a_persons_edit_as_reviewed(tmp_path):
    _publish(tmp_path / "a", full_record())
    edited = reviewed_then(human_edit(2, A, C))
    edited["dataset"] = "PXD000002"
    _publish(tmp_path / "b", edited)
    corpus = summarise([tmp_path])
    summary = next(s for s in corpus.records if s.dataset == "PXD000002")
    assert summary.final_reviewed is False and summary.human_edits_after_review == [2]
    assert "a person's edits that no review entry covers: entries 2" in summary.render()
    totals = corpus.totals()
    assert totals["records_final_content_independently_reviewed"] == 1
    assert totals["datasets_final_content_independently_reviewed_share"] == 0.5
    assert totals["records_final_content_human_edited_after_review"] == 1
    assert totals["datasets_final_content_human_edited_after_review"] == 1
    assert totals["datasets_final_content_human_edited_after_review_share"] == 0.5
    assert "no review entry covers (not counted as reviewed): 1 of 2" in corpus.render()


# --- append moves the evidence digest ------------------------------------------------------------

def _manifest(sdrf: Path, digest: str) -> Path:
    path = sdrf.with_name(provenance.stem(sdrf) + ".evidence.json")
    manifest = {"schema_version": 1, "artifact": sdrf.name, "artifact_sha256": digest, "dataset": "PXD000001",
                "sources": [{"id": "pride", "kind": "repository", "location": "https://example.org"}],
                "claims": [{"location": "characteristics[organism]", "value": "Homo sapiens",
                            "source_ids": ["pride"], "evidence": "record"}]}
    path.write_text(json.dumps(manifest, indent=4, ensure_ascii=False) + "\n", encoding="utf-8")
    return path


def _edit(sdrf: Path, tmp_path: Path) -> Path:
    before = tmp_path / "before.sdrf.tsv"
    before.write_bytes(sdrf.read_bytes())
    write_sdrf(sdrf, [["S1", "Mus musculus", "run 1", "r1.raw"], ROWS[1]])
    return before


def test_manual_edit_moves_the_evidence_digest(tmp_path, monkeypatch):
    _times(monkeypatch)
    sdrf = write_sdrf(tmp_path / "PXD000001" / "PXD000001.sdrf.tsv")
    old = artifact_digest(sdrf)
    evidence = _manifest(sdrf, old)
    original = evidence.read_text(encoding="utf-8")
    append(sdrf, step="annotate", actor=AGENT)
    before = _edit(sdrf, tmp_path)
    messages: list[str] = []
    _, edit = append(sdrf, step="manual-edit", actor=HUMAN, diff_from=before, note="see the PR", messages=messages)
    new = artifact_digest(sdrf)
    assert evidence.read_text(encoding="utf-8") == original.replace(old, new)
    assert edit["evidence_sha256"] == artifact_digest(evidence)
    assert messages == [f"{evidence}: artifact_sha256 updated to {new[:12]} (was {old[:12]})"]
    assert check(sdrf, evidence=evidence).problems == []
    assert not [p for p in evidence.parent.iterdir() if p.name.endswith(".tmp")]


def test_bulk_update_moves_the_evidence_digest_of_a_compact_manifest(tmp_path, monkeypatch):
    _times(monkeypatch)
    sdrf = write_sdrf(tmp_path / "PXD000001.sdrf.tsv")
    evidence = _manifest(sdrf, artifact_digest(sdrf))
    evidence.write_text(json.dumps(json.loads(evidence.read_text(encoding="utf-8"))), encoding="utf-8")
    append(sdrf, step="annotate", actor=AGENT)
    append(sdrf, step="bulk-update", actor=STAMPER, diff_from=_edit(sdrf, tmp_path))
    assert json.loads(evidence.read_text(encoding="utf-8"))["artifact_sha256"] == artifact_digest(sdrf)
    assert "\n" not in evidence.read_text(encoding="utf-8")


def test_manual_edit_after_a_stamp_moves_the_pre_stamp_digest(tmp_path, monkeypatch):
    _times(monkeypatch)
    sdrf = write_sdrf(tmp_path / "PXD000001.sdrf.tsv")
    evidence = _manifest(sdrf, artifact_digest(sdrf))
    append(sdrf, step="annotate", actor=AGENT)
    append(sdrf, step="review", actor=REVIEWER, verdict="PASS", independent=True)
    write_sdrf(sdrf, [["PXD000001-" + r[0], *r[1:]] for r in ROWS])
    append(sdrf, step="stamp", actor=STAMPER, changes={"columns": ["source name"], "cells_changed": 2})
    assert check(sdrf, require_review=True).problems == []
    before = _edit(sdrf, tmp_path)
    append(sdrf, step="manual-edit", actor=HUMAN, diff_from=before, note="n")
    assert json.loads(evidence.read_text(encoding="utf-8"))["artifact_sha256"] == artifact_digest(sdrf)
    report = check(sdrf, require_review=True)
    assert report.problems == [] and report.human_edits_after_review == [3]


def test_manual_edit_leaves_a_stale_digest_alone(tmp_path, monkeypatch):
    _times(monkeypatch)
    sdrf = write_sdrf(tmp_path / "PXD000001.sdrf.tsv")
    evidence = _manifest(sdrf, A)
    original = evidence.read_bytes()
    append(sdrf, step="annotate", actor=AGENT)
    messages: list[str] = []
    _, edit = append(sdrf, step="manual-edit", actor=HUMAN, diff_from=_edit(sdrf, tmp_path), note="n",
                     messages=messages)
    assert evidence.read_bytes() == original and edit["evidence_sha256"] == artifact_digest(evidence)
    assert "does not describe the version just edited" in messages[0]
    assert any("artifact_sha256" in p for p in check(sdrf, evidence=evidence).problems)


def test_keep_evidence_digest_and_other_steps_leave_the_manifest_alone(tmp_path, monkeypatch):
    _times(monkeypatch)
    sdrf = write_sdrf(tmp_path / "PXD000001.sdrf.tsv")
    evidence = _manifest(sdrf, artifact_digest(sdrf))
    original = evidence.read_bytes()
    append(sdrf, step="annotate", actor=AGENT)
    messages: list[str] = []
    append(sdrf, step="manual-edit", actor=HUMAN, diff_from=_edit(sdrf, tmp_path), note="n",
           keep_evidence_digest=True,
           messages=messages)
    assert evidence.read_bytes() == original and "--keep-evidence-digest" in messages[0]

    for step, actor in (("stamp", STAMPER), ("revise", AGENT)):
        sdrf = write_sdrf(tmp_path / step / "PXD000001.sdrf.tsv")
        evidence = _manifest(sdrf, artifact_digest(sdrf))
        original = evidence.read_bytes()
        append(sdrf, step="annotate", actor=AGENT)
        write_sdrf(sdrf, [["PXD000001-" + r[0], *r[1:]] for r in ROWS])
        append(sdrf, step=step, actor=actor, changes={"columns": ["source name"], "cells_changed": 2})
        assert evidence.read_bytes() == original, step


def test_keep_evidence_digest_does_not_read_the_manifest(tmp_path, monkeypatch):
    _times(monkeypatch)
    sdrf = write_sdrf(tmp_path / "PXD000001.sdrf.tsv")
    append(sdrf, step="annotate", actor=AGENT)
    evidence = sdrf.with_name("PXD000001.evidence.json")
    evidence.write_text("{bad", encoding="utf-8")
    _, edit = append(sdrf, step="manual-edit", actor=HUMAN, diff_from=_edit(sdrf, tmp_path), note="n",
           keep_evidence_digest=True)
    assert evidence.read_text(encoding="utf-8") == "{bad" and edit["evidence_sha256"] == artifact_digest(evidence)


def test_manifest_update_keeps_a_symlink(tmp_path, monkeypatch):
    _times(monkeypatch)
    sdrf = write_sdrf(tmp_path / "PXD000001.sdrf.tsv")
    target = _manifest(sdrf, artifact_digest(sdrf)).rename(tmp_path / "real.json")
    link = sdrf.with_name("PXD000001.evidence.json")
    link.symlink_to(target)
    append(sdrf, step="annotate", actor=AGENT)
    append(sdrf, step="manual-edit", actor=HUMAN, diff_from=_edit(sdrf, tmp_path), note="n")
    assert link.is_symlink()
    assert json.loads(target.read_text(encoding="utf-8"))["artifact_sha256"] == artifact_digest(sdrf)


def test_manifest_rewrite_keeps_ascii_escapes(tmp_path, monkeypatch):
    _times(monkeypatch)
    sdrf = write_sdrf(tmp_path / "PXD000001.sdrf.tsv")
    evidence = _manifest(sdrf, artifact_digest(sdrf))
    manifest = json.loads(evidence.read_text(encoding="utf-8"))
    # The digest appears twice, so the file is written again rather than patched in place.
    manifest["sources"][0].update(artifact_sha256=manifest["artifact_sha256"], note="caf\u00e9")
    evidence.write_text(json.dumps(manifest, indent="\t") + "\n", encoding="utf-8")
    append(sdrf, step="annotate", actor=AGENT)
    append(sdrf, step="manual-edit", actor=HUMAN, diff_from=_edit(sdrf, tmp_path), note="n")
    text = evidence.read_text(encoding="utf-8")
    assert "caf\\u00e9" in text and "\n\t\"" in text
    updated = json.loads(text)
    assert updated["artifact_sha256"] == artifact_digest(sdrf)
    assert updated["sources"][0]["artifact_sha256"] == manifest["artifact_sha256"]


def test_cli_reports_the_evidence_update(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv(provenance.NOW_ENV, "2026-12-21T10:00:00Z")
    sdrf = write_sdrf(tmp_path / "PXD000001.sdrf.tsv")
    evidence = _manifest(sdrf, artifact_digest(sdrf))
    human = ["--actor-kind", "human", "--actor-name", "curator", "--role", "maintainer"]
    assert _cli(monkeypatch, "provenance", "append", str(sdrf), "--step", "import", *human) == 0
    before = _edit(sdrf, tmp_path)
    capsys.readouterr()
    assert _cli(monkeypatch, "provenance", "append", str(sdrf), "--step", "manual-edit", *human,
                "--diff-from", str(before), "--keep-evidence-digest", "--note", "n") == 0
    assert "--keep-evidence-digest" in capsys.readouterr().err
    before = _edit(sdrf, tmp_path)
    write_sdrf(sdrf, ROWS)
    assert _cli(monkeypatch, "provenance", "append", str(sdrf), "--step", "manual-edit", *human,
                "--diff-from", str(before), "--note", "n") == 0
    # The second edit restored the original table, the digest the manifest was kept on.
    assert "already is the new digest" in capsys.readouterr().err
    assert json.loads(evidence.read_text(encoding="utf-8"))["artifact_sha256"] == artifact_digest(sdrf)


# --- summary --------------------------------------------------------------------------------------

def test_summary_of_a_directory(tmp_path):
    _publish(tmp_path / "a", full_record())
    second = full_record()
    for item in second["entries"]:
        if item["actor"]["role"] == "producer" and "model" in item["actor"]:
            item["actor"]["model"] = "claude-sonnet-5"
    second["entries"] = second["entries"][:3]
    second["dataset"] = "PXD000002"
    _publish(tmp_path / "b", second)
    (tmp_path / "c").mkdir()
    (tmp_path / "c" / "broken.provenance.json").write_text("[]", encoding="utf-8")

    corpus = summarise([tmp_path])
    assert corpus.exit_code == 1 and list(corpus.invalid) == [str(tmp_path / "c" / "broken.provenance.json")]
    first = next(s for s in corpus.records if s.dataset == "PXD000001")
    assert first.rounds == 2 and first.final_verdict == "PASS" and first.final_reviewed
    assert first.models == {"producer": ["claude-opus-5-5"], "reviewer": ["unknown"]}
    assert first.agents["producer"] == ["sdrf-agentic-annotator 1.0", "sdrf-annotate"]
    assert first.findings == {"provenance": {"deferred": 1}, "sample_assignment": {"fixed": 1}}
    assert first.cells_changed == 5
    totals = corpus.totals()
    assert totals["datasets_per_producing_model"] == {"claude-opus-5-5": 1, "claude-sonnet-5": 1}
    assert totals["datasets"] == 2
    assert totals["findings_fixed_by_category"] == {"sample_assignment": 2}
    assert totals["records_final_content_independently_reviewed"] == 1
    assert totals["datasets_final_content_independently_reviewed"] == 1
    assert totals["datasets_final_content_independently_reviewed_share"] == 0.5
    assert totals["records_per_review_rounds"] == {"1": 1, "2": 1}
    assert "datasets per producing model" in corpus.render()


def test_corpus_share_counts_datasets_not_records(tmp_path):
    _publish(tmp_path / "a", full_record())
    for name in ("PXD000002-tmt", "PXD000002-silac"):
        doc = full_record()
        doc["dataset"], doc["artifact"] = "PXD000002", name + ".sdrf.tsv"
        doc["entries"] = doc["entries"][:3]
        folder = tmp_path / name
        folder.mkdir()
        (folder / (name + ".provenance.json")).write_text(json.dumps(doc), encoding="utf-8")
    totals = summarise([tmp_path]).totals()
    assert totals["datasets"] == 2 and totals["records"] == 3
    assert totals["records_final_content_independently_reviewed"] == 1
    assert totals["datasets_final_content_independently_reviewed"] == 1
    assert totals["datasets_final_content_independently_reviewed_share"] == 0.5


def test_summary_of_an_empty_directory_says_so(tmp_path):
    corpus = summarise([tmp_path])
    assert corpus.records == [] and corpus.exit_code == 0
    assert corpus.render() == f"no *.provenance.json found under {tmp_path}"


# --- CLI ------------------------------------------------------------------------------------------

def _cli(monkeypatch, *argv: str) -> int:
    from tools.cli import main

    monkeypatch.setattr(sys, "argv", ["tools", *argv])
    with pytest.raises(SystemExit) as exit_info:
        main()
    return exit_info.value.code


def test_cli_exit_codes(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv(provenance.NOW_ENV, "2026-12-21T10:00:00Z")
    sdrf = write_sdrf(tmp_path / "PXD000001" / "PXD000001.sdrf.tsv")
    assert _cli(monkeypatch, "provenance", "check", str(sdrf)) == 1
    agent = ["--actor-kind", "agent", "--actor-name", "sdrf-annotate", "--role", "producer"]
    assert _cli(monkeypatch, "provenance", "append", str(sdrf), "--step", "annotate", *agent) == 2
    assert "model is required" in capsys.readouterr().err
    assert _cli(monkeypatch, "provenance", "append", str(sdrf), "--step", "annotate", *agent,
                "--model", "claude-opus-5-5") == 0
    capsys.readouterr()
    assert _cli(monkeypatch, "provenance", "check", str(sdrf), "--json") == 0
    assert json.loads(capsys.readouterr().out)["ok"] is True
    assert _cli(monkeypatch, "provenance", "check", str(sdrf), "--require-review") == 1
    reviewer = ["--actor-kind", "human", "--actor-name", "maintainer", "--role", "reviewer"]
    assert _cli(monkeypatch, "provenance", "append", str(sdrf), "--step", "review", *reviewer,
                "--verdict", "PASS", "--independent") == 0
    capsys.readouterr()
    assert _cli(monkeypatch, "provenance", "check", str(sdrf), "--require-review", "--json") == 0
    assert json.loads(capsys.readouterr().out)["reviewed_entry"] == 1
    assert _cli(monkeypatch, "provenance", "summary", str(tmp_path), "--json") == 0
    assert json.loads(capsys.readouterr().out)["totals"]["records"] == 1
    sdrf.with_name("PXD000001.provenance.json").write_text("not json", encoding="utf-8")
    assert _cli(monkeypatch, "provenance", "check", str(sdrf)) == 2
    assert _cli(monkeypatch, "provenance", "check", str(tmp_path / "missing.sdrf.tsv")) == 2


def test_cli_append_changes_flags(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv(provenance.NOW_ENV, "2026-12-21T10:00:00Z")
    sdrf = write_sdrf(tmp_path / "PXD000001.sdrf.tsv")
    human = ["--actor-kind", "human", "--actor-name", "curator", "--role", "maintainer"]
    assert _cli(monkeypatch, "provenance", "append", str(sdrf), "--step", "import", *human) == 0
    assert _cli(monkeypatch, "provenance", "append", str(sdrf), "--step", "manual-edit", *human,
                "--columns", "source name") == 2
    assert "go together" in capsys.readouterr().err
    write_sdrf(sdrf, [["S9", *ROWS[0][1:]], ROWS[1]])
    assert _cli(monkeypatch, "provenance", "append", str(sdrf), "--step", "manual-edit", *human,
                "--columns", "source name", "--cells-changed", "0", "--note", "declared by hand",
                "--input-tokens", "10", "--usd", "0.5") == 0
    doc = json.loads(sdrf.with_name("PXD000001.provenance.json").read_text(encoding="utf-8"))
    assert doc["entries"][1]["changes"] == {"columns": ["source name"], "cells_changed": 0}
    assert doc["entries"][1]["cost"] == {"input_tokens": 10, "usd": 0.5}


# --- stdlib only ----------------------------------------------------------------------------------

def _imports(path: Path) -> set[tuple[str, int]]:
    """(module, level) of every import statement, including the ones inside functions."""
    found: set[tuple[str, int]] = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            found.update((alias.name, 0) for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            found.add((node.module or "", node.level))
    return found


def test_provenance_imports_only_stdlib_and_stdlib_only_tools_modules():
    stdlib = set(sys.stdlib_module_names) | {"__future__"}
    seen: set[str] = set()
    pending = ["provenance"]
    while pending:
        name = pending.pop()
        if name in seen:
            continue
        seen.add(name)
        for module, level in _imports(REPO / "tools" / f"{name}.py"):
            if level:  # review_gate's script-mode fallback imports its sibling relatively
                pending.append(module.split(".")[0])
            elif module.split(".")[0] == "tools":
                pending.append(module.split(".")[1])
            elif module.split(".")[0] in ("json_schema", "line_endings"):  # script-mode siblings
                pending.append(module.split(".")[0])
            else:
                assert module.split(".")[0] in stdlib, f"tools/{name}.py imports {module}"
    assert {"json_schema", "line_endings", "review_gate"} <= seen


def test_check_runs_without_site_packages(tmp_path):
    doc = full_record()
    sdrf = _publish(tmp_path, doc)
    proc = subprocess.run(
        [sys.executable, "-S", "-m", "tools", "provenance", "check", str(sdrf), "--require-review"],
        cwd=REPO, capture_output=True, text=True, check=False,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr


# --- the correction flow: notes, messages, the minimal manifest ----------------------------------

def test_manual_edit_keeps_the_persons_note_when_the_evidence_digest_moves(tmp_path, monkeypatch):
    _times(monkeypatch)
    sdrf = write_sdrf(tmp_path / "PXD000001.sdrf.tsv")
    _manifest(sdrf, artifact_digest(sdrf))
    append(sdrf, step="annotate", actor=AGENT)
    messages: list[str] = []
    _, edit = append(sdrf, step="manual-edit", actor=HUMAN, diff_from=_edit(sdrf, tmp_path),
                     note="organism fixed per the authors; see the PR description", messages=messages)
    assert edit["note"] == "organism fixed per the authors; see the PR description"
    assert "artifact_sha256 updated" in messages[0]
    doc = json.loads(sdrf.with_name("PXD000001.provenance.json").read_text(encoding="utf-8"))
    assert doc["entries"][1]["note"] == edit["note"]


def test_append_refuses_a_step_that_changed_nothing(tmp_path, monkeypatch):
    _times(monkeypatch)
    sdrf = write_sdrf(tmp_path / "PXD000001.sdrf.tsv")
    append(sdrf, step="annotate", actor=AGENT)
    before = tmp_path / "before.sdrf.tsv"
    before.write_bytes(sdrf.read_bytes())
    with pytest.raises(ProvenanceInputError, match=r"nothing changed since entries\[0\]; edit the SDRF first"):
        append(sdrf, step="manual-edit", actor=HUMAN, diff_from=before, note="n")
    # Without a record: nothing changed since the published SDRF.
    other = write_sdrf(tmp_path / "x" / "PXD000002.sdrf.tsv")
    with pytest.raises(ProvenanceInputError, match="nothing changed since the published SDRF"):
        append(other, step="manual-edit", actor=HUMAN, diff_from=other, note="n")
    assert not other.with_name("PXD000002.provenance.json").exists()


def test_append_diff_from_mismatch_names_both_digests_and_the_recovery(tmp_path, monkeypatch):
    _times(monkeypatch)
    sdrf = write_sdrf(tmp_path / "PXD000001.sdrf.tsv")
    published = tmp_path / "published.sdrf.tsv"
    published.write_bytes(sdrf.read_bytes())
    append(sdrf, step="annotate", actor=AGENT)
    append(sdrf, step="manual-edit", actor=HUMAN, diff_from=_edit(sdrf, tmp_path), note="first edit")
    write_sdrf(sdrf, [["S1", "Mus musculus", "run 9", "r1.raw"], ROWS[1]])
    with pytest.raises(ProvenanceInputError) as info:
        append(sdrf, step="manual-edit", actor=HUMAN, diff_from=published, note="second edit")
    message = str(info.value)
    assert artifact_digest(published)[:12] in message
    assert "entries[1].sha256_after" in message
    assert "git checkout upstream/main -- " in message and "PXD000001.provenance.json" in message
    assert "--diff-from the published SDRF" in message


def test_existing_record_with_base_sdrf_says_how_to_start_again(tmp_path, monkeypatch):
    _times(monkeypatch)
    sdrf = write_sdrf(tmp_path / "PXD000001.sdrf.tsv")
    append(sdrf, step="annotate", actor=AGENT)
    with pytest.raises(ProvenanceInputError, match="delete it and run append again"):
        append(sdrf, step="annotate", actor=AGENT, base_sdrf=sdrf)


def _legacy(tmp_path):
    """A published SDRF without sidecars, a copy of it, and the person's edit of the organism."""
    sdrf = write_sdrf(tmp_path / "datasets" / "PXD000001" / "PXD000001.sdrf.tsv")
    published = tmp_path / "published.sdrf.tsv"
    published.write_bytes(sdrf.read_bytes())
    write_sdrf(sdrf, [["S1", "Mus musculus", "run 1", "r1.raw"], ["S2", "Mus musculus", "run 2", "r2.raw"]])
    return sdrf, published


def test_first_correction_starts_from_diff_from_and_writes_a_minimal_manifest(tmp_path, monkeypatch):
    _times(monkeypatch)
    sdrf, published = _legacy(tmp_path)
    messages: list[str] = []
    note = "organism is mouse per the authors; see the PR description"
    _, first = append(sdrf, step="manual-edit", actor=HUMAN, diff_from=published, note=note, messages=messages)
    evidence = sdrf.with_name("PXD000001.evidence.json")
    assert first["sha256_before"] == artifact_digest(published)
    assert first["note"] == note
    assert messages == [f"wrote minimal evidence manifest {evidence}"]
    manifest = json.loads(evidence.read_text(encoding="utf-8"))
    assert schema_errors(load_schema("evidence-manifest"), manifest) == []
    from tools.json_schema import manifest_errors
    assert manifest_errors(manifest) == []
    assert manifest["artifact_sha256"] == artifact_digest(sdrf) and manifest["dataset"] == "PXD000001"
    assert manifest["sources"] == [{"id": "pr", "kind": "correction", "location": "pull request description"}]
    assert manifest["claims"] == [{"location": "characteristics[organism] rows 1-2", "value": "Mus musculus",
                                   "source_ids": ["pr"], "evidence": note}]
    assert first["evidence_sha256"] == artifact_digest(evidence)
    report = check(sdrf, evidence=evidence, base_sdrf=published, require_review=True)
    assert report.problems == [] and report.published_content_only_human_edits


def test_first_correction_needs_a_note_for_the_manifest(tmp_path, monkeypatch):
    _times(monkeypatch)
    sdrf, published = _legacy(tmp_path)
    with pytest.raises(ProvenanceInputError, match="pass --note"):
        append(sdrf, step="manual-edit", actor=HUMAN, diff_from=published)
    assert not sdrf.with_name("PXD000001.provenance.json").exists()
    assert not sdrf.with_name("PXD000001.evidence.json").exists()
    # An agent's edit gets no manifest written for it.
    append(sdrf, step="manual-edit", actor=AGENT, diff_from=published)
    assert not sdrf.with_name("PXD000001.evidence.json").exists()


def test_check_names_the_missing_base_record(tmp_path):
    published = [entry(0, "annotate", None, A), entry(1, "review", A, A)]
    base, digest, base_record = _published(tmp_path, published)
    sdrf = _update(tmp_path, digest, *published, human_edit(2, A, C))
    problems = check(sdrf, require_review=True, base_sdrf=base).problems
    assert problems[0] == ("this record continues a published record: pass it with --base-record "
                           "<published .provenance.json>")
    assert check(sdrf, require_review=True, base_sdrf=base, base_record=base_record).problems == []


def test_check_explains_a_published_record_that_changed_since_the_branch(tmp_path):
    published = [entry(0, "annotate", None, A), human_edit(1, A, B)]
    base, digest, base_record = _published(tmp_path, published)
    sdrf = _update(tmp_path, digest, entry(0, "annotate", None, A), {**human_edit(1, A, B), "note": "mine"})
    problems = check(sdrf, require_review=True, base_sdrf=base, base_record=base_record).problems
    assert any("the published record changed since this PR branched: keep main's sidecars and append again" in p
               for p in problems), problems
    assert any("the last entry's sha256_after" in p for p in problems)
    assert not any("(append one)" in p for p in problems)


def test_check_gives_the_expected_evidence_digest(tmp_path):
    sdrf = _publish(tmp_path, record(entry(0, "annotate", None, C)))
    evidence = _manifest(sdrf, B)
    problems = check(sdrf, evidence=evidence).problems
    digest = artifact_digest(sdrf)
    assert any(f"set it to {digest} (sdrf-tools digest {sdrf})" in p for p in problems), problems
    assert not any("stamp" in p for p in problems)


# --- the correction flow: messages that point at the real cause -----------------------------------

def test_nothing_changed_after_append_says_to_commit_the_sidecars(tmp_path, monkeypatch):
    _times(monkeypatch)
    sdrf, published = _legacy(tmp_path)
    append(sdrf, step="manual-edit", actor=HUMAN, diff_from=published, note="mouse; see the PR description")
    with pytest.raises(ProvenanceInputError) as info:
        append(sdrf, step="manual-edit", actor=HUMAN, diff_from=published, note="again")
    message = str(info.value)
    assert "nothing changed since entries[0]" in message
    assert f"git add {sdrf} {sdrf.with_name('PXD000001.provenance.json')}" in message
    assert "git checkout upstream/main -- " in message and "already on main" in message


def test_nothing_changed_since_a_published_copy_taken_after_the_edit(tmp_path, monkeypatch):
    _times(monkeypatch)
    sdrf, _ = _legacy(tmp_path)
    late = tmp_path / "late.sdrf.tsv"
    late.write_bytes(sdrf.read_bytes())
    with pytest.raises(ProvenanceInputError,
                       match=f"{late} is not the published SDRF: take it with git show upstream/main:{sdrf} > {late}"):
        append(sdrf, step="manual-edit", actor=HUMAN, diff_from=late, note="n")
    # --diff-from the SDRF itself: the hint must not overwrite it.
    with pytest.raises(ProvenanceInputError) as info:
        append(sdrf, step="manual-edit", actor=HUMAN, diff_from=sdrf, note="n")
    assert f"git show upstream/main:{sdrf} > /tmp/published.sdrf.tsv" in str(info.value)
    assert f"> {sdrf}" not in str(info.value)


def test_diff_from_the_edited_sdrf_or_an_unknown_file(tmp_path, monkeypatch):
    _times(monkeypatch)
    sdrf = write_sdrf(tmp_path / "PXD000001.sdrf.tsv")
    append(sdrf, step="annotate", actor=AGENT)
    _edit(sdrf, tmp_path)
    late = tmp_path / "late.sdrf.tsv"
    late.write_bytes(sdrf.read_bytes())
    with pytest.raises(ProvenanceInputError, match="is the edited SDRF itself") as info:
        append(sdrf, step="manual-edit", actor=HUMAN, diff_from=late, note="n")
    assert "restore the sidecars" not in str(info.value)
    other = write_sdrf(tmp_path / "other.sdrf.tsv", [["S7", "Danio rerio", "run 1", "r1.raw"]])
    with pytest.raises(ProvenanceInputError, match=r"--diff-from must be the published SDRF \(git show upstream/main:"):
        append(sdrf, step="manual-edit", actor=HUMAN, diff_from=other, note="n")


def test_a_persons_manual_edit_needs_a_note_and_a_changed_cell(tmp_path, monkeypatch):
    _times(monkeypatch)
    sdrf = write_sdrf(tmp_path / "PXD000001.sdrf.tsv")
    append(sdrf, step="annotate", actor=AGENT)
    before = _edit(sdrf, tmp_path)
    with pytest.raises(ProvenanceInputError, match="a person's manual-edit records why: pass --note"):
        append(sdrf, step="manual-edit", actor=HUMAN, diff_from=before)
    write_sdrf(sdrf)
    sdrf.write_bytes(b"\xef\xbb\xbf" + sdrf.read_bytes())
    with pytest.raises(ProvenanceInputError, match="in no cell"):
        append(sdrf, step="manual-edit", actor=HUMAN, diff_from=before, note="re-saved")
    assert len(json.loads(sdrf.with_name("PXD000001.provenance.json").read_text(encoding="utf-8"))["entries"]) == 1


def test_check_explains_a_new_record_from_the_wrong_published_copy(tmp_path, monkeypatch):
    _times(monkeypatch)
    sdrf, published = _legacy(tmp_path)
    wrong = write_sdrf(tmp_path / "wrong.sdrf.tsv", [["S7", "Danio rerio", "run 1", "r1.raw"]])
    append(sdrf, step="manual-edit", actor=HUMAN, diff_from=wrong, note="n")
    problems = check(sdrf, require_review=True, base_sdrf=published).problems
    assert len(problems) == 1
    assert (f"this record starts from another version (sha256_before {artifact_digest(wrong)[:12]}, "
            f"base {artifact_digest(published)[:12]})") in problems[0]
    assert "delete both sidecars and run append again" in problems[0]


def test_check_treats_an_empty_base_record_as_none(tmp_path, monkeypatch, capsys):
    _times(monkeypatch)
    sdrf, published = _legacy(tmp_path)
    append(sdrf, step="manual-edit", actor=HUMAN, diff_from=published, note="n")
    empty = tmp_path / "published.provenance.json"
    empty.write_bytes(b"")
    report = check(sdrf, require_review=True, base_sdrf=published, base_record=empty)
    assert report.problems == [] and report.published_content_only_human_edits
    assert "main has no record for this SDRF" in report.remarks[0]
    assert "main has no record for this SDRF" in report.render()


def test_check_names_a_byte_order_mark_added_after_append(tmp_path, monkeypatch):
    _times(monkeypatch)
    sdrf, published = _legacy(tmp_path)
    append(sdrf, step="manual-edit", actor=HUMAN, diff_from=published, note="n")
    sdrf.write_bytes(b"\xef\xbb\xbf" + sdrf.read_bytes().replace(b"\n", b"\r\n"))
    problems = check(sdrf, base_sdrf=published).problems
    assert problems == [("the SDRF changed after the last entry only by a byte order mark (a spreadsheet saved it "
                         "as \"UTF-8 with BOM\"): save it as UTF-8 without BOM")]


def test_append_refuses_an_sdrf_with_conflict_markers(tmp_path, monkeypatch):
    _times(monkeypatch)
    sdrf, published = _legacy(tmp_path)
    text = sdrf.read_text(encoding="utf-8").split("\n")
    sdrf.write_text("\n".join([text[0], "<<<<<<< HEAD", text[1], "=======", "S1\tRattus\trun 1\tr1.raw",
                               ">>>>>>> upstream/main", *text[2:]]), encoding="utf-8")
    with pytest.raises(ProvenanceInputError, match="git conflict markers"):
        append(sdrf, step="manual-edit", actor=HUMAN, diff_from=published, note="n")
    assert not sdrf.with_name("PXD000001.provenance.json").exists()
