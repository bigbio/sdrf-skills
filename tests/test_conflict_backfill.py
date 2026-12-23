"""Tests for tools/conflict_backfill.py: worklist, proposal checks and minimal-diff writing."""

from __future__ import annotations

import difflib
import json
import sys

import pytest

from tools.conflict_backfill import (
    BackfillError,
    apply,
    candidates,
    run_cli,
    suggested_rule,
)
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


def _removed_lines(before: str, after: str) -> list[str]:
    """Lines of before that after no longer has: a splice only adds lines, and adds a comma to the line it follows."""
    return [line[2:] for line in difflib.ndiff(before.splitlines(), after.splitlines()) if line.startswith("- ")]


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
    apply([_proposal(path)], in_place=True, root=tmp_path)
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
    (lambda p: p["conflict"]["observations"][1].update(value="Orbitrap Fusion"), "not a whole token"),
    (lambda p: p["conflict"]["observations"][1].update(value="Q"), "not a whole token"),
    (lambda p: p.update(claim_index=True), "not a claim of this manifest"),
    (lambda p: p["conflict"]["observations"][1].update(source_id="pride-api"), "not in sources[].id"),
    (lambda p: p["conflict"].update(chosen="Q Exactive HF"), "differs from the claim's value"),
    (lambda p: p["conflict"].pop("rule"), "rule is required"),
    (lambda p: p["conflict"]["rejected"][0].update(source_id="paper"), "not in this conflict's observations"),
    (lambda p: p["conflict"]["observations"][1].update(source_id="paper"), "no sentence of its text"),
    (lambda p: p["conflict"].update(status="maybe"), "conflict.status must be one of"),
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
    apply([_proposal(path)], in_place=True, root=tmp_path)
    report = apply([_proposal(path)], in_place=True, root=tmp_path)
    assert "already has a conflict" in report["refused"][0]["reason"]


def test_existing_errors_do_not_block_a_proposal_nor_its_checks(tmp_path):
    """A manifest invalid for another reason (as 354 published ones were, by their uncertainties shape) still gets
    its conflict, and the conflict is still checked: manifest_errors stops at schema errors, so it cannot be used."""
    manifest = _manifest()
    manifest["uncertainties"] = [{"column": "c", "reason": "r", "candidate_sources": "one string"}]
    manifest["claims"][0]["source_ids"] = ["nope"]
    path = _write(tmp_path, manifest)
    report = apply([_proposal(path)], out_dir=tmp_path / "out", root=tmp_path)
    assert report["applied"] == [] and "already fails validation" in report["refused"][0]["reason"]
    report = apply([_proposal(path)], out_dir=tmp_path / "out", root=tmp_path, allow_invalid=True)
    assert len(report["applied"]) == 1
    bad = _proposal(path, chosen="TOTALLY DIFFERENT", rejected=[{"source_id": "zzz", "value": "nope"}])
    del bad["conflict"]["rule"]
    report = apply([bad], out_dir=tmp_path / "out2", root=tmp_path, allow_invalid=True)
    assert report["applied"] == [] and "differs from the claim's value" in report["refused"][0]["reason"]


def test_hand_formatted_manifests_get_the_entries_spliced_in(tmp_path):
    path = _write(tmp_path)
    text = path.read_text(encoding="utf-8").replace('"source_ids": [\n        "raw"\n      ]', '"source_ids": ["raw"]')
    path.write_text(text, encoding="utf-8")
    out = tmp_path / "out"
    report = apply([_proposal(path)], out_dir=out, root=tmp_path)
    assert len(report["applied"]) == 1 and report["refused"] == []
    written = (out / "datasets" / "PXD000001" / "PXD000001.evidence.json").read_text(encoding="utf-8")
    assert '"source_ids": ["raw", "pride"]' in written  # the inline array stays inline
    patched = json.loads(written)
    assert manifest_errors(patched) == [] and patched["claims"][1]["conflict"]["rule"] == "acquisition"
    # Only two lines changed (the inline array, and the comma after the evidence); the rest are added lines.
    assert [line.strip()[:12] for line in _removed_lines(text, written)] == ['"source_ids"', '"evidence": ']


@pytest.mark.parametrize("layout", ["compact-claims", "crlf-bom", "tabs"])
def test_splice_keeps_other_layouts(tmp_path, layout):
    manifest = _manifest()
    if layout == "compact-claims":  # each claim on one line
        claims = ",\n    ".join(json.dumps(c, ensure_ascii=False) for c in manifest["claims"])
        body = json.dumps({**manifest, "claims": ["@"]}, indent=2, ensure_ascii=False).replace('"@"', claims)
        raw = body.encode("utf-8") + b"\n"
    elif layout == "crlf-bom":
        body = json.dumps(manifest, indent=3, ensure_ascii=False).replace('"raw"\n', '"raw" \n')
        raw = b"\xef\xbb\xbf" + (body + "\n").replace("\n", "\r\n").encode("utf-8")
    else:
        body = json.dumps(manifest, indent="\t", ensure_ascii=False)
        raw = (body + "\n").encode("utf-8")
    path = tmp_path / "datasets" / "PXD000001" / "PXD000001.evidence.json"
    path.parent.mkdir(parents=True)
    path.write_bytes(raw)
    report = apply([_proposal(path)], in_place=True, root=tmp_path)
    assert len(report["applied"]) == 1, report
    after = path.read_bytes()
    if layout == "crlf-bom":
        assert after.startswith(b"\xef\xbb\xbf") and b"\n" not in after.replace(b"\r\n", b"")
    patched = json.loads(after.decode("utf-8-sig"))
    assert manifest_errors(patched) == [] and patched["claims"][1]["source_ids"] == ["raw", "pride"]
    if layout == "compact-claims":
        assert len(after.splitlines()) == len(raw.splitlines())  # the claim stays on its line
    else:  # the last source id and the evidence line get a comma; every other line is added
        assert len(_removed_lines(raw.decode("utf-8-sig"), after.decode("utf-8-sig"))) == 2
    if layout == "tabs":
        assert '\n\t\t\t\t"observations": [\n\t\t\t\t\t{' in after.decode("utf-8")


@pytest.mark.parametrize("array,expected", [
    ('[ "raw" , "paper" ]', '[ "raw" , "paper" , "pride" ]'),
    ('[\n        "raw"\n      , "paper"\n      ]', '[\n        "raw"\n      , "paper"\n      , "pride"\n      ]'),
    ('[]', '["pride"]'),
])
def test_splice_copies_the_array_separator(tmp_path, array, expected):
    manifest = _manifest()
    manifest["claims"][1]["source_ids"] = ["raw", "paper"] if array != "[]" else []
    path = _write(tmp_path, manifest)
    original = json.dumps(manifest["claims"][1]["source_ids"], indent=2).replace("\n", "\n      ")
    text = path.read_text(encoding="utf-8").replace(f'"source_ids": {original}', f'"source_ids": {array}', 1)
    text = text.replace('"dataset": ', '"dataset":  ', 1)  # hand-formatted, so the splice writes it
    path.write_text(text, encoding="utf-8")
    from tools.conflict_backfill import _File
    file = _File(path)
    patched = json.loads(json.dumps(file.manifest))
    patched["claims"][1]["source_ids"].append("pride")
    patched["claims"][1]["conflict"] = {"rule": "acquisition"}
    written = file.dump(patched, [1]).decode("utf-8")
    assert f'"source_ids": {expected}' in written and json.loads(written) == patched


def test_allow_reformat_is_the_way_out_when_the_splice_fails(tmp_path, monkeypatch):
    import tools.conflict_backfill as backfill
    path = _write(tmp_path)
    path.write_text(path.read_text(encoding="utf-8").replace('"raw"\n', '"raw" \n', 1), encoding="utf-8")

    def broken(*args):
        raise BackfillError("cannot insert")
    monkeypatch.setattr(backfill, "_splice", broken)
    report = apply([_proposal(path)], out_dir=tmp_path / "out", root=tmp_path)
    assert "cannot insert" in report["refused"][0]["reason"]
    report = apply([_proposal(path)], out_dir=tmp_path / "out", root=tmp_path, allow_reformat=True)
    assert len(report["applied"]) == 1


def test_splice_handles_several_claims_in_one_manifest(tmp_path):
    manifest = _manifest()
    manifest["claims"][2]["evidence"] = "No per-sample age; the paper says adults, which contradicts PRIDE's 'child'."
    path = _write(tmp_path, manifest)
    path.write_text(path.read_text(encoding="utf-8").replace('"paper"\n      ]', '"paper"]'), encoding="utf-8")
    second = {"manifest": str(path), "claim_index": 2, "location": "characteristics[age] rows 1-4",
              "decision": "conflict", "conflict": {
                  "observations": [{"source_id": "paper", "value": "adults"}, {"source_id": "pride", "value": "child"}],
                  "chosen": "not available", "rule": "sample", "status": "unresolved"}}
    report = apply([_proposal(path), second], in_place=True, root=tmp_path)
    assert len(report["applied"]) == 2, report
    patched = json.loads(path.read_text(encoding="utf-8"))
    assert patched["claims"][2]["source_ids"] == ["paper", "pride"] and "conflict" in patched["claims"][1]


def test_a_source_described_rather_than_named_is_attributed(tmp_path, capsys):
    manifest = _manifest()
    manifest["claims"][1]["evidence"] = ("The raw header names Q Exactive HF-X. The publication's Methods say "
                                         "Q Exactive HF, which disagrees.")
    path = _write(tmp_path, manifest)
    proposal = _proposal(path)
    proposal["conflict"]["observations"][1]["source_id"] = "paper"
    proposal["conflict"]["rejected"][0]["source_id"] = "paper"
    report = apply([proposal], out_dir=tmp_path / "out", root=tmp_path)
    assert len(report["applied"]) == 1, report
    assert report["applied"][0]["added_source_ids"] == ["paper"]
    assert report["applied"][0]["attributed"] == {"paper": "methods"}
    proposals = tmp_path / "p.jsonl"
    proposals.write_text(json.dumps(proposal) + "\n", encoding="utf-8")
    assert run_cli(["apply", str(proposals), "--out-dir", str(tmp_path / "out2"), "--root", str(tmp_path)]) == 0
    assert "attributed: " in capsys.readouterr().err


@pytest.mark.parametrize("change,reason", [
    # the describing word and the value in different sentences
    (lambda m: m["claims"][1].update(evidence="The publication disagrees. The raw header says Q Exactive HF-X, "
                                              "not Q Exactive HF."), "no sentence of its text"),
    # two publications: 'paper' fits both, so it attributes to neither
    (lambda m: m["sources"].append({"id": "preprint", "kind": "publication", "location": "bioRxiv"}),
     "no sentence of its text"),
])
def test_attribution_needs_one_sentence_and_one_source(tmp_path, change, reason):
    manifest = _manifest()
    manifest["claims"][1]["evidence"] = "The raw header names Q Exactive HF-X; the manuscript says Q Exactive HF."
    change(manifest)
    path = _write(tmp_path, manifest)
    proposal = _proposal(path)
    proposal["conflict"]["observations"][1]["source_id"] = "paper"
    proposal["conflict"]["rejected"][0]["source_id"] = "paper"
    report = apply([proposal], out_dir=tmp_path / "out", root=tmp_path)
    assert report["applied"] == [] and reason in report["refused"][0]["reason"]


@pytest.mark.parametrize("sentence,value", [
    ("The paper reports 33, but PRIDE lists 32.", "PRIDE lists 32"),  # the value names another source
    ("PRIDE reports 33 runs (paper Table 1: 32).", "33"),  # two sources in the value's clause
    ("PRIDE, unlike the paper, lists 32 runs.", "32"),  # the paper is in another clause
    ("The paper does not report 33; PRIDE does.", "33"),  # negated
    ("The paper reports 32 rather than 33.", "33"),  # negated
    ("Supplementary Table S2 gives 33 and the paper 32.", "33"),  # an unknown source, the paper after the value
    ("ProteomeXchange lists 33 while the paper reports 32.", "33"),
    ("The authors' spreadsheet has 33 and the paper 32.", "33"),
    ("33 runs per the submitters and 32 per the paper.", "33"),
    ("The paper corrects the count of 33 to 32.", "33"),  # a correction
    ("The paper cites an earlier study that used 33 runs.", "33"),  # third parties
    ("The paper cites PXD000123 with 33 runs.", "33"),
    ("The paper reuses the 33 runs of Smith et al.", "33"),
    ("The paper describes PXD000123 with 33 runs.", "33"),
    ("The publication does not identify the instrument in its Methods as 33.", "33"),  # negation before an alias
    ("No publication reports 33.", "33"),  # negated subject
    ("The publication says iProX reports 33.", "33"),  # a repository that is no source of the manifest
    ("The publication describes PMC1234 with 33 runs.", "33"),  # PMC1234 is not the source's PMC12345
])
def test_attribution_refuses_contested_clauses(sentence, value):
    from tools.conflict_backfill import _attribute
    sources = {"pride": {"id": "pride", "kind": "repository"},
               "pub": {"id": "pub", "kind": "publication", "location": "PMC12345"}}
    assert _attribute(sources, "pub", value, [sentence]) is None


@pytest.mark.parametrize("sentence,value,word", [
    ("The publication's methods (line 89) say 33; the deposit's own text was preferred.", "33", "methods"),
    ("PRIDE lists 32 runs, and the paper reports 33.", "33", "paper"),
    ("The paper (PMC:12345) reports 33.", "33", "paper"),
])
def test_attribution_accepts_a_clear_clause(sentence, value, word):
    from tools.conflict_backfill import _attribute
    sources = {"pride": {"id": "pride", "kind": "repository"},
               "pub": {"id": "pub", "kind": "publication", "location": "PMC12345"}}
    assert _attribute(sources, "pub", value, [sentence]) == word


@pytest.mark.parametrize("evidence,limitation,locators", [
    # PRIDE is the mention nearest to the value, not the publication
    ("The raw header names Q Exactive HF-X, and PRIDE lists Q Exactive HF while the publication is silent.", None,
     None),
    # an evidence without a final period does not run into the next limitation
    ("The raw header names Q Exactive HF-X; PRIDE lists Q Exactive HF",
     "comment[instrument]: the publication does not name the instrument, which contradicts nothing", None),
    # locators are not prose for attribution
    ("The raw header names Q Exactive HF-X; the old list gives Q Exactive HF, which disagrees.", None,
     {"raw": "Methods section of the instrument log"}),
])
def test_attribution_goes_to_the_nearest_source_mention(tmp_path, evidence, limitation, locators):
    manifest = _manifest()
    manifest["claims"][1]["evidence"] = evidence
    if limitation:
        manifest["limitations"] = [limitation]
    if locators:
        manifest["claims"][1]["locators"] = locators
    path = _write(tmp_path, manifest)
    proposal = _proposal(path)
    for key in ("observations", "rejected"):
        proposal["conflict"][key][-1]["source_id"] = "paper"
    report = apply([proposal], out_dir=tmp_path / "out", root=tmp_path)
    assert report["applied"] == [] and "no sentence of its text" in report["refused"][0]["reason"]


def test_class_words_follow_kind_tokens_and_the_repository():
    from tools.conflict_backfill import _aliases, _attribute
    iprox = {"id": "iprox-record", "kind": "iprox-project-record", "location": "https://www.iprox.cn/page/project.html"}
    assert "pride" not in _aliases(iprox) and "iprox" in _aliases(iprox) and "project.html" not in _aliases(iprox)
    assert _attribute({"iprox-record": iprox, "raw": {"id": "raw", "kind": "raw-file"}}, "iprox-record", "32",
                      ["PRIDE lists 32 runs."]) is None
    assert "parameter file" not in _aliases({"id": "a", "kind": "research-article"})
    assert "raw header" in _aliases({"id": "r", "kind": "raw-file", "location": "method in the deposited RAW files"})
    assert _aliases({"id": "runs", "kind": "repository", "location": "evidence/files.json"}) == {"files.json"}
    assert _aliases({"id": "r", "kind": "repository", "location": "https://x/projects/PXD1/files"}) == set()
    assert _aliases({"id": "r", "kind": "repository", "location": "https://x/projects/PXD1/files?page=1"}) == set()
    assert "record" not in _aliases({"id": "d", "kind": "deposited search result (PRIDE-generated mzTab)"})
    assert "record" not in _aliases({"id": "d", "kind": "deposited-file"})
    assert "record" in _aliases({"id": "sub", "kind": "deposit", "location": "evidence/sub.json"})
    assert {"mzid", "mzidentml"} <= _aliases({"id": "m", "kind": "search-output", "location": "ftp://x/a.mzid.gz"})
    assert "pepxml" in _aliases({"id": "p", "kind": "search-output", "location": "ftp://x/SPLib1_01.pepxml (TPP)"})


def test_attribution_by_file_name_and_not_to_a_file_list(tmp_path):
    manifest = _manifest()
    manifest["sources"] += [{"id": "dia-log", "kind": "search-output", "location": "ftp://x/report.log.txt"},
                            {"id": "pride-files", "kind": "repository", "location": "https://x/files (files.json)"}]
    manifest["claims"][1]["evidence"] = "The raw header names Q Exactive HF-X; report.log.txt names Q Exactive HF."
    path = _write(tmp_path, manifest)
    proposal = _proposal(path)
    for key in ("observations", "rejected"):
        proposal["conflict"][key][-1]["source_id"] = "dia-log"
    report = apply([proposal], out_dir=tmp_path / "out", root=tmp_path)
    assert report["applied"][0]["attributed"] == {"dia-log": "report.log.txt"}
    # 'the record' names a repository record, never a file list: with the file list as the only repository-kind
    # source, nothing else claims the word, so only the file-list rule refuses it
    manifest["sources"][0]["kind"] = "other"
    manifest["claims"][1]["evidence"] = "The raw header names Q Exactive HF-X; the record lists Q Exactive HF."
    path = _write(tmp_path, manifest, name="PXD000002")
    proposal = _proposal(path)
    for key in ("observations", "rejected"):
        proposal["conflict"][key][-1]["source_id"] = "pride-files"
    report = apply([proposal], out_dir=tmp_path / "out", root=tmp_path)
    assert report["applied"] == [] and "no sentence of its text" in report["refused"][0]["reason"]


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
        "applied": 1, "refused": 0, "no_conflict": 1, "manifests_written": 1, "unresolved": 0}
    assert (tmp_path / "out" / "datasets" / "PXD000001" / "PXD000001.evidence.json").exists()


def test_sdrf_tools_dispatches_with_help(monkeypatch, capsys):
    from tools.cli import main

    monkeypatch.setattr(sys, "argv", ["tools", "conflict-backfill", "--help"])
    with pytest.raises(SystemExit) as exit_info:
        main()
    assert exit_info.value.code == 0
    assert "candidates" in capsys.readouterr().out


def test_crlf_and_bom_are_kept(tmp_path):
    path = _write(tmp_path)
    raw = b"\xef\xbb\xbf" + path.read_bytes().replace(b"\n", b"\r\n")
    path.write_bytes(raw)
    apply([_proposal(path)], in_place=True, root=tmp_path)
    written = path.read_bytes()
    assert written.startswith(b"\xef\xbb\xbf") and written.endswith(b"}\r\n")
    assert b"\n" not in written.replace(b"\r\n", b"")
    original_lines = raw.split(b"\r\n")
    new_lines = written.split(b"\r\n")
    assert len(new_lines) > len(original_lines) and new_lines[:20] == original_lines[:20]


def test_one_manifest_under_two_path_spellings_keeps_both_conflicts(tmp_path, monkeypatch):
    manifest = _manifest()
    manifest["sources"].append({"id": "supplement", "kind": "supplementary", "location": "Table S1"})
    path = _write(tmp_path, manifest)
    monkeypatch.chdir(tmp_path)
    relative = "datasets/PXD000001/PXD000001.evidence.json"
    age = {"manifest": relative, "claim_index": 2, "location": "characteristics[age] rows 1-4",
           "decision": "conflict", "conflict": {
               "observations": [{"source_id": "supplement", "value": "cohort ages"},
                                {"source_id": "paper", "value": "the paper text"}],
               "chosen": "not available", "rule": "sample", "status": "unresolved"}}
    report = apply([_proposal(path), age], out_dir="out")
    written = json.loads((tmp_path / "out" / relative).read_text(encoding="utf-8"))
    assert [i for i, c in enumerate(written["claims"]) if "conflict" in c] == [1, 2], report["refused"]


def test_problems_with_one_manifest_do_not_abort_the_batch(tmp_path):
    good = _write(tmp_path)
    broken = tmp_path / "datasets" / "PXD000002" / "PXD000002.evidence.json"
    broken.parent.mkdir(parents=True)
    broken.write_text("{not json", encoding="utf-8")
    outside = tmp_path.parent / "elsewhere.evidence.json"
    proposals = [_proposal(broken), _proposal(outside), _proposal(good), {"manifest": "x.json", "decision": "none"}]
    report = apply(proposals, out_dir=tmp_path / "out", root=tmp_path)
    reasons = sorted(r["reason"].split(":")[0] for r in report["refused"])
    assert len(report["applied"]) == 1 and len(reasons) == 3
    assert any("not under the root" in r["reason"] for r in report["refused"])
    assert any("cannot read" in r["reason"] for r in report["refused"])
    assert any("*.evidence.json" in r["reason"] for r in report["refused"])


def test_candidates_skip_unreadable_files_and_negated_words(tmp_path):
    manifest = _manifest()
    manifest["claims"][0]["evidence"] = "PRIDE and the paper show no conflict."
    _write(tmp_path, manifest)
    broken = tmp_path / "datasets" / "PXD000002" / "PXD000002.evidence.json"
    broken.parent.mkdir(parents=True)
    broken.write_text("{not json", encoding="utf-8")
    warnings: list[str] = []
    assert [i["claim_index"] for i in candidates([tmp_path], warnings)] == [1, 2]
    assert len(warnings) == 1 and "PXD000002" in warnings[0]


def test_cli_refuses_a_proposal_that_is_not_an_object(tmp_path, capsys):
    proposals = tmp_path / "p.jsonl"
    proposals.write_text("[1, 2]\n", encoding="utf-8")
    assert run_cli(["apply", str(proposals), "--out-dir", str(tmp_path / "out")]) == 2
    assert "must be a JSON object" in capsys.readouterr().err


@pytest.mark.parametrize("needle,haystack,found", [
    ("10 Da", "0.10 Da", False), ("10", "10.5 ppm", False), ("10", "1,10", False), ("20 ppm", "shows 20 ppm.", True),
    ("Q Exactive HF", "lists Q Exactive HF, not", True), ("HF", "the HFX", False),
])
def test_token_respects_word_and_number_boundaries(needle, haystack, found):
    from tools.conflict_backfill import _token

    assert _token(needle, haystack) is found


def test_a_decimal_does_not_ground_a_different_number(tmp_path):
    manifest = _manifest()
    manifest["claims"][1]["evidence"] = "The raw header names Q Exactive HF-X; PRIDE contradicts it (tolerance 0.10 Da)."
    path = _write(tmp_path, manifest)
    proposal = _proposal(path)
    proposal["conflict"]["observations"][1]["value"] = "10 Da"
    proposal["conflict"]["rejected"][0]["value"] = "10 Da"
    report = apply([proposal], out_dir=tmp_path / "out", root=tmp_path)
    assert report["applied"] == [] and "not a whole token" in report["refused"][0]["reason"]


@pytest.mark.parametrize("sources", [None, "x", [None, {"id": ["unhashable"]}, {"id": "raw"}]])
def test_malformed_sources_are_refusals_not_crashes(tmp_path, sources):
    manifest = _manifest()
    manifest["sources"] = sources
    bad = _write(tmp_path, manifest, name="PXD000002")
    good = _write(tmp_path)
    assert candidates([tmp_path])  # does not raise
    report = apply([_proposal(bad), _proposal(good)], out_dir=tmp_path / "out", root=tmp_path, allow_invalid=True)
    assert len(report["applied"]) == 1 and report["applied"][0]["manifest"].endswith("PXD000001.evidence.json")
    assert "not in sources[].id" in report["refused"][0]["reason"]


@pytest.mark.parametrize("change,reason", [
    (lambda c: c.update(rejected=[{"source_id": "raw", "value": "Q Exactive HF-X"},
                                  {"source_id": "pride", "value": "Q Exactive HF"}]), "every observation is rejected"),
    (lambda c: c.update(rule="newest-wins"), "is not one of"),
    (lambda c: c["observations"][1].update(value="q exactive  hf-x"), "do not disagree"),
])
def test_structurally_wrong_conflicts_are_refused(tmp_path, change, reason):
    path = _write(tmp_path)
    proposal = _proposal(path)
    change(proposal["conflict"])
    report = apply([proposal], out_dir=tmp_path / "out", root=tmp_path)
    assert report["applied"] == [] and reason in report["refused"][0]["reason"], report["refused"]


def test_the_kept_source_must_already_support_the_claim(tmp_path):
    """Swapping the roles (keeping PRIDE, rejecting the raw header) is refused: PRIDE does not support the value."""
    path = _write(tmp_path)
    proposal = _proposal(path, rejected=[{"source_id": "raw", "value": "Q Exactive HF-X"}])
    report = apply([proposal], out_dir=tmp_path / "out", root=tmp_path)
    assert "must come from a source the claim already cites" in report["refused"][0]["reason"]


def test_a_shorter_name_is_not_grounded_by_a_hyphenated_longer_one(tmp_path):
    manifest = _manifest()
    manifest["claims"][1]["evidence"] = "The raw header names Q Exactive HF-X; PRIDE contradicts it."
    path = _write(tmp_path, manifest)
    report = apply([_proposal(path)], out_dir=tmp_path / "out", root=tmp_path)
    assert report["applied"] == [] and "not a whole token" in report["refused"][0]["reason"]


def test_malformed_claims_are_refusals(tmp_path):
    manifest = _manifest()
    manifest["claims"][1]["scope"] = {"basis": "direct"}  # no column
    path = _write(tmp_path, manifest)
    warnings: list[str] = []
    candidates([path], warnings)
    assert any("malformed claim" in w for w in warnings)
    report = apply([_proposal(path)], out_dir=tmp_path / "out", root=tmp_path, allow_invalid=True)
    assert report["applied"] == [] and "malformed claim" in report["refused"][0]["reason"]


def test_out_dir_may_not_be_the_root(tmp_path):
    with pytest.raises(BackfillError, match="overwrites the originals"):
        apply([], out_dir=tmp_path, root=tmp_path)


def test_an_ascii_file_stays_ascii(tmp_path):
    manifest = _manifest()
    path = tmp_path / "datasets" / "PXD000001" / "PXD000001.evidence.json"
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps(manifest, indent=2, ensure_ascii=True) + "\n", encoding="utf-8")
    proposal = _proposal(path, note="tolerance 5 \u00b5m")
    apply([proposal], in_place=True, root=tmp_path)
    assert path.read_bytes().isascii() and "\\u00b5" in path.read_text(encoding="utf-8")


@pytest.mark.parametrize("needle,haystack,found", [
    ("20 °C", "PRIDE contradicts it with -20 °C", False), ("5 ppm", "a tolerance of 1e+5 ppm", False),
    ("20 °C", "the paper gives 20 °C.", True), ("-20 °C", "PRIDE gives -20 °C", True),
])
def test_token_keeps_signs_and_exponents(needle, haystack, found):
    from tools.conflict_backfill import _token

    assert _token(needle, haystack) is found


def test_locator_keys_do_not_ground_a_value(tmp_path):
    manifest = _manifest()
    manifest["sources"].append({"id": "hdrdump", "kind": "raw-file", "location": "dump.txt"})
    manifest["claims"][1]["locators"] = {"raw": "scan header line 3", "hdrdump": "instruments"}
    manifest["claims"][1]["source_ids"] = ["raw", "hdrdump"]
    path = _write(tmp_path, manifest)
    proposal = _proposal(path)
    proposal["conflict"]["observations"][1]["value"] = "hdrdump"
    proposal["conflict"]["rejected"][0]["value"] = "hdrdump"
    report = apply([proposal], out_dir=tmp_path / "out", root=tmp_path)
    assert "not a whole token" in report["refused"][0]["reason"]


def test_mixed_line_endings_need_allow_reformat(tmp_path):
    path = _write(tmp_path)
    raw = path.read_bytes()
    first, _, rest = raw.partition(b"\n")
    path.write_bytes(first + b"\r\n" + rest)  # one CRLF, the rest LF
    report = apply([_proposal(path)], out_dir=tmp_path / "out", root=tmp_path)
    assert "mixed line endings" in report["refused"][0]["reason"]
    report = apply([_proposal(path)], out_dir=tmp_path / "out", root=tmp_path, allow_reformat=True)
    assert len(report["applied"]) == 1


def test_an_invalid_path_is_a_refusal(tmp_path):
    good = _write(tmp_path)
    bad = _proposal(good)
    bad["manifest"] = str(tmp_path / "bad\x00.evidence.json")
    report = apply([bad, _proposal(good)], out_dir=tmp_path / "out", root=tmp_path)
    assert len(report["applied"]) == 1 and "invalid manifest path" in report["refused"][0]["reason"]


def test_a_claim_changed_since_the_worklist_is_refused(tmp_path):
    path = _write(tmp_path)
    [item, _] = candidates([path])
    proposal = {**_proposal(path), "claim_sha256": item["claim_sha256"]}
    manifest = json.loads(path.read_text(encoding="utf-8"))
    manifest["claims"][1]["evidence"] += " PRIDE has since been corrected; no conflict remains."
    path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    report = apply([proposal], out_dir=tmp_path / "out", root=tmp_path)
    assert "claim changed since the worklist" in report["refused"][0]["reason"]


def test_undecodable_proposals_file_exits_2(tmp_path, capsys):
    proposals = tmp_path / "p.jsonl"
    proposals.write_bytes(b"\xff\xfe not utf-8\n")
    assert run_cli(["apply", str(proposals), "--out-dir", str(tmp_path / "out")]) == 2
    assert "cannot read" in capsys.readouterr().err


def test_in_place_refuses_a_file_changed_during_the_batch(tmp_path, monkeypatch):
    from tools import conflict_backfill

    path = _write(tmp_path)
    real_warnings = conflict_backfill.manifest_warnings

    def warnings_while_someone_saves(manifest):
        path.write_text(path.read_text(encoding="utf-8") + " ", encoding="utf-8")  # another editor saves
        return real_warnings(manifest)

    monkeypatch.setattr(conflict_backfill, "manifest_warnings", warnings_while_someone_saves)
    report = apply([_proposal(path)], in_place=True, root=tmp_path)
    assert report["applied"] == [] and "changed while the batch ran" in report["refused"][0]["reason"]


def test_out_dir_writes_stay_inside_out_dir(tmp_path):
    path = _write(tmp_path)
    out = tmp_path / "out"
    (out / "datasets").mkdir(parents=True)
    (out / "datasets" / "PXD000001").symlink_to(path.parent)  # a linked directory back to the originals
    original = path.read_bytes()
    report = apply([_proposal(path)], out_dir=out, root=tmp_path)
    assert "outside --out-dir" in report["refused"][0]["reason"] and path.read_bytes() == original


def test_unresolved_entries_are_listed_even_without_a_warning(tmp_path, capsys):
    manifest = _manifest()
    manifest["limitations"].append("comment[instrument]: raw header and PRIDE disagree")  # flags the column
    path = _write(tmp_path, manifest)
    proposal = _proposal(path, status="unresolved")
    del proposal["conflict"]["rejected"]
    proposals = tmp_path / "p.jsonl"
    proposals.write_text(json.dumps(proposal) + "\n", encoding="utf-8")
    assert run_cli(["apply", str(proposals), "--out-dir", str(tmp_path / "out"), "--root", str(tmp_path)]) == 0
    captured = capsys.readouterr()
    assert json.loads(captured.out.splitlines()[0])["unresolved"] == 1
    assert "unresolved: " in captured.err and "warning:" not in captured.err
