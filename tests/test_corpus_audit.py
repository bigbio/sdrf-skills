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
        "assay name\tcomment[data file]\tfactor value[treatment]\t"
        "comment[sdrf template]\tcomment[sdrf template]"
    )
    rows = []
    for i in range(n_sources):
        rows.append(
            f"source{i+1}\tHomo sapiens\t{biolrep}\tr{i+1}\tr{i+1}.raw\tctrl\t"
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
