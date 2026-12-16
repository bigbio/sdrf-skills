"""Tests for tools.corpus_audit — campaign / BigBio triage."""

from __future__ import annotations

from pathlib import Path

from tools.corpus_audit import (
    ACT_ANNOTATE,
    ACT_DELETE_SANDBOX,
    ACT_FIX,
    ACT_INSPECT,
    ACT_KEEP,
    ACT_PROMOTE,
    audit_corpus,
    cheap_sdrf_findings,
    load_accessions,
)


def _write_sdrf(path: Path, *, biolrep: str = "1", n_sources: int = 1) -> None:
    header = (
        "source name\tcharacteristics[organism]\tcharacteristics[biological replicate]\t"
        "characteristics[treatment]\tassay name\tcomment[data file]\tfactor value[treatment]\t"
        "comment[sdrf template]\tcomment[sdrf template]"
    )
    rows = []
    for i in range(n_sources):
        rows.append(
            f"source{i+1}\tHomo sapiens\t{biolrep}\tctrl\tr{i+1}\tr{i+1}.raw\tctrl\t"
            "NT=ms-proteomics;VV=v1.1.0\tNT=human;VV=v1.1.0"
        )
    path.write_text(header + "\n" + "\n".join(rows) + "\n")


def test_load_accessions(tmp_path: Path):
    p = tmp_path / "acc.txt"
    p.write_text("PXD000001\n# comment\nPXD000002\nbogus\n")
    assert load_accessions(p) == ["PXD000001", "PXD000002"]


def test_inventory_and_actions(tmp_path: Path):
    root = tmp_path / "bigbio"
    (root / "datasets" / "PXD000001").mkdir(parents=True)
    _write_sdrf(root / "datasets" / "PXD000001" / "PXD000001.sdrf.tsv", n_sources=1)

    (root / "sandbox" / "PXD000002").mkdir(parents=True)
    (root / "sandbox" / "PXD000002" / "BLOCKED.md").write_text("# blocked\n")

    (root / "sandbox" / "PXD000003").mkdir(parents=True)
    _write_sdrf(root / "sandbox" / "PXD000003" / "PXD000003.sdrf.tsv", n_sources=1)

    # datasets + leftover sandbox
    (root / "sandbox" / "PXD000001").mkdir(parents=True)
    (root / "sandbox" / "PXD000001" / "BLOCKED.md").write_text("# old\n")

    local = tmp_path / "annotations"
    local.mkdir()
    (local / "PXD000004.BLOCKED.md").write_text("blocked locally\n")

    report = audit_corpus(
        root,
        ["PXD000001", "PXD000002", "PXD000003", "PXD000004", "PXD000005"],
        local_annotations=local,
    )
    by = {r.accession: r for r in report.records}

    assert by["PXD000001"].action == ACT_DELETE_SANDBOX
    assert by["PXD000001"].in_datasets and by["PXD000001"].in_sandbox

    assert by["PXD000002"].action == ACT_DELETE_SANDBOX
    assert by["PXD000002"].sandbox_kind == "blocked"

    assert by["PXD000003"].action == ACT_PROMOTE
    assert by["PXD000003"].sandbox_kind == "draft"

    assert by["PXD000005"].action == ACT_ANNOTATE
    assert "missing" in by["PXD000005"].classes


def test_biolrep_all_ones_is_advisory(tmp_path: Path):
    path = tmp_path / "x.sdrf.tsv"
    _write_sdrf(path, biolrep="1", n_sources=4)
    findings = cheap_sdrf_findings(path)
    by = {f.code: f for f in findings}
    assert "biolrep_all_ones" in by
    assert by["biolrep_all_ones"].severity == "info"


def test_biolrep_all_ones_does_not_force_fix(tmp_path: Path):
    """Sandbox draft with only biolrep_all_ones should promote, not fix."""
    root = tmp_path / "bigbio"
    (root / "sandbox" / "PXD000020").mkdir(parents=True)
    _write_sdrf(root / "sandbox" / "PXD000020" / "PXD000020.sdrf.tsv", n_sources=4)
    report = audit_corpus(root, ["PXD000020"])
    rec = report.records[0]
    assert any(f.code == "biolrep_all_ones" for f in rec.findings)
    assert rec.action == ACT_PROMOTE


def test_keep_clean_datasets(tmp_path: Path):
    root = tmp_path / "bigbio"
    (root / "datasets" / "PXD000010").mkdir(parents=True)
    _write_sdrf(root / "datasets" / "PXD000010" / "PXD000010.sdrf.tsv", n_sources=1)
    report = audit_corpus(root, ["PXD000010"])
    assert report.records[0].action == ACT_KEEP


def test_sandbox_notes_return_criteria_blocks_promote(tmp_path: Path):
    """Showcase: clean draft + unmet notes.md return criteria → inspect, not promote."""
    root = tmp_path / "bigbio"
    sand = root / "sandbox" / "PXD000030"
    sand.mkdir(parents=True)
    _write_sdrf(sand / "PXD000030.sdrf.tsv", n_sources=1)
    (sand / "notes.md").write_text(
        "# sandbox\n\n## Return criteria\n\n- disease ontology unresolved\n"
    )
    report = audit_corpus(root, ["PXD000030"])
    rec = report.records[0]
    assert any(f.code == "sandbox_return_criteria" for f in rec.findings)
    assert rec.action == ACT_INSPECT


def test_non_integer_fraction_is_major(tmp_path: Path):
    path = tmp_path / "x.sdrf.tsv"
    header = (
        "source name\tcharacteristics[organism]\tassay name\tcomment[data file]\t"
        "comment[fraction identifier]\tfactor value[treatment]"
    )
    rows = [
        "s1\tHomo sapiens\tr1\ta.raw\t-45\tctrl",
        "s2\tHomo sapiens\tr2\tb.raw\t-65\ttreat",
    ]
    path.write_text(header + "\n" + "\n".join(rows) + "\n")
    findings = cheap_sdrf_findings(path)
    by = {f.code: f for f in findings}
    assert "non_integer_fraction" in by
    assert by["non_integer_fraction"].severity == "major"


def test_non_integer_fraction_forces_fix(tmp_path: Path):
    root = tmp_path / "bigbio"
    sand = root / "sandbox" / "PXD000031"
    sand.mkdir(parents=True)
    header = (
        "source name\tcharacteristics[organism]\tassay name\tcomment[data file]\t"
        "comment[fraction identifier]\tfactor value[treatment]\t"
        "comment[sdrf template]\tcomment[sdrf template]"
    )
    row = "s1\tHomo sapiens\tr1\ta.raw\tFAIMS\tctrl\tNT=ms;VV=v1\tNT=human;VV=v1"
    (sand / "PXD000031.sdrf.tsv").write_text(header + "\n" + row + "\n")
    report = audit_corpus(root, ["PXD000031"])
    rec = report.records[0]
    assert any(f.code == "non_integer_fraction" for f in rec.findings)
    assert rec.action == ACT_FIX


def test_uppercase_column_name_severity(tmp_path: Path):
    """Miscased standard term -> major; custom column keeping an acronym -> minor."""
    path = tmp_path / "x.sdrf.tsv"
    path.write_text(
        "source name\tcomment[data file]\tcharacteristics[Organism]\tfactor value[TMT set]\n"
        "s1\ta.raw\tHomo sapiens\t1\n"
    )
    by = {f.code: f for f in cheap_sdrf_findings(path)}
    assert by["uppercase_column_name"].severity == "major"
    assert "characteristics[Organism]" in by["uppercase_column_name"].summary

    path.write_text(
        "source name\tcomment[data file]\tcharacteristics[CSF volume]\tfactor value[CSF volume]\n"
        "s1\ta.raw\t1st mL\t1st mL\n"
    )
    by = {f.code: f for f in cheap_sdrf_findings(path)}
    assert by["uppercase_column_name"].severity == "minor"


def test_techrep_varies_within_file_and_duplicate_coordinate(tmp_path: Path):
    """iTRAQ run: channels of one file must share technical replicate; a repeated
    reference channel across runs must not reuse the same row coordinate."""
    path = tmp_path / "x.sdrf.tsv"
    header = ("source name\tcharacteristics[biological replicate]\tcomment[technical replicate]\t"
              "comment[data file]\tcomment[fraction identifier]\tcomment[label]")
    rows = [
        "ref\t1\t1\texp1_F1.raw\t1\tiTRAQ114",
        "s1\t1\t2\texp1_F1.raw\t1\tiTRAQ115",   # techrep differs inside one file
        "ref\t1\t1\texp2_F1.raw\t1\tiTRAQ114",   # same coordinate as row 1
    ]
    path.write_text(header + "\n" + "\n".join(rows) + "\n")
    codes = {f.code: f.severity for f in cheap_sdrf_findings(path)}
    assert codes["techrep_varies_within_file"] == "major"
    assert codes["duplicate_row_coordinate"] == "major"


def test_clean_multiplex_has_no_coordinate_findings(tmp_path: Path):
    path = tmp_path / "x.sdrf.tsv"
    header = ("source name\tcharacteristics[biological replicate]\tcharacteristics[treatment]\t"
              "comment[technical replicate]\tcomment[data file]\tcomment[fraction identifier]\t"
              "comment[label]\tcomment[sample preparation batch]\tfactor value[treatment]")
    rows = [
        "ref_exp1\tpooled\tref\t1\texp1_F1.raw\t1\tiTRAQ114\tplex1\tref",
        "s1\t1\ta\t1\texp1_F1.raw\t1\tiTRAQ115\tplex1\ta",
        "ref_exp2\tpooled\tref\t1\texp2_F1.raw\t1\tiTRAQ114\tplex2\tref",
        "s1\t1\ta\t1\texp2_F1.raw\t1\tiTRAQ116\tplex2\ta",
    ]
    path.write_text(header + "\n" + "\n".join(rows) + "\n")
    by = {f.code: f for f in cheap_sdrf_findings(path)}
    assert not by.keys() & {"techrep_varies_within_file", "duplicate_row_coordinate",
                            "uppercase_column_name", "multiplex_without_prep_batch",
                            "factor_without_matching_column"}
    # Structure-valid split bridge names are still surfaced for human check.
    assert by["possible_split_reference_sources"].severity == "minor"


def test_timo_review_heuristics(tmp_path: Path):
    """Cheap findings for recurring BigBio P2 themes from human review."""
    path = tmp_path / "x.sdrf.tsv"

    # Depletion varies without a matching factor / experiment factor.
    path.write_text(
        "source name\tcomment[data file]\tcharacteristics[depletion]\t"
        "characteristics[spiked compound]\tcomment[fraction identifier]\t"
        "comment[fractionation method]\tfactor value[spiked compound]\n"
        "a\ta_F1.raw\tdepletion\tneat\t1\tnot available\tneat\n"
        "a\ta_F2.raw\tdepletion\tneat\t2\tnot available\tneat\n"
        "b\tb.raw\tno depletion\tneat\t1\tnot available\tneat\n"
    )
    by = {f.code: f.severity for f in cheap_sdrf_findings(path)}
    assert by["characteristic_varies_without_factor"] == "major"
    assert by["fractionation_unspecified"] == "major"

    # Biolrep collapsed within a factor group (two individuals both = 1).
    path.write_text(
        "source name\tcomment[data file]\tcharacteristics[biological replicate]\t"
        "characteristics[organism part]\tfactor value[organism part]\n"
        "ST3\ta.raw\t1\tdental plaque\tdental plaque\n"
        "ST5\tb.raw\t1\tdental plaque\tdental plaque\n"
        "ST3\tc.raw\t1\tpetrous bone\tpetrous bone\n"
        "ST5\td.raw\t1\tpetrous bone\tpetrous bone\n"
    )
    by = {f.code: f.severity for f in cheap_sdrf_findings(path)}
    assert by["biolrep_collapsed_within_factor"] == "major"

    # MS + MSMS spectra of one spot numbered as tech reps.
    path.write_text(
        "source name\tcomment[data file]\tcomment[technical replicate]\n"
        "spot1\tspot1_MS_1.t2d\t1\n"
        "spot1\tspot1_MSMS_2088_2.t2d\t2\n"
    )
    by = {f.code: f.severity for f in cheap_sdrf_findings(path)}
    assert by["ms_msms_as_techreps"] == "major"

    # FLAG IP hint without enrichment column.
    path.write_text(
        "source name\tcomment[data file]\tcharacteristics[genotype]\tfactor value[genotype]\n"
        "cbx\ta.raw\tCBX6-3xFLAG\tCBX6-3xFLAG\n"
        "ctrl\tb.raw\tempty vector\tempty vector\n"
    )
    by = {f.code: f.severity for f in cheap_sdrf_findings(path)}
    assert by["enrichment_hint_unannotated"] == "major"

    # Matching factor (or experiment) clears the depletion finding.
    path.write_text(
        "source name\tcomment[data file]\tcharacteristics[depletion]\t"
        "factor value[depletion]\n"
        "a\ta.raw\tdepletion\tMARS Hu-14\n"
        "b\tb.raw\tno depletion\tno depletion\n"
    )
    codes = {f.code for f in cheap_sdrf_findings(path)}
    assert "characteristic_varies_without_factor" not in codes

    # Fractionation placeholder on one assay still flags when another assay is set.
    path.write_text(
        "source name\tcomment[data file]\tcomment[fraction identifier]\t"
        "comment[fractionation method]\tcharacteristics[sample material]\t"
        "factor value[sample material]\n"
        "gel\tg_F1.raw\t1\tNT=SDS PAGE;AC=PRIDE:0000568\tgel\tgel\n"
        "gel\tg_F2.raw\t2\tNT=SDS PAGE;AC=PRIDE:0000568\tgel\tgel\n"
        "rcg\tr_F4.raw\t4\tnot available\trcg\trcg\n"
        "rcg\tr_F5.raw\t5\tnot available\trcg\trcg\n"
    )
    by = {f.code: f.severity for f in cheap_sdrf_findings(path)}
    assert by["fractionation_unspecified"] == "major"

    # iTRAQ aliquot-like C1/C2 sources under one factor.
    path.write_text(
        "source name\tcomment[data file]\tcomment[label]\t"
        "comment[technical replicate]\tcharacteristics[condition]\tfactor value[condition]\n"
        "C1\ta.raw\tiTRAQ114\t1\tctrl\tctrl\n"
        "C2\ta.raw\tiTRAQ115\t1\tctrl\tctrl\n"
        "T1\tb.raw\tiTRAQ114\t1\ttreat\ttreat\n"
        "T2\tb.raw\tiTRAQ115\t1\ttreat\ttreat\n"
    )
    by = {f.code: f.severity for f in cheap_sdrf_findings(path)}
    assert by["possible_aliquot_split_sources"] == "minor"


def test_review_pilot1_heuristics(tmp_path: Path):
    """Cheap findings from Nordic review_pilot1 repairs."""
    path = tmp_path / "x.sdrf.tsv"

    # treatment status without clinical-metadata template.
    path.write_text(
        "source name\tcomment[data file]\tcharacteristics[treatment status]\t"
        "factor value[treatment status]\tcomment[sdrf template]\tcomment[sdrf template]\n"
        "p1\ta.raw\tpre-treatment\tpre-treatment\tNT=ms-proteomics;VV=v1\tNT=human;VV=v1\n"
        "p2\tb.raw\tpre-treatment\tpre-treatment\tNT=ms-proteomics;VV=v1\tNT=human;VV=v1\n"
    )
    by = {f.code: f.severity for f in cheap_sdrf_findings(path)}
    assert by["clinical_columns_without_template"] == "major"

    # gleason without oncology-metadata.
    path.write_text(
        "source name\tcomment[data file]\tcharacteristics[gleason score]\t"
        "comment[sdrf template]\tcomment[sdrf template]\tcomment[sdrf template]\n"
        "p1\ta.raw\t3+4\tNT=ms-proteomics;VV=v1\tNT=human;VV=v1\tNT=clinical-metadata;VV=v1\n"
    )
    by = {f.code: f.severity for f in cheap_sdrf_findings(path)}
    assert by["oncology_columns_without_template"] == "major"
    assert "clinical_columns_without_template" not in by

    # factor without mirroring characteristics/comment.
    path.write_text(
        "source name\tcomment[data file]\tfactor value[digestion time]\n"
        "s1\ta.raw\t30 min\n"
        "s2\tb.raw\tovernight\n"
    )
    by = {f.code: f.severity for f in cheap_sdrf_findings(path)}
    assert by["factor_without_matching_column"] == "major"

    # EV spike without cellular component.
    path.write_text(
        "source name\tcomment[data file]\tcharacteristics[spiked compound]\t"
        "factor value[spiked compound]\n"
        "u1\ta.raw\tCT=extracellular vesicles;QY=1e9\tCT=extracellular vesicles;QY=1e9\n"
        "u2\tb.raw\tnot applicable\tnot applicable\n"
    )
    by = {f.code: f.severity for f in cheap_sdrf_findings(path)}
    assert by["ev_without_cellular_component"] == "major"

    # Matching cellular component clears the EV finding.
    path.write_text(
        "source name\tcomment[data file]\tcharacteristics[spiked compound]\t"
        "characteristics[cellular component]\tfactor value[spiked compound]\n"
        "u1\ta.raw\tCT=extracellular vesicles;QY=1e9\textracellular vesicle\t"
        "CT=extracellular vesicles;QY=1e9\n"
    )
    codes = {f.code for f in cheap_sdrf_findings(path)}
    assert "ev_without_cellular_component" not in codes

def _git_repo_with_annotations(tmp_path: Path, monkeypatch) -> tuple[Path, Path]:
    import subprocess
    repo = tmp_path / "campaign"
    ann = repo / "annotations"
    ann.mkdir(parents=True)
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    state_dir = tmp_path / "gate"
    monkeypatch.setenv("SDRF_REVIEW_STATE_DIR", str(state_dir))
    return repo, ann


def _write_receipt(tmp_path: Path, rel: str, digest: str, verdict: str = "PASS") -> None:
    import json
    state_dir = tmp_path / "gate"
    state_dir.mkdir(exist_ok=True)
    (state_dir / "state.json").write_text(json.dumps({
        "schema_version": 1,
        "artifacts": {rel: {"receipt": {"artifact_sha256": digest, "reviewer": "r1",
                                        "report": {"verdict": verdict}}}},
        "session": {},
    }))


def test_local_sdrf_without_receipt_needs_review(tmp_path: Path, monkeypatch):
    from tools.corpus_audit import ACT_REVIEW
    repo, ann = _git_repo_with_annotations(tmp_path, monkeypatch)
    _write_sdrf(ann / "PXD000040.sdrf.tsv", n_sources=1)
    root = tmp_path / "bigbio"
    root.mkdir()
    rec = audit_corpus(root, ["PXD000040"], local_annotations=ann).records[0]
    assert any(f.code == "review_missing" for f in rec.findings)
    assert rec.action == ACT_REVIEW
    # opting out restores the old heuristic-only behaviour
    rec = audit_corpus(root, ["PXD000040"], local_annotations=ann, check_review=False).records[0]
    assert rec.action == ACT_PROMOTE


def test_local_sdrf_with_current_pass_receipt_promotes(tmp_path: Path, monkeypatch):
    from tools.review_gate import artifact_digest
    repo, ann = _git_repo_with_annotations(tmp_path, monkeypatch)
    sdrf = ann / "PXD000041.sdrf.tsv"
    _write_sdrf(sdrf, n_sources=1)
    _write_receipt(tmp_path, "annotations/PXD000041.sdrf.tsv", artifact_digest(sdrf))
    root = tmp_path / "bigbio"
    root.mkdir()
    rec = audit_corpus(root, ["PXD000041"], local_annotations=ann).records[0]
    assert any(f.code == "review_approved" for f in rec.findings)
    assert rec.action == ACT_PROMOTE


def test_local_sdrf_changed_after_review_or_failed(tmp_path: Path, monkeypatch):
    from tools.corpus_audit import ACT_REVIEW
    from tools.review_gate import artifact_digest
    repo, ann = _git_repo_with_annotations(tmp_path, monkeypatch)
    sdrf = ann / "PXD000042.sdrf.tsv"
    _write_sdrf(sdrf, n_sources=1)
    _write_receipt(tmp_path, "annotations/PXD000042.sdrf.tsv", "0" * 64)
    root = tmp_path / "bigbio"
    root.mkdir()
    rec = audit_corpus(root, ["PXD000042"], local_annotations=ann).records[0]
    assert {f.code for f in rec.findings} >= {"review_stale"}
    assert rec.action == ACT_REVIEW
    _write_receipt(tmp_path, "annotations/PXD000042.sdrf.tsv", artifact_digest(sdrf), verdict="FAIL")
    rec = audit_corpus(root, ["PXD000042"], local_annotations=ann).records[0]
    assert {f.code for f in rec.findings} >= {"review_failed"}
    assert rec.action == ACT_REVIEW


def test_content_defect_outranks_missing_review(tmp_path: Path, monkeypatch):
    repo, ann = _git_repo_with_annotations(tmp_path, monkeypatch)
    (ann / "PXD000043.sdrf.tsv").write_text(
        "source name\tcomment[data file]\tcharacteristics[Organism]\tfactor value[x]\n"
        "s1\ta.raw\tHomo sapiens\ta\ns2\tb.raw\tHomo sapiens\tb\n"
    )
    root = tmp_path / "bigbio"
    root.mkdir()
    rec = audit_corpus(root, ["PXD000043"], local_annotations=ann).records[0]
    assert rec.action == ACT_FIX
