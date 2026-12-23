"""Tests for tools/conflict_backfill.py: worklist, proposal checks and minimal-diff writing."""

from __future__ import annotations

import json
import sys

import pytest

from tools.conflict_backfill import BackfillError, apply, candidates, run_cli, suggested_rule
from tools.json_schema import manifest_errors


def _manifest() -> dict:
    return {
        "schema_version": 1,
        "artifact": "datasets/PXD000001/PXD000001.sdrf.tsv",
        "dataset": "PXD000001",
        "sources": [
            {"id": "pride", "kind": "repository", "location": "https://example/PXD000001"},
            {"id": "raw", "kind": "raw-file", "location": "run1.raw"},
            {"id": "paper", "kind": "publication", "location": "PMC1"},
        ],
        "claims": [
            {"location": "characteristics[organism] rows 1-4", "value": "Homo sapiens", "source_ids": ["pride"],
             "evidence": "PRIDE organisms and paper Methods agree."},
            {"location": "comment[instrument] rows 1-4", "value": "NT=Q Exactive HF-X;AC=MS:1002877",
             "source_ids": ["raw"],
             "evidence": "The raw header names Q Exactive HF-X; this contradicts PRIDE, which lists Q Exactive HF."},
            {"location": "characteristics[age] rows 1-4", "value": "not available", "source_ids": ["paper"],
             "evidence": "No per-sample age."},
        ],
        "limitations": ["characteristics[age]: the supplement and the paper text disagree on the cohort ages"],
    }


def _write(tmp_path, manifest=None, indent=2, name="PXD000001"):
    path = tmp_path / "datasets" / name / f"{name}.evidence.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(manifest or _manifest(), indent=indent, ensure_ascii=False) + "\n", encoding="utf-8")
    return path


def _proposal(path, **conflict):
    base = {
        "observations": [{"source_id": "raw", "value": "Q Exactive HF-X"},
                         {"source_id": "pride", "value": "Q Exactive HF"}],
        "chosen": "NT=Q Exactive HF-X;AC=MS:1002877",
        "rejected": [{"source_id": "pride", "value": "Q Exactive HF"}],
        "rule": "acquisition", "status": "resolved",
    }
    base.update(conflict)
    return {"manifest": str(path), "claim_index": 1, "location": "comment[instrument] rows 1-4",
            "decision": "conflict", "conflict": base}


@pytest.mark.parametrize("column,rule", [
    ("comment[instrument]", "acquisition"), ("comment[precursor mass tolerance]", "search"),
    ("comment[cleavage agent details]", "preparation"), ("characteristics[organism part]", "sample"),
    ("characteristics[age]", "sample"), ("factor value[disease]", "design"), ("source name", "design"),
    ("comment[label]", None), ("comment[alkylation reagent]", None), ("characteristics[biological replicate]", "design"),
])
def test_suggested_rule(column, rule):
    assert suggested_rule(column) == rule


def test_candidates_find_prose_in_evidence_and_limitations(tmp_path):
    path = _write(tmp_path)
    items = candidates([tmp_path])
    assert [(i["claim_index"], i["suggested_rule"]) for i in items] == [(1, "acquisition"), (2, "sample")]
    assert items[1]["limitations"] == _manifest()["limitations"]
    assert items[0]["manifest"] == str(path) and items[0]["sources"][1]["id"] == "raw"


def test_candidates_skip_claims_that_already_have_a_conflict(tmp_path):
    path = _write(tmp_path)
    apply([_proposal(path)], in_place=True)
    assert [i["claim_index"] for i in candidates([path])] == [2]


def test_apply_writes_only_the_conflict_to_a_copy(tmp_path):
    path = _write(tmp_path, indent=1)
    original = path.read_text(encoding="utf-8")
    out = tmp_path / "out"
    report = apply([_proposal(path)], out_dir=out, root=tmp_path)
    assert len(report["applied"]) == 1 and report["refused"] == []
    assert path.read_text(encoding="utf-8") == original  # the original is untouched
    written = out / "datasets" / "PXD000001" / "PXD000001.evidence.json"
    patched = json.loads(written.read_text(encoding="utf-8"))
    assert manifest_errors(patched) == []
    assert patched["claims"][1]["source_ids"] == ["raw", "pride"]
    assert report["applied"][0]["added_source_ids"] == ["pride"]
    del patched["claims"][1]["conflict"]
    patched["claims"][1]["source_ids"] = ["raw"]
    assert json.dumps(patched, indent=1, ensure_ascii=False) + "\n" == original  # same layout, nothing else changed


def test_none_decisions_write_nothing(tmp_path):
    path = _write(tmp_path)
    report = apply([{"manifest": str(path), "claim_index": 2, "location": "x", "decision": "none"}],
                   out_dir=tmp_path / "out", root=tmp_path)
    assert report["no_conflict"] == 1 and report["written"] == [] and not (tmp_path / "out").exists()


@pytest.mark.parametrize("change,reason", [
    (lambda p: p.update(location="comment[instrument] rows 1-8"), "has another location"),
    (lambda p: p.update(claim_index=9), "not a claim of this manifest"),
    (lambda p: p["conflict"]["observations"][1].update(value="Orbitrap Fusion"), "not found in the manifest's text"),
    (lambda p: p["conflict"]["observations"][1].update(source_id="pride-api"), "not in sources[].id"),
    (lambda p: p["conflict"].update(chosen="Q Exactive HF"), "new schema errors"),
    (lambda p: p["conflict"].pop("rule"), "new schema errors"),
    (lambda p: p.update(decision="maybe"), "decision must be"),
])
def test_bad_proposals_are_refused(tmp_path, change, reason):
    path = _write(tmp_path)
    proposal = _proposal(path)
    change(proposal)
    report = apply([proposal], out_dir=tmp_path / "out", root=tmp_path)
    assert report["applied"] == [] and len(report["refused"]) == 1
    assert reason in report["refused"][0]["reason"]
    assert not (tmp_path / "out").exists()


def test_a_claim_that_already_has_a_conflict_is_refused(tmp_path):
    path = _write(tmp_path)
    apply([_proposal(path)], in_place=True)
    report = apply([_proposal(path)], in_place=True)
    assert "already has a conflict" in report["refused"][0]["reason"]


def test_existing_errors_do_not_block_a_proposal(tmp_path):
    """A manifest invalid for another reason (here an unknown claim id cited) still gets its conflict."""
    manifest = _manifest()
    manifest["claims"][0]["source_ids"] = ["nope"]
    path = _write(tmp_path, manifest)
    report = apply([_proposal(path)], out_dir=tmp_path / "out", root=tmp_path)
    assert len(report["applied"]) == 1


def test_hand_formatted_manifests_need_allow_reformat(tmp_path):
    path = _write(tmp_path)
    text = path.read_text(encoding="utf-8").replace('"source_ids": [\n        "pride"\n      ]', '"source_ids": ["pride"]')
    path.write_text(text, encoding="utf-8")
    report = apply([_proposal(path)], out_dir=tmp_path / "out", root=tmp_path)
    assert "hand-formatted" in report["refused"][0]["reason"]
    report = apply([_proposal(path)], out_dir=tmp_path / "out", root=tmp_path, allow_reformat=True)
    assert len(report["applied"]) == 1


def test_unresolved_conflict_is_written_with_its_warning(tmp_path):
    path = _write(tmp_path)
    proposal = _proposal(path, status="unresolved")
    del proposal["conflict"]["rejected"]
    report = apply([proposal], out_dir=tmp_path / "out", root=tmp_path)
    assert report["written"][0]["warnings"] and "is unresolved" in report["written"][0]["warnings"][0]


def test_apply_needs_one_target():
    with pytest.raises(BackfillError):
        apply([], out_dir=None, in_place=False)


def test_cli_round_trip(tmp_path, monkeypatch, capsys):
    _write(tmp_path)
    monkeypatch.chdir(tmp_path)
    assert run_cli(["candidates", "datasets"]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert len(lines) == 2
    item = json.loads(lines[0])
    proposals = tmp_path / "proposals.jsonl"
    proposals.write_text(json.dumps(_proposal(item["manifest"])) + "\n" +
                         json.dumps({**{k: json.loads(lines[1])[k] for k in ("manifest", "claim_index", "location")},
                                     "decision": "none"}) + "\n", encoding="utf-8")
    assert run_cli(["apply", str(proposals), "--out-dir", "out"]) == 0
    assert json.loads(capsys.readouterr().out.splitlines()[0]) == {
        "applied": 1, "refused": 0, "no_conflict": 1, "manifests_written": 1}
    assert (tmp_path / "out" / "datasets" / "PXD000001" / "PXD000001.evidence.json").exists()


def test_sdrf_tools_dispatches_with_help(monkeypatch, capsys):
    from tools.cli import main

    monkeypatch.setattr(sys, "argv", ["tools", "conflict-backfill", "--help"])
    with pytest.raises(SystemExit) as exit_info:
        main()
    assert exit_info.value.code == 0
    assert "candidates" in capsys.readouterr().out
