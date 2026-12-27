"""`blockers` in the evidence manifest: the schema, `sdrf-tools blockers` and the publication gate."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from tools import provenance
from tools.blockers import BLOCKER_REASONS, UNBLOCK_BY, collect, main
from tools.json_schema import (
    blocker_summary,
    load_schema,
    manifest_errors,
    manifest_warnings,
    schema_errors,
)

REPO = Path(__file__).resolve().parents[1]
ENTRY = {"reason": "no-channel-map", "detail": "No source assigns the reporters.", "unblock": "A channel table.",
         "unblock_by": "submitter", "source_ids": ["pride"], "files": ["a.raw"]}


def blocked(*entries, **extra):
    return {"schema_version": 1, "dataset": "PXD000001", "claims": [],
            "sources": [{"id": "pride", "kind": "repository", "location": "https://example.org"}],
            "blockers": list(entries or (ENTRY,)), **extra}


CLAIM = {"location": "characteristics[organism]", "value": "Homo sapiens", "source_ids": ["pride"], "evidence": "record"}


def published(**extra):
    manifest = blocked(**extra)
    del manifest["blockers"]
    return {**manifest, "artifact": "PXD000001.sdrf.tsv", "claims": [CLAIM]}


def test_blocked_manifest_needs_no_sdrf():
    assert manifest_errors(blocked()) == []
    assert manifest_errors(blocked({"reason": "duplicate", "detail": "Same runs as PXD000002."})) == []


def test_draft_with_claims_can_be_blocked():
    assert manifest_errors({**published(), "blockers": [ENTRY]}) == []


def _without(manifest, key):
    return {k: v for k, v in manifest.items() if k != key}


@pytest.mark.parametrize("manifest, message", [
    (_without(published(), "artifact"), "artifact is required"),
    ({**published(), "claims": []}, "claims must have at least 1 item(s)"),
    (_without(blocked(), "blockers"), "claims must have at least 1 item(s)"),
    (blocked(claims=[CLAIM]), "artifact is required"),
    ({**blocked(), "blockers": []}, "blockers must have at least 1 item(s)"),
    (blocked({**ENTRY, "reason": "no-idea"}), "blockers[0].reason must be one of"),
    (blocked({"reason": "other"}), "blockers[0].detail is required"),
    (blocked({**ENTRY, "unblock_by": "me"}), "blockers[0].unblock_by must be one of"),
    (blocked({**ENTRY, "who": "x"}), "blockers[0].who is not allowed"),
    (blocked({**ENTRY, "source_ids": ["paper"]}), "blockers[0].source_ids cites 'paper'"),
])
def test_bad_manifests(manifest, message):
    errors = manifest_errors(manifest)
    assert any(message in error for error in errors), errors


def test_validator_agrees_with_reference_implementation():
    jsonschema = pytest.importorskip("jsonschema")
    schema = load_schema("evidence-manifest")
    validator = jsonschema.Draft202012Validator(schema)
    for doc in (blocked(), published(), _without(published(), "artifact"), blocked(claims=[CLAIM]),
                {**blocked(), "blockers": []}, {**blocked(), "blockers": "x"}, _without(blocked(), "blockers")):
        assert (schema_errors(schema, doc) == []) == validator.is_valid(doc), doc


def test_warnings_and_summary():
    entry = {"reason": "source-inaccessible", "detail": "The paper is paywalled."}
    assert manifest_warnings(blocked(entry)) == [
        "blockers[0] is source-inaccessible, but unavailable lists no source"]
    assert manifest_warnings(blocked(entry, unavailable=[{"location": "doi:1", "reason": "paywall"}])) == []
    assert manifest_warnings(blocked(ENTRY, ENTRY)) == ["blockers[1] repeats blockers[0]"]
    assert blocker_summary(blocked(ENTRY, entry)) == "blockers: 2 (no-channel-map, source-inaccessible)"
    assert blocker_summary(published()) is None


def test_reasons_are_documented():
    text = (REPO / "skills/sdrf-annotate/references/gather-context.md").read_text(encoding="utf-8")
    description = load_schema("evidence-manifest")["properties"]["blockers"]["items"]["properties"]["reason"]["description"]
    for reason in BLOCKER_REASONS:
        assert f"| `{reason}` |" in text and f"{reason}: " in description
    assert all(f"`{who}`" in text for who in UNBLOCK_BY)


def write(path, manifest):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(manifest), encoding="utf-8")
    return path


def test_report_counts_and_filters(tmp_path):
    second = {"reason": "duplicate", "detail": "x", "unblock_by": "nobody"}
    write(tmp_path / "a/a.evidence.json", blocked(ENTRY, {**ENTRY, "detail": "second plex"}))
    write(tmp_path / "b/b.evidence.json", blocked(ENTRY, second))
    write(tmp_path / "c/c.evidence.json", published())
    report = collect([tmp_path])
    assert (report["manifests"], report["blocked"]) == (3, 2)
    assert {k: n for k, n in report["by_reason"].items() if n} == {"no-channel-map": 2, "duplicate": 1}
    assert {k: n for k, n in report["by_unblock_by"].items() if n} == {"submitter": 2, "nobody": 1}
    assert [Path(f["path"]).name for f in collect([tmp_path], ["duplicate"])["files"]] == ["b.evidence.json"]


def test_cli_output_and_exit_codes(tmp_path, capsys):
    good = write(tmp_path / "ok/a.evidence.json", blocked())
    assert main([str(good)]) == 0
    out = capsys.readouterr().out
    assert "1 blocked" in out and "unblock (submitter): A channel table." in out and "files: a.raw" in out
    assert main([str(good)], as_json=True) == 0
    assert json.loads(capsys.readouterr().out)["blocked"] == 1
    bad = write(tmp_path / "bad/b.evidence.json", blocked({"reason": "other"}))
    assert main([str(bad)]) == 1
    (tmp_path / "none").mkdir()
    assert main([str(tmp_path / "none")]) == 1
    broken = tmp_path / "x.evidence.json"
    broken.write_text("{", encoding="utf-8")
    assert main([str(broken), str(good)]) == 2


def test_publication_gate_rejects_open_blockers(tmp_path):
    sdrf = tmp_path / "PXD000001.sdrf.tsv"
    sdrf.write_text("source name\ns1\n", encoding="utf-8")
    digest = provenance.sdrf_digest(sdrf)
    evidence = write(tmp_path / "PXD000001.evidence.json", {**published(), "blockers": [ENTRY]})

    def problems(require_review):
        return provenance._evidence_problems(evidence, {digest}, sdrf, digest, require_review)

    assert problems(False) == []
    assert any("still lists blockers (no-channel-map)" in p for p in problems(True))
    write(evidence, published())
    assert problems(True) == []
