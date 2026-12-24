"""Tests for tools.qc (`sdrf-tools qc`, metric qc/1) and the qc block of provenance entries."""

from __future__ import annotations

import json
import os
import stat
import subprocess
import sys
from pathlib import Path

import pytest

pytest.importorskip("sdrf_pipelines")

from tools import provenance, qc
from tools.json_schema import SCHEMAS, load_schema, schema_errors
from tools.provenance import ProvenanceInputError, append, record_errors, summarise
from tools.review_gate import artifact_digest

REPO = Path(__file__).resolve().parent.parent
MS = "proteomic profiling by mass spectrometry"
AGENT = {"kind": "agent", "name": "sdrf-annotate", "model": "unknown", "role": "producer"}
REVIEWER = {"kind": "agent", "name": "sdrf-adversarial-review", "model": "unknown", "role": "reviewer"}

# Two label-free runs of two human samples, with every column of the four classes filled.
FULL: dict[str, list[str]] = {
    "source name": ["s1", "s2"],
    "characteristics[organism]": ["Homo sapiens"] * 2,
    "characteristics[organism part]": ["liver"] * 2,
    "characteristics[disease]": ["normal", "hepatocellular carcinoma"],
    "characteristics[cell type]": ["hepatocyte"] * 2,
    "characteristics[age]": ["40Y", "50Y"],
    "characteristics[sex]": ["male", "female"],
    "characteristics[developmental stage]": ["adult"] * 2,
    "characteristics[ancestry category]": ["European"] * 2,
    "characteristics[individual]": ["P1", "P2"],
    "characteristics[biological replicate]": ["1", "1"],
    "assay name": ["run 1", "run 2"],
    "technology type": [MS, MS],
    "comment[technical replicate]": ["1", "1"],
    "comment[data file]": ["a.raw", "b.raw"],
    "comment[proteomics data acquisition method]": ["NT=Data-Dependent Acquisition;AC=PRIDE:0000627"] * 2,
    "comment[instrument]": ["NT=Q Exactive;AC=MS:1001911"] * 2,
    "comment[cleavage agent details]": ["NT=Trypsin;AC=MS:1001251"] * 2,
    "comment[label]": ["NT=label free sample;AC=MS:1002038"] * 2,
    "comment[fraction identifier]": ["1", "1"],
    "comment[dissociation method]": ["NT=HCD;AC=MS:1000422"] * 2,
    "comment[collision energy]": ["28 NCE"] * 2,
    "comment[ms2 mass analyzer]": ["NT=orbitrap;AC=MS:1000484"] * 2,
    "comment[precursor mass tolerance]": ["10 ppm"] * 2,
    "comment[fragment mass tolerance]": ["0.02 Da"] * 2,
    "comment[modification parameters]": ["NT=Carbamidomethyl;AC=UNIMOD:4;TA=C;MT=Fixed"] * 2,
    "factor value[disease]": ["normal", "hepatocellular carcinoma"],
}
TEMPLATES = ["ms-proteomics", "human"]


def write(tmp_path: Path, cols: dict[str, list[str]] | list[tuple[str, list[str]]], name: str = "PXD000001.sdrf.tsv",
          templates: list[str] | None = None) -> Path:
    items = list(cols.items()) if isinstance(cols, dict) else list(cols)
    n = len(items[0][1])
    for t in templates if templates is not None else ["NT=ms-proteomics;VV=v2.0.0", "NT=human;VV=v1.1.0"]:
        # comment columns go before factor values
        at = next((i for i, (h, _) in enumerate(items) if h.startswith("factor value")), len(items))
        items.insert(at, ("comment[sdrf template]", [t] * n))
    lines = ["\t".join(h for h, _ in items)] + ["\t".join(v[i] for _, v in items) for i in range(n)]
    path = tmp_path / name
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def changed(**changes: list[str]) -> dict[str, list[str]]:
    cols = dict(FULL)
    for key, value in changes.items():
        cols[key.replace("__", " ").replace("_C_", "[").replace("_E", "]")] = value
    return cols


def run(path: Path, **kwargs) -> dict:
    kwargs.setdefault("parse_sdrf", False)
    return qc.compute(path, **kwargs)


def value(report: dict, name: str):
    return report["metrics"][name]["value"]


def manifest(tmp_path: Path, sdrf: Path, claims: list[dict], sources: list[dict] | None = None, **extra) -> Path:
    doc = {"schema_version": 1, "artifact": sdrf.name, "dataset": "PXD000001",
           "sources": sources or [{"id": "paper", "kind": "publication", "location": "PMC1"},
                                  {"id": "ols", "kind": "ontology", "location": "OLS"}],
           "claims": claims, **extra}
    path = sdrf.with_name(sdrf.name.replace(".sdrf.tsv", ".evidence.json"))
    path.write_text(json.dumps(doc), encoding="utf-8")
    return path


def claim(location: str, sources=("paper",), **extra) -> dict:
    return {"location": location, "value": "x", "source_ids": list(sources), "evidence": "stated", **extra}


# ---------------------------------------------------------------------------
# The report
# ---------------------------------------------------------------------------

class TestReport:
    def test_full_file_scores_one_and_matches_the_schema(self, tmp_path):
        r = run(write(tmp_path, FULL))
        assert r["metric_version"] == "qc/1"
        assert r["templates"] == [{"name": "ms-proteomics", "version": "2.0.0"}, {"name": "human", "version": "1.1.0"}]
        assert r["artifact_sha256"] == artifact_digest(write(tmp_path, FULL))
        for name in ("completeness.acquisition", "completeness.phenotype", "reanalysis.identification",
                     "reanalysis.quantification", "ontology.valid"):
            assert value(r, name) == 1.0, name
        assert value(r, "validation") is True
        assert value(r, "design.checks") is True
        assert value(r, "reserved.not_available") == 0.0
        assert schema_errors(load_schema("qc-report"), r) == []
        assert list(r["metrics"]) == list(qc.METRIC_NAMES)

    def test_completeness_is_the_completeness_command_score(self, tmp_path):
        from tools.template_completeness import score_file
        path = write(tmp_path, changed(**{"characteristics[age]": ["", "50Y"]}))
        assert value(run(path), "completeness") == score_file(str(path)).metrics()["completeness"]

    def test_given_templates_override_the_declaration(self, tmp_path):
        r = run(write(tmp_path, FULL, templates=[]), templates=["ms-proteomics"])
        assert r["templates_source"] == "given"
        assert [t["name"] for t in r["templates"]] == ["ms-proteomics"]

    def test_unknown_template_is_an_error(self, tmp_path):
        with pytest.raises(qc.QCError):
            run(write(tmp_path, FULL), templates=["no-such-template"])

    def test_missing_file(self, tmp_path):
        with pytest.raises(qc.QCError, match="no such file"):
            run(tmp_path / "absent.sdrf.tsv")

    def test_deterministic(self, tmp_path):
        path = write(tmp_path, FULL)
        assert run(path) == run(path)


class TestCompletenessClasses:
    def test_acquisition_ignores_phenotype_gaps(self, tmp_path):
        r = run(write(tmp_path, changed(**{"characteristics[cell type]": ["not available"] * 2})))
        assert value(r, "completeness.acquisition") == 1.0
        assert value(r, "completeness.phenotype") < 1.0

    def test_missing_required_class_column_caps(self, tmp_path):
        cols = dict(FULL)
        del cols["comment[instrument]"]
        r = run(write(tmp_path, cols))
        acq = r["metrics"]["completeness.acquisition"]
        assert acq["capped"] is True and acq["value"] <= 0.5

    def test_optional_class_column_counts(self, tmp_path):
        cols = dict(FULL)
        del cols["comment[ms2 mass analyzer]"]  # optional in ms-proteomics 2.0.0
        r = run(write(tmp_path, cols))
        acq = r["metrics"]["completeness.acquisition"]
        assert 0.5 < acq["value"] < 1.0 and acq["capped"] is False

    def test_columns_outside_the_templates_are_listed(self, tmp_path):
        r = run(write(tmp_path, FULL))
        assert "characteristics[cell line]" in r["metrics"]["completeness.phenotype"]["not_in_templates"]
        assert "characteristics[ethnicity]" in r["metrics"]["completeness.phenotype"]["not_in_templates"]


class TestReanalysis:
    def test_one_missing_cell_fails_its_row(self, tmp_path):
        r = run(write(tmp_path, changed(**{"comment[precursor mass tolerance]": ["not available", "10 ppm"]})))
        ident = r["metrics"]["reanalysis.identification"]
        assert ident["value"] == 0.5 and ident["rows_complete"] == 1
        assert ident["rows_missing"] == {"comment[precursor mass tolerance]": 1}

    def test_not_applicable_counts_wrong_reserved_does_not(self, tmp_path):
        r = run(write(tmp_path, changed(**{"comment[modification parameters]": ["not applicable", "N/A"]})))
        assert r["metrics"]["reanalysis.identification"]["rows_missing"] == {"comment[modification parameters]": 1}

    def test_any_occurrence_of_a_repeated_column(self, tmp_path):
        items = list(FULL.items())
        items.insert(len(items) - 1, ("comment[modification parameters]", ["", "NT=Oxidation;AC=UNIMOD:35;TA=M;MT=Variable"]))
        r = run(write(tmp_path, items))
        assert value(r, "reanalysis.identification") == 1.0

    def test_quantification_needs_a_factor_value(self, tmp_path):
        cols = dict(FULL)
        del cols["factor value[disease]"]
        r = run(write(tmp_path, cols))
        assert value(r, "reanalysis.quantification") == 0.0
        assert r["metrics"]["reanalysis.quantification"]["rows_missing"] == {"factor value[*]": 2}
        assert value(r, "reanalysis.identification") == 1.0

    def test_classes_are_defined_once(self):
        assert set(qc.COLUMN_CLASSES) == {"acquisition", "phenotype", "identification", "quantification"}
        assert "comment[label]" in qc.COLUMN_CLASSES["identification"]
        assert "comment[label]" in qc.COLUMN_CLASSES["quantification"]


class TestValidation:
    def test_parse_sdrf_not_installed_is_not_run(self, tmp_path, monkeypatch):
        monkeypatch.setattr(qc.shutil, "which", lambda _: None)
        monkeypatch.setattr(qc.sys, "executable", str(tmp_path / "python"))
        r = run(write(tmp_path, FULL), parse_sdrf=True)
        v = r["metrics"]["validation"]
        assert v["parse_sdrf"]["status"] == "not run" and "not installed" in v["parse_sdrf"]["reason"]
        assert v["value"] is True  # decided by the validator that ran

    def test_no_parse_sdrf_flag(self, tmp_path):
        r = run(write(tmp_path, FULL), parse_sdrf=False)
        assert r["metrics"]["validation"]["parse_sdrf"]["status"] == "not run"

    def _fake(self, tmp_path, monkeypatch, output: str, code: int) -> Path:
        bindir = tmp_path / "bin"
        bindir.mkdir()
        exe = bindir / "parse_sdrf"
        exe.write_text(f"#!/bin/sh\necho \"$@\" > {tmp_path}/args\nprintf '%s\\n' {output}\nexit {code}\n")
        exe.chmod(exe.stat().st_mode | stat.S_IEXEC)
        monkeypatch.setenv("PATH", f"{bindir}{os.pathsep}{os.environ['PATH']}")
        return tmp_path / "args"

    @pytest.mark.skipif(sys.platform == "win32", reason="shell script stands in for parse_sdrf")
    def test_parse_sdrf_errors_are_counted(self, tmp_path, monkeypatch):
        args = self._fake(tmp_path, monkeypatch, "'ERROR: one' 'WARNING: two' 'WARNING: three'", 1)
        r = run(write(tmp_path, FULL), parse_sdrf=True)
        p = r["metrics"]["validation"]["parse_sdrf"]
        assert (p["status"], p["errors"], p["warnings"]) == ("fail", 1, 2)
        assert value(r, "validation") is False
        assert "--skip-ontology" in args.read_text() and "--template ms-proteomics --template human" in args.read_text()
        assert schema_errors(load_schema("qc-report"), r) == []

    @pytest.mark.skipif(sys.platform == "win32", reason="shell script stands in for parse_sdrf")
    def test_parse_sdrf_pass(self, tmp_path, monkeypatch):
        self._fake(tmp_path, monkeypatch, "'WARNING: fine'", 0)
        p = run(write(tmp_path, FULL), parse_sdrf=True)["metrics"]["validation"]["parse_sdrf"]
        assert (p["status"], p["errors"], p["warnings"]) == ("pass", 0, 1)

    def test_check_finds_a_unimod_swap(self, tmp_path):
        r = run(write(tmp_path, changed(**{"comment[modification parameters]": ["NT=Acetyl;AC=UNIMOD:21"] * 2})))
        assert r["metrics"]["validation"]["check"]["status"] == "fail"
        assert value(r, "validation") is False


class TestOntology:
    def test_structural_problems(self, tmp_path):
        r = run(write(tmp_path, changed(**{
            "comment[instrument]": ["Q Exactive", "NT=Q Exactive;AC=MS:1001911"],
            "comment[cleavage agent details]": ["NT=Trypsin;AC=UBERON:1001251"] * 2,
            "characteristics[organism part]": ["NT=liver;AC=UBERON:0002107"] * 2,
        })))
        o = r["metrics"]["ontology.valid"]
        assert o["mode"] == "structural"
        problems = "\n".join(o["problems"])
        assert "needs both NT= and AC=" in problems
        assert "UBERON:1001251 is not from" in problems
        assert "characteristics take the bare label" in problems
        assert o["problems_total"] == 3 and o["valid"] == o["checked"] - 3
        assert o["unchecked"] > 0  # bare labels: no accession in the file

    def test_unimod_label_mismatch(self, tmp_path):
        r = run(write(tmp_path, changed(**{"comment[modification parameters]": ["NT=Oxidation;AC=UNIMOD:34;TA=M"] * 2})))
        assert any("UNIMOD:34" in p for p in r["metrics"]["ontology.valid"]["problems"])

    def test_prefixes_from_terms_prose(self):
        assert qc._prefixes("MS, PRIDE (children of MS:1000044)", "dissociation method") >= {"MS", "PRIDE"}
        assert qc._prefixes("Unimod, PSI-MOD", "modification parameters") == {"UNIMOD", "MOD"}
        assert qc._prefixes("fixed: male, female", "sex") == set()
        assert qc._prefixes("pattern: {value} {unit}", "collision energy") == set()

    def test_ols_mode_uses_the_check_report(self, tmp_path, monkeypatch):
        from tools import hallucination

        def fake(path, verify_online=True, **_):
            assert verify_online is True
            report = hallucination.HallucinationReport(file_path=str(path))
            report.verified = [hallucination.VerifiedTerm(column="c", accession=f"MS:{n}", label="x", ontology="MS")
                               for n in (10, 11, 12)]
            report.hallucinated = [hallucination.HallucinatedTerm(column="c", accession="MS:2", label="y", rows=[1])]
            return report
        monkeypatch.setattr(hallucination, "detect_hallucinations", fake)
        r = run(write(tmp_path, FULL), ols=True)
        o = r["metrics"]["ontology.valid"]
        assert (o["mode"], o["checked"], o["valid"], o["value"]) == ("ols", 4, 3, 0.75)
        assert r["options"]["ols"] is True
        assert o["problems"] == ["c: MS:2 'y' not found"]
        assert r["metrics"]["validation"]["check"] == {"status": "fail", "errors": 1, "warnings": 0, "mode": "ols"}

    def test_a_crashing_check_is_recorded(self, tmp_path, monkeypatch):
        from tools import hallucination

        def boom(*_, **__):
            raise RuntimeError("boom")
        monkeypatch.setattr(hallucination, "detect_hallucinations", boom)
        r = run(write(tmp_path, FULL), ols=True)
        assert r["metrics"]["validation"]["check"]["status"] == "error"
        assert r["metrics"]["validation"]["value"] is None
        assert r["metrics"]["ontology.valid"]["value"] is None
        assert schema_errors(load_schema("qc-report"), r) == []


class TestDesign:
    def checks(self, report: dict) -> dict:
        return {c["name"]: c["passed"] for c in report["metrics"]["design.checks"]["checks"]}

    def test_duplicate_row_key(self, tmp_path):
        r = run(write(tmp_path, changed(**{"source name": ["s1", "s1"], "comment[data file]": ["a.raw", "a.raw"]})))
        c = self.checks(r)
        assert c["row_uniqueness"] is False and c["one_row_per_run_and_channel"] is False
        assert value(r, "design.checks") is False

    def test_constant_factor(self, tmp_path):
        r = run(write(tmp_path, changed(**{"factor value[disease]": ["normal", "normal"],
                                           "characteristics[disease]": ["normal", "normal"]})))
        assert self.checks(r)["factor_values_vary"] is False

    def test_no_factor_column_does_not_apply(self, tmp_path):
        cols = dict(FULL)
        del cols["factor value[disease]"]
        r = run(write(tmp_path, cols))
        assert self.checks(r)["factor_values_vary"] is None
        assert value(r, "design.checks") is True

    def test_run_without_source_name(self, tmp_path):
        r = run(write(tmp_path, changed(**{"source name": ["s1", "not available"]})))
        assert self.checks(r)["runs_have_source_name"] is False

    def test_channels_of_one_file_are_distinct_rows(self, tmp_path):
        r = run(write(tmp_path, changed(**{
            "comment[data file]": ["a.raw", "a.raw"],
            "comment[label]": ["NT=TMT126;AC=PRIDE:0000114", "NT=TMT127;AC=PRIDE:0000115"]})))
        c = self.checks(r)
        assert c["row_uniqueness"] is True and c["one_row_per_run_and_channel"] is True


class TestEvidence:
    def test_no_manifest_gives_null(self, tmp_path):
        r = run(write(tmp_path, FULL))
        assert r["evidence_manifest"] is None
        assert value(r, "evidence.coverage") is None and value(r, "evidence.primary") is None
        assert r["metrics"]["reserved.not_available"]["explained_share"] is None

    def test_sibling_manifest_is_found(self, tmp_path):
        sdrf = write(tmp_path, FULL)
        manifest(tmp_path, sdrf, [claim("characteristics[organism] rows 1-2")])
        r = run(sdrf)
        assert r["evidence_manifest"]["path"].endswith("PXD000001.evidence.json")
        cov = r["metrics"]["evidence.coverage"]
        assert 0 < cov["value"] < 1 and cov["covered_columns"] == 1
        assert "comment[instrument]" in cov["gap_columns"]

    def test_given_manifest_must_exist(self, tmp_path):
        with pytest.raises(qc.QCError, match="not found"):
            run(write(tmp_path, FULL), manifest=tmp_path / "none.json")

    def test_coverage_counts_values_not_columns(self, tmp_path):
        cols = {k: v for k, v in FULL.items()}
        sdrf = write(tmp_path, cols)
        every = [claim(h) for h in cols if h not in ("source name", "assay name", "technology type")]
        manifest(tmp_path, sdrf, every)
        assert value(run(sdrf), "evidence.coverage") == 1.0

    def test_primary_share(self, tmp_path):
        sdrf = write(tmp_path, FULL)
        manifest(tmp_path, sdrf, [
            claim("characteristics[organism]"),                     # publication: primary
            claim("characteristics[disease]", sources=("ols",)),     # ontology only: secondary
            claim("comment[label]", id="c3", scope={"column": "comment[label]", "basis": "inferred",
                                                     "all_rows": True, "expected_rows": 2}),
            claim("comment[instrument]", sources=("raw",)),          # unknown source id
        ], sources=[{"id": "paper", "kind": "publication", "location": "PMC1"},
                    {"id": "ols", "kind": "ontology", "location": "OLS"}])
        p = run(sdrf)["metrics"]["evidence.primary"]
        assert (p["claims"], p["primary"], p["secondary_only"], p["inferred"], p["unknown_kind"]) == (4, 1, 1, 1, 1)
        assert p["value"] == 0.25
        assert "ontology" not in p["primary_kinds"] and "raw-file" in p["primary_kinds"]

    def test_not_available_explained_by_limitations(self, tmp_path):
        sdrf = write(tmp_path, changed(**{"characteristics[age]": ["not available"] * 2,
                                          "characteristics[cell type]": ["not available"] * 2}))
        manifest(tmp_path, sdrf, [claim("characteristics[organism]")],
                 limitations=["The paper gives no age per patient."],
                 uncertainties=[{"column": "characteristics[developmental stage]", "note": "cohort level"}])
        na = run(sdrf)["metrics"]["reserved.not_available"]
        assert na["not_available"] == 4 and na["explained"] == 2 and na["explained_share"] == 0.5
        assert na["columns"] == {"characteristics[age]": 2, "characteristics[cell type]": 2}

    def test_inner_name_matches_whole_words_only(self):
        assert qc._named("characteristics[age]", "age", ["no age given"])
        assert not qc._named("characteristics[age]", "age", ["see page 3", "developmental stage"])


# ---------------------------------------------------------------------------
# Schema and CLI
# ---------------------------------------------------------------------------

class TestSchemaAndCli:
    def test_registered(self):
        assert "qc-report" in SCHEMAS
        load_schema("qc-report")

    def test_schema_rejects_a_missing_metric(self, tmp_path):
        r = run(write(tmp_path, FULL))
        del r["metrics"]["design.checks"]
        assert any("design.checks is required" in e for e in schema_errors(load_schema("qc-report"), r))

    def test_cli_json_out_and_schema_check(self, tmp_path):
        sdrf = write(tmp_path, FULL)
        out = tmp_path / "qc.json"
        proc = subprocess.run([sys.executable, "-m", "tools", "qc", str(sdrf), "--no-parse-sdrf", "--json",
                               "-o", str(out)], capture_output=True, text=True, cwd=REPO, check=False)
        assert proc.returncode == 0, proc.stderr
        assert json.loads(proc.stdout) == json.loads(out.read_text())
        check = subprocess.run([sys.executable, "-m", "tools", "schema-check", str(out)],
                               capture_output=True, text=True, cwd=REPO, check=False)
        assert check.returncode == 0 and "valid qc-report" in check.stdout

    def test_cli_text_and_error(self, tmp_path):
        sdrf = write(tmp_path, FULL)
        proc = subprocess.run([sys.executable, "-m", "tools", "qc", str(sdrf), "--no-parse-sdrf"],
                              capture_output=True, text=True, cwd=REPO, check=False)
        assert proc.returncode == 0 and "reanalysis.identification" in proc.stdout
        bad = subprocess.run([sys.executable, "-m", "tools", "qc", str(tmp_path / "x.sdrf.tsv")],
                             capture_output=True, text=True, cwd=REPO, check=False)
        assert bad.returncode == 2 and "no such file" in bad.stderr


# ---------------------------------------------------------------------------
# Provenance
# ---------------------------------------------------------------------------

def qc_file(tmp_path: Path, sdrf: Path, name: str = "qc.json") -> Path:
    path = tmp_path / name
    path.write_text(json.dumps(run(sdrf)), encoding="utf-8")
    return path


class TestProvenanceQC:
    @pytest.fixture(autouse=True)
    def _now(self, monkeypatch):
        monkeypatch.setenv(provenance.NOW_ENV, "2026-12-21T10:00:00Z")

    def test_append_stores_the_values(self, tmp_path):
        sdrf = write(tmp_path, FULL)
        report = qc_file(tmp_path, sdrf)
        path, entry = append(sdrf, step="annotate", actor=AGENT, qc=report)
        assert entry["qc"]["metric_version"] == "qc/1"
        assert entry["qc"]["artifact_sha256"] == entry["sha256_after"]
        assert entry["qc"]["values"]["completeness.acquisition"] == 1.0
        assert entry["qc"]["values"]["evidence.coverage"] is None
        assert entry["qc"]["report_sha256"] == artifact_digest(report)
        rec = json.loads(path.read_text())
        assert rec["schema_version"] == 3 and record_errors(rec) == []

    def test_stale_report_is_refused(self, tmp_path):
        sdrf = write(tmp_path, FULL)
        report = qc_file(tmp_path, sdrf)
        write(tmp_path, changed(**{"characteristics[age]": ["41Y", "50Y"]}))
        with pytest.raises(ProvenanceInputError, match="run sdrf-tools qc on the SDRF as it is now"):
            append(sdrf, step="annotate", actor=AGENT, qc=report)
        assert not provenance.record_path_for(sdrf).exists()

    def test_invalid_report_is_refused(self, tmp_path):
        sdrf = write(tmp_path, FULL)
        bad = tmp_path / "bad.json"
        bad.write_text(json.dumps({"metric_version": "qc/1"}))
        with pytest.raises(ProvenanceInputError, match="is not valid"):
            append(sdrf, step="annotate", actor=AGENT, qc=bad)
        bad.write_text("{")
        with pytest.raises(ProvenanceInputError, match="not JSON"):
            append(sdrf, step="annotate", actor=AGENT, qc=bad)

    def test_record_without_qc_stays_version_2_and_is_raised_later(self, tmp_path):
        sdrf = write(tmp_path, FULL)
        path, _ = append(sdrf, step="annotate", actor=AGENT)
        assert json.loads(path.read_text())["schema_version"] == 2
        messages: list[str] = []
        append(sdrf, step="review", actor=REVIEWER, verdict="PASS", independent=True, qc=qc_file(tmp_path, sdrf),
               messages=messages)
        rec = json.loads(path.read_text())
        assert rec["schema_version"] == 3 and "qc" not in rec["entries"][0] and "qc" in rec["entries"][1]
        assert any("raised to 3" in m for m in messages)
        # a later entry without qc keeps the record at 3
        append(sdrf, step="review", actor=REVIEWER, verdict="PASS", independent=True)
        assert json.loads(path.read_text())["schema_version"] == 3

    def test_rules(self, tmp_path):
        sdrf = write(tmp_path, FULL)
        path, _ = append(sdrf, step="annotate", actor=AGENT, qc=qc_file(tmp_path, sdrf))
        rec = json.loads(path.read_text())
        rec["schema_version"] = 2
        assert any("qc needs schema_version 3" in e for e in record_errors(rec))
        rec["schema_version"] = 3
        rec["entries"][0]["qc"]["artifact_sha256"] = "0" * 64
        assert any("describes another version" in e for e in record_errors(rec))
        rec["entries"][0]["qc"]["artifact_sha256"] = rec["entries"][0]["sha256_after"]
        rec["entries"][0]["qc"]["values"]["x"] = "high"
        assert record_errors(rec)

    def test_summary_prints_the_series(self, tmp_path):
        sdrf = write(tmp_path, changed(**{"comment[precursor mass tolerance]": ["not available"] * 2}))
        before = tmp_path / "before.sdrf.tsv"
        before.write_bytes(sdrf.read_bytes())
        append(sdrf, step="annotate", actor=AGENT, qc=qc_file(tmp_path, sdrf, "qc0.json"))
        write(tmp_path, FULL)
        path, _ = append(sdrf, step="revise", actor=AGENT, diff_from=before, reason_default={"note": "from paper"},
                         qc=qc_file(tmp_path, sdrf, "qc1.json"))
        corpus = summarise([path])
        assert corpus.exit_code == 0
        series = corpus.records[0].qc
        assert [(s["entry"], s["step"]) for s in series] == [(0, "annotate"), (1, "revise")]
        assert series[0]["values"]["reanalysis.identification"] == 0.0
        assert series[1]["values"]["reanalysis.identification"] == 1.0
        text = corpus.render()
        assert "qc series (qc/1):" in text and "entries[1] revise by sdrf-annotate" in text
        assert "reanalysis.identification 1.000" in text and "validation pass" in text
        assert corpus.to_dict()["records"][0]["qc"] == series

    def test_cli_append_qc(self, tmp_path):
        sdrf = write(tmp_path, FULL)
        report = qc_file(tmp_path, sdrf)
        env = {**os.environ, provenance.NOW_ENV: "2026-12-21T10:00:00Z"}
        proc = subprocess.run([sys.executable, "-m", "tools", "provenance", "append", str(sdrf), "--step", "annotate",
                               "--actor-kind", "agent", "--actor-name", "sdrf-annotate", "--model", "unknown",
                               "--role", "producer", "--qc", str(report)],
                              capture_output=True, text=True, cwd=REPO, env=env, check=False)
        assert proc.returncode == 0, proc.stderr
        rec = json.loads(provenance.record_path_for(sdrf).read_text())
        assert "qc" in rec["entries"][0]
        summary = subprocess.run([sys.executable, "-m", "tools", "provenance", "summary",
                                  str(provenance.record_path_for(sdrf))],
                                 capture_output=True, text=True, cwd=REPO, check=False)
        assert summary.returncode == 0 and "qc series" in summary.stdout

    def test_old_records_stay_valid(self):
        rec = {"schema_version": 1, "dataset": "PXD1", "artifact": "PXD1.sdrf.tsv", "entries": [{
            "index": 0, "step": "annotate", "recorded_at": "2026-01-01T00:00:00Z",
            "actor": {"kind": "pipeline", "name": "p", "role": "producer"},
            "sha256_before": None, "sha256_after": "a" * 64}]}
        assert record_errors(rec) == []
        assert summarise.__module__ == "tools.provenance"


def test_provenance_stays_stdlib_only():
    import ast
    tree = ast.parse((REPO / "tools" / "provenance.py").read_text())
    imported = {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and n.module}
    assert "tools.qc" not in imported and "tools.template_completeness" not in imported


# ---------------------------------------------------------------------------
# Edge cases found in review
# ---------------------------------------------------------------------------

class TestEdgeCases:
    def test_not_utf8_is_an_error_not_a_crash(self, tmp_path):
        path = tmp_path / "x.sdrf.tsv"
        path.write_bytes(b"source name\tcharacteristics[organism]\nCaf\xe9\tHomo sapiens\n")
        with pytest.raises(qc.QCError, match="not UTF-8"):
            run(path)
        proc = subprocess.run([sys.executable, "-m", "tools", "qc", str(path), "--no-parse-sdrf"],
                              capture_output=True, text=True, cwd=REPO, check=False)
        assert proc.returncode == 2 and "not UTF-8" in proc.stderr and "Traceback" not in proc.stderr

    def test_unwritable_out_is_exit_2(self, tmp_path, capsys):
        assert qc.main(str(write(tmp_path, FULL)), parse_sdrf=False, out=str(tmp_path / "no" / "qc.json")) == 2
        assert "cannot write" in capsys.readouterr().err

    def test_header_only_file(self, tmp_path):
        path = tmp_path / "PXD000001.sdrf.tsv"
        path.write_text("\t".join(FULL) + "\n", encoding="utf-8")
        r = run(path)
        assert r["rows"] == 0
        assert value(r, "design.checks") is None
        assert value(r, "reanalysis.identification") is None
        assert schema_errors(load_schema("qc-report"), r) == []

    def test_factor_case_variants_are_one_value(self, tmp_path):
        r = run(write(tmp_path, changed(**{"factor value[disease]": ["normal", "Normal"]})))
        checks = {c["name"]: c["passed"] for c in r["metrics"]["design.checks"]["checks"]}
        assert checks["factor_values_vary"] is False

    def test_template_declared_in_two_versions_is_listed_once(self, tmp_path):
        path = tmp_path / "two.sdrf.tsv"
        cols = list(FULL.items())
        cols.insert(len(cols) - 1, ("comment[sdrf template]", ["NT=ms-proteomics;VV=v1.1.0", "NT=ms-proteomics;VV=v2.0.0"]))
        lines = ["\t".join(h for h, _ in cols)] + ["\t".join(v[i] for _, v in cols) for i in range(2)]
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        r = run(path)
        assert r["templates"] == [{"name": "ms-proteomics", "version": "2.0.0"}]

    def test_coverage_pools_header_case_variants(self, tmp_path):
        cols = list(FULL.items())
        cols.insert(len(cols) - 1, ("Comment[Modification Parameters]", ["NT=Oxidation;AC=UNIMOD:35;TA=M;MT=Variable"] * 2))
        sdrf = write(tmp_path, cols)
        manifest(tmp_path, sdrf, [claim("comment[modification parameters]")])
        cov = run(sdrf)["metrics"]["evidence.coverage"]
        assert cov["covered_values"] == 4  # two spellings x two rows, each counted once
        assert "comment[modification parameters]" not in cov["gap_columns"]

    def test_longer_column_name_does_not_explain_a_shorter_one(self):
        others = ["organism", "organism part"]
        assert not qc._named("characteristics[organism]", "organism", ["organism part was not reported"], others)
        assert qc._named("characteristics[organism part]", "organism part", ["organism part was not reported"], others)
        assert qc._named("characteristics[age]", "age", ["characteristics [age] missing"], ["age"])

    def test_manifest_bound_to_another_version_is_flagged(self, tmp_path):
        sdrf = write(tmp_path, FULL)
        manifest(tmp_path, sdrf, [claim("characteristics[organism]")], artifact_sha256="0" * 64)
        r = run(sdrf)
        assert r["evidence_manifest"]["describes_artifact"] is False
        assert "artifact_sha256 of another SDRF version" in qc.render_text(r)
        manifest(tmp_path, sdrf, [claim("characteristics[organism]")], artifact_sha256=artifact_digest(sdrf))
        assert run(sdrf)["evidence_manifest"]["describes_artifact"] is True

    def test_provenance_block_keeps_the_manifest_digest(self, tmp_path, monkeypatch):
        monkeypatch.setenv(provenance.NOW_ENV, "2026-12-21T10:00:00Z")
        sdrf = write(tmp_path, FULL)
        ev = manifest(tmp_path, sdrf, [claim("characteristics[organism]")])
        _, entry = append(sdrf, step="annotate", actor=AGENT, qc=qc_file(tmp_path, sdrf))
        assert entry["qc"]["evidence_sha256"] == artifact_digest(ev) == entry["evidence_sha256"]


def test_validation_aggregate():
    def v(c, p):
        return qc.validation({"status": c}, {"status": p})["value"]
    assert v("pass", "pass") is True and v("pass", "not run") is True
    assert v("pass", "fail") is False and v("fail", "error") is False
    assert v("pass", "error") is None and v("error", "not run") is None and v("not run", "not run") is None


# ---------------------------------------------------------------------------
# Bot review findings
# ---------------------------------------------------------------------------

class TestReviewFindings:
    def test_blank_header_cells_count_for_not_available(self, tmp_path):
        path = tmp_path / "PXD000001.sdrf.tsv"
        path.write_text("source name\t\tcomment[data file]\ns1\tnot available\ta.raw\n", encoding="utf-8")
        na = qc.reserved_not_available(qc.Table.read(path), None)
        assert (na["cells"], na["not_available"], na["value"]) == (3, 1, 0.3333)

    def test_factor_with_one_known_level_does_not_vary(self, tmp_path):
        r = run(write(tmp_path, changed(**{"factor value[disease]": ["normal", "not available"]})))
        checks = {c["name"]: c["passed"] for c in r["metrics"]["design.checks"]["checks"]}
        assert checks["factor_values_vary"] is False

    def test_manifest_with_wrong_shapes_does_not_crash(self, tmp_path):
        sdrf = write(tmp_path, FULL)
        ev = sdrf.with_name("PXD000001.evidence.json")
        ev.write_text(json.dumps({"sources": 1, "claims": [{"source_ids": 3}, {"source_ids": [1, "x"]}]}))
        p = run(sdrf)["metrics"]["evidence.primary"]
        assert p["claims"] == 2 and p["primary"] == 0

    def test_absent_longer_name_still_masks(self):
        assert not qc._named("characteristics[organism]", "organism", ["organism part was not reported"], ["organism"])

    def test_out_path_that_is_an_input_is_refused(self, tmp_path, capsys):
        sdrf = write(tmp_path, FULL)
        before = sdrf.read_bytes()
        assert qc.main(str(sdrf), parse_sdrf=False, out=str(sdrf)) == 2
        assert sdrf.read_bytes() == before and "is an input" in capsys.readouterr().err
        ev = manifest(tmp_path, sdrf, [claim("characteristics[organism]")])
        raw = ev.read_bytes()
        assert qc.main(str(sdrf), parse_sdrf=False, out=str(ev)) == 2
        assert ev.read_bytes() == raw

    def test_metrics_and_digest_come_from_one_snapshot(self, tmp_path, monkeypatch):
        sdrf = write(tmp_path, FULL)
        expected = artifact_digest(sdrf)
        original_design = qc.design_checks
        seen = []

        def edit(table):  # the file changes while qc runs; the metrics keep reading the snapshot
            sdrf.write_text(sdrf.read_text().replace("40Y", "41Y"))
            seen.append(table.path)
            return original_design(table)
        monkeypatch.setattr(qc, "design_checks", edit)
        r = run(sdrf)
        assert artifact_digest(sdrf) != expected  # the edit happened
        assert r["artifact_sha256"] == expected and r["artifact"] == str(sdrf)
        assert seen and seen[0] != str(sdrf)  # metrics read the private copy, not the file
        assert schema_errors(load_schema("qc-report"), r) == []

    def test_manifest_snapshot_reports_the_original_path(self, tmp_path):
        sdrf = write(tmp_path, FULL)
        ev = manifest(tmp_path, sdrf, [claim("characteristics[organism]")])
        r = run(sdrf)
        assert r["evidence_manifest"]["path"] == str(ev)
        assert r["evidence_manifest"]["sha256"] == artifact_digest(ev)

    def test_source_kind_of_wrong_type(self, tmp_path):
        sdrf = write(tmp_path, FULL)
        manifest(tmp_path, sdrf, [claim("characteristics[organism]")],
                 sources=[{"id": "paper", "kind": ["publication"], "location": "x"}])
        p = run(sdrf)["metrics"]["evidence.primary"]
        assert (p["claims"], p["primary"], p["unknown_kind"]) == (1, 0, 1)

    def test_not_applicable_is_not_a_factor_level(self, tmp_path):
        r = run(write(tmp_path, changed(**{"factor value[disease]": ["normal", "not applicable"]})))
        checks = {c["name"]: c["passed"] for c in r["metrics"]["design.checks"]["checks"]}
        assert checks["factor_values_vary"] is False

    @pytest.mark.skipif(sys.platform == "win32", reason="shell script stands in for parse_sdrf")
    def test_parse_sdrf_crash_is_error_not_fail(self, tmp_path, monkeypatch):
        bindir = tmp_path / "bin"
        bindir.mkdir()
        exe = bindir / "parse_sdrf"
        exe.write_text("#!/bin/sh\necho 'Traceback (most recent call last):' >&2\necho 'RuntimeError: x' >&2\nexit 1\n")
        exe.chmod(exe.stat().st_mode | stat.S_IEXEC)
        monkeypatch.setenv("PATH", f"{bindir}{os.pathsep}{os.environ['PATH']}")
        r = run(write(tmp_path, FULL), parse_sdrf=True)
        assert r["metrics"]["validation"]["parse_sdrf"]["status"] == "error"
        assert value(r, "validation") is None

    @pytest.mark.skipif(sys.platform == "win32", reason="shell script stands in for parse_sdrf")
    def test_pinned_template_is_reported_as_not_honoured(self, tmp_path, monkeypatch):
        bindir = tmp_path / "bin"
        bindir.mkdir()
        exe = bindir / "parse_sdrf"
        exe.write_text("#!/bin/sh\nexit 0\n")
        exe.chmod(exe.stat().st_mode | stat.S_IEXEC)
        monkeypatch.setenv("PATH", f"{bindir}{os.pathsep}{os.environ['PATH']}")
        p = run(write(tmp_path, FULL, templates=[]), templates=["ms-proteomics@2.0.0"],
                parse_sdrf=True)["metrics"]["validation"]["parse_sdrf"]
        assert p["templates"] == ["ms-proteomics"] and p["pins_not_honoured"] == ["ms-proteomics@2.0.0"]
        r = run(write(tmp_path, FULL, templates=[]), templates=["ms-proteomics@2.0.0"], parse_sdrf=True)
        assert "not ms-proteomics@2.0.0" in qc.render_text(r)
        monkeypatch.setenv(provenance.NOW_ENV, "2026-12-21T10:00:00Z")
        report = tmp_path / "pinned.json"
        report.write_text(json.dumps(r))
        sdrf = tmp_path / "PXD000001.sdrf.tsv"
        path, entry = append(sdrf, step="annotate", actor=AGENT, qc=report)
        assert entry["qc"]["context"]["pins_not_honoured"] == ["ms-proteomics@2.0.0"]
        assert record_errors(json.loads(path.read_text())) == []
        assert "parse_sdrf did not honour ms-proteomics@2.0.0" in summarise([path]).render()

    def test_ols_lists_overlap_counted_once(self, tmp_path, monkeypatch):
        from tools import hallucination

        def fake(path, verify_online=True, **_):
            report = hallucination.HallucinationReport(file_path=str(path))
            report.verified = [hallucination.VerifiedTerm(column="comment[instrument]", accession="UBERON:0002107",
                                                          label="liver", ontology="UBERON")]
            report.wrong_ontology = [hallucination.WrongOntologyTerm(
                column="comment[instrument]", accession="UBERON:0002107", label="liver", expected_ontologies=["MS"],
                actual_ontology="UBERON", rows=[1])]
            return report
        monkeypatch.setattr(hallucination, "detect_hallucinations", fake)
        o = run(write(tmp_path, FULL), ols=True)["metrics"]["ontology.valid"]
        assert (o["valid"], o["checked"], o["value"]) == (0, 1, 0.0)

    def test_provenance_keeps_the_context(self, tmp_path, monkeypatch):
        monkeypatch.setenv(provenance.NOW_ENV, "2026-12-21T10:00:00Z")
        sdrf = write(tmp_path, FULL)
        path, entry = append(sdrf, step="annotate", actor=AGENT, qc=qc_file(tmp_path, sdrf))
        assert entry["qc"]["context"] == {"ontology_mode": "structural",
                                          "validators": {"check": "pass", "parse_sdrf": "not run"}}
        assert record_errors(json.loads(path.read_text())) == []
        assert "[ontology structural; check pass, parse_sdrf not run]" in summarise([path]).render()


# --- survival/1 -----------------------------------------------------------------------------------

class TestSurvival:
    def test_identical_versions_keep_every_value(self, tmp_path):
        agent = write(tmp_path, FULL, name="agent.sdrf.tsv")
        r = qc.survival(agent, write(tmp_path, FULL, name="curated.sdrf.tsv"))
        assert r["metric_version"] == "survival/1"
        assert (r["value"], r["changed"], r["unchanged"]) == (1.0, 0, r["values"])
        assert r["agent_sha256"] == r["curated_sha256"]

    def test_corrected_values_lower_the_share(self, tmp_path):
        agent = write(tmp_path, FULL, name="agent.sdrf.tsv")
        curated = write(tmp_path, changed(**{"characteristics[age]": ["41Y", "50Y"],
                                             "characteristics[cell type]": ["kupffer cell"] * 2}),
                        name="curated.sdrf.tsv")
        r = qc.survival(agent, curated)
        assert r["changed"] == 3 and r["removed"] == 0
        assert r["changed_by_column"] == {"characteristics[cell type]": 2, "characteristics[age]": 1}
        assert r["value"] == round((r["values"] - 3) / r["values"], 4)

    def test_reordered_rows_and_surrounding_space_change_nothing(self, tmp_path):
        agent = write(tmp_path, FULL, name="agent.sdrf.tsv")
        flipped = {k: list(reversed(v)) for k, v in FULL.items()}
        flipped["characteristics[organism part]"] = [" liver", "liver "]
        r = qc.survival(agent, write(tmp_path, flipped, name="curated.sdrf.tsv"))
        assert (r["value"], r["changed"]) == (1.0, 0)

    def test_removed_column_counts_filled_and_added_cells_do_not(self, tmp_path):
        cols = changed(**{"comment[collision energy]": ["not available"] * 2})
        agent = write(tmp_path, cols, name="agent.sdrf.tsv")
        curated_cols = {k: v for k, v in cols.items() if k != "characteristics[developmental stage]"}
        curated_cols["comment[collision energy]"] = ["28 NCE", "not available"]
        curated_cols["characteristics[mass]"] = ["1 ug"] * 2
        r = qc.survival(agent, write(tmp_path, curated_cols, name="curated.sdrf.tsv"))
        assert (r["changed"], r["removed"]) == (2, 2)
        assert r["changed_by_column"] == {"characteristics[developmental stage]": 2}
        assert (r["not_available_filled"], r["cells_added"]) == (1, 2)
        # the agent's `not available` cells are not values
        assert r["values"] == qc.survival(agent, agent)["values"]

    def test_no_values_and_missing_file(self, tmp_path):
        empty = tmp_path / "empty.sdrf.tsv"
        empty.write_text("source name\tcomment[data file]\n\ta.raw\n")
        assert qc.survival(empty, empty)["value"] == 1.0
        blank = tmp_path / "blank.sdrf.tsv"
        blank.write_text("source name\nnot available\n")
        assert qc.survival(blank, blank)["value"] is None
        with pytest.raises(qc.QCError, match="no such file"):
            qc.survival(tmp_path / "nope.sdrf.tsv", blank)

    def test_corrected_data_file_name_compares_the_rest_of_the_row(self, tmp_path):
        rows = "source name\tcharacteristics[organism]\tcomment[data file]\n"
        agent = tmp_path / "agent.sdrf.tsv"
        agent.write_text(rows + "s1\tHomo sapiens\ta.raw\ns2\tHomo sapiens\tb.raw\n")
        curated = tmp_path / "curated.sdrf.tsv"
        curated.write_text(rows + "s1\tHomo sapiens\ta.RAW\ns2\tHomo sapiens\tb.raw\n")
        r = qc.survival(agent, curated)
        assert (r["values"], r["changed"], r["removed"], r["cells_added"]) == (6, 1, 0, 0)
        assert r["value"] == round(5 / 6, 4)
        assert r["changed_by_column"] == {"comment[data file]": 1}

    def test_removed_channel_keeps_the_other_channels_matched_by_label(self, tmp_path):
        rows = "source name\tcomment[data file]\tcomment[label]\n"
        agent = tmp_path / "agent.sdrf.tsv"
        agent.write_text(rows + "s1\ta.raw\tTMT126\ns2\ta.raw\tTMT127\n")
        curated = tmp_path / "curated.sdrf.tsv"
        curated.write_text(rows + "s2\ta.raw\tTMT127\n")
        r = qc.survival(agent, curated)
        assert (r["values"], r["changed"], r["removed"]) == (6, 3, 3)
        assert r["value"] == 0.5

    def test_removed_row_with_no_partner_counts_as_removed(self, tmp_path):
        rows = "source name\tcomment[data file]\n"
        agent = tmp_path / "agent.sdrf.tsv"
        agent.write_text(rows + "s1\ta.raw\ns2\tb.raw\n")
        curated = tmp_path / "curated.sdrf.tsv"
        curated.write_text(rows + "s2\tb.raw\n")
        r = qc.survival(agent, curated)
        assert (r["values"], r["changed"], r["removed"]) == (4, 2, 2)

    def test_without_data_file_column_rows_are_matched_by_position(self, tmp_path):
        agent = tmp_path / "agent.sdrf.tsv"
        agent.write_text("source name\tcharacteristics[sex]\ns1\tmale\ns2\tfemale\n")
        curated = tmp_path / "curated.sdrf.tsv"
        curated.write_text("source name\tcharacteristics[sex]\ns2\tfemale\ns1\tmale\n")
        assert qc.survival(agent, curated)["value"] == 0.0

    def test_case_and_header_renames_count_as_changes(self, tmp_path):
        rows = "source name\t{}\tcomment[data file]\ns1\t{}\ta.raw\n"
        agent = tmp_path / "agent.sdrf.tsv"
        agent.write_text(rows.format("characteristics[organism part]", "Liver"))
        curated = tmp_path / "curated.sdrf.tsv"
        curated.write_text(rows.format("characteristics[organism part]", "liver"))
        assert qc.survival(agent, curated)["changed"] == 1
        curated.write_text(rows.format("characteristics[tissue]", "Liver"))
        r = qc.survival(agent, curated)
        assert (r["changed"], r["removed"], r["cells_added"]) == (1, 1, 1)

    def test_report_matches_its_schema(self, tmp_path):
        agent = write(tmp_path, FULL, name="agent.sdrf.tsv")
        curated = write(tmp_path, changed(**{"characteristics[age]": ["41Y", "50Y"]}), name="curated.sdrf.tsv")
        r = qc.survival(agent, curated)
        assert schema_errors(load_schema("survival-report"), r) == []
        assert schema_errors(load_schema("survival-report"), {**r, "value": 2}) != []

    def test_cli(self, tmp_path):
        agent = write(tmp_path, FULL, name="agent.sdrf.tsv")
        curated = write(tmp_path, changed(**{"characteristics[age]": ["41Y", "50Y"]}), name="curated.sdrf.tsv")
        proc = subprocess.run([sys.executable, "-m", "tools", "survival", str(agent), str(curated), "--json"],
                              capture_output=True, text=True, cwd=REPO, check=False)
        assert proc.returncode == 0, proc.stderr
        assert json.loads(proc.stdout)["changed"] == 1
        proc = subprocess.run([sys.executable, "-m", "tools", "survival", str(agent), str(curated)],
                              capture_output=True, text=True, cwd=REPO, check=False)
        assert proc.returncode == 0 and "characteristics[age]: 1" in proc.stdout
        proc = subprocess.run([sys.executable, "-m", "tools", "survival", str(agent), str(tmp_path / "x.tsv")],
                              capture_output=True, text=True, cwd=REPO, check=False)
        assert proc.returncode == 2 and "no such file" in proc.stderr


# --- corpus aggregation of the final qc blocks ---------------------------------------------------

def _qc_record(dataset: str, model: str, version: str, month: str, values: dict, metric_version: str = "qc/1") -> dict:
    actor = {**AGENT, "model": model, "version": version}
    qc_block = {"metric_version": metric_version, "artifact_sha256": "b" * 64,
                "templates": [{"name": "ms-proteomics", "version": "1.1.0"}], "values": values}
    return {"schema_version": 3, "dataset": dataset, "artifact": f"{dataset}.sdrf.tsv", "entries": [
        {"index": 0, "step": "annotate", "recorded_at": f"{month}-01T00:00:00Z", "actor": actor,
         "sha256_before": None, "sha256_after": "a" * 64,
         "qc": {**qc_block, "artifact_sha256": "a" * 64, "values": {k: 0.0 for k in values}}},
        {"index": 1, "step": "revise", "recorded_at": f"{month}-02T00:00:00Z", "actor": actor,
         "sha256_before": "a" * 64, "sha256_after": "b" * 64,
         "changes": {"columns": ["source name"], "cells_changed": 1}, "qc": qc_block},
    ]}


NO_CONTEXT = "context not recorded; templates ms-proteomics 1.1.0"


class TestQCFinal:
    def corpus(self, *records):
        return provenance.CorpusSummary(records=[provenance.RecordSummary.of(r["dataset"], r) for r in records])

    def test_groups_the_last_block_per_record(self):
        records = [
            _qc_record("PXD1", "m-a", "1.0 (abc)", "2026-11", {"completeness": 0.5, "validation": True}),
            _qc_record("PXD2", "m-a", "1.1 (def)", "2026-12", {"completeness": 1.0, "validation": False}),
            _qc_record("PXD3", "m-b", "1.1 (def)", "2026-12", {"completeness": 0.75, "validation": None}),
        ]
        assert all(record_errors(r) == [] for r in records)
        corpus = self.corpus(*records)
        final = corpus.totals()["qc_final"]["qc/1"][NO_CONTEXT]
        # the revise entry's block, not the annotate one (all zeros)
        assert final["all"] == {"records": 3, "metrics": {"completeness": {"mean": 0.75, "n": 3},
                                                          "validation": {"mean": 0.5, "n": 2}}}
        assert final["producing_model"]["m-a"]["metrics"]["completeness"] == {"mean": 0.75, "n": 2}
        assert final["producing_model"]["m-b"]["records"] == 1
        assert set(final["producer_version"]) == {"sdrf-annotate 1.0 (abc)", "sdrf-annotate 1.1 (def)"}
        assert final["month"]["2026-12"]["metrics"]["completeness"] == {"mean": 0.875, "n": 2}
        text = corpus.render()
        assert (f"qc of the final entry (qc/1; {NO_CONTEXT}), mean or pass share; "
                "all 3 record(s): completeness 0.750") in text
        assert "    month 2026-11: 1 record(s): completeness 0.500, validation 1.000" in text

    def test_metric_versions_are_not_mixed_and_records_without_qc_are_left_out(self):
        no_qc = _qc_record("PXD4", "m-a", "1.0", "2026-12", {})
        for e in no_qc["entries"]:
            del e["qc"]
        corpus = self.corpus(_qc_record("PXD1", "m-a", "1.0", "2026-12", {"completeness": 0.5}),
                             _qc_record("PXD2", "m-a", "1.0", "2026-12", {"completeness": 1.0}, "qc/2"), no_qc)
        final = corpus.totals()["qc_final"]
        assert set(final) == {"qc/1", "qc/2"}
        assert final["qc/1"][NO_CONTEXT]["all"]["metrics"]["completeness"]["mean"] == 0.5
        assert corpus.records[2].qc_final_groups == {}

    def test_actor_without_model_or_version_is_grouped_as_none(self):
        rec = _qc_record("PXD1", "m-a", "1.0", "2026-12", {"completeness": 0.5})
        for e in rec["entries"]:
            e["actor"] = {"kind": "pipeline", "name": "p", "role": "producer"}
        groups = provenance.RecordSummary.of("x", rec).qc_final_groups
        assert groups == {"producing_model": ["none"], "producer_version": ["none"], "month": ["2026-12"],
                          "observation": [NO_CONTEXT]}

    def test_no_qc_anywhere(self):
        corpus = self.corpus(*[])
        assert corpus.totals()["qc_final"] == {}

    def test_different_contexts_and_templates_are_not_averaged_together(self):
        def with_context(dataset, value, mode, parse_sdrf, templates=None):
            rec = _qc_record(dataset, "m-a", "1.0", "2026-12", {"ontology.valid": value, "validation": True})
            block = rec["entries"][-1]["qc"]
            block["context"] = {"ontology_mode": mode, "validators": {"check": "pass", "parse_sdrf": parse_sdrf}}
            if templates:
                block["templates"] = templates
            return rec

        records = [
            with_context("PXD1", 1.0, "structural", "pass"),
            with_context("PXD2", 0.5, "structural", "fail"),  # fail ran too: same observation as pass
            with_context("PXD3", 0.2, "ols", "pass"),
            with_context("PXD4", 0.9, "structural", "not run"),
            with_context("PXD5", 0.1, "structural", "pass", [{"name": "ms-proteomics", "version": "1.2.0"}]),
        ]
        assert all(record_errors(r) == [] for r in records)
        final = self.corpus(*records).totals()["qc_final"]["qc/1"]
        templ = "; templates ms-proteomics 1.1.0"
        assert set(final) == {
            "ontology structural; check ran, parse_sdrf ran" + templ,
            "ontology ols; check ran, parse_sdrf ran" + templ,
            "ontology structural; check ran, parse_sdrf not run" + templ,
            "ontology structural; check ran, parse_sdrf ran; templates ms-proteomics 1.2.0",
        }
        both = final["ontology structural; check ran, parse_sdrf ran" + templ]["all"]
        assert both["records"] == 2 and both["metrics"]["ontology.valid"] == {"mean": 0.75, "n": 2}

    def test_internal_groups_are_not_in_the_record_json(self):
        summary = provenance.RecordSummary.of("x", _qc_record("PXD1", "m-a", "1.0", "2026-12", {"completeness": 0.5}))
        assert summary.qc_final_groups and "qc_final_groups" not in summary.to_dict()


def test_schema_check_detects_a_survival_report(tmp_path):
    agent = write(tmp_path, FULL, name="agent.sdrf.tsv")
    report = tmp_path / "survival.json"
    report.write_text(json.dumps(qc.survival(agent, agent)))
    proc = subprocess.run([sys.executable, "-m", "tools", "schema-check", str(report)],
                          capture_output=True, text=True, cwd=REPO, check=False)
    assert proc.returncode == 0 and "survival-report" in proc.stdout + proc.stderr, proc.stdout + proc.stderr
