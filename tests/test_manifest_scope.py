"""Tests for `sdrf-tools manifest-scope` and `sdrf-tools digest` (bigbio/sdrf-skills#240).

Numbered cases are the acceptance table of the implementation plan; "review" cases come from the
two reviews of that plan.
"""

import copy
import hashlib
import json
import sys
from pathlib import Path

import pytest

from tools.json_schema import manifest_errors
from tools.manifest_coverage import check_coverage
from tools.manifest_scope import check_scope, digest
from tools.review_gate import artifact_digest

FIX = Path(__file__).parent / "fixtures" / "manifest_scope"
COVERAGE_FIX = Path(__file__).parent / "fixtures" / "manifest_coverage"

CE = "comment[collision energy]"
DF = "comment[data file]"
LABEL = "comment[label]"


def write_sdrf(tmp_path, columns, rows, name="x.sdrf.tsv"):
    sdrf = tmp_path / name
    sdrf.write_text("\n".join("\t".join(r) for r in [columns, *rows]) + "\n", encoding="utf-8")
    return sdrf


def claim(cid, column, value, *, runs=None, all_rows=None, analysis=None, basis="direct", location=None):
    scope = {"column": column, "basis": basis}
    if runs is not None:
        scope["runs"] = runs
    if all_rows is not None:
        scope["all_rows"] = True
        scope["expected_rows"] = all_rows
    if analysis is not None:
        scope["analysis"] = analysis
    return {
        "id": cid, "location": location or f"{column}, scoped", "value": value, "source_ids": ["raw"],
        "evidence": "e", "scope": scope,
    }


def text_claim(location, value="v"):
    return {"location": location, "value": value, "source_ids": ["raw"], "evidence": "e"}


def write_manifest(tmp_path, sdrf, claims, analyses=None, sha=None, **extra):
    doc = {
        "schema_version": 1, "artifact": sdrf.name, "dataset": "PXD000001",
        "sources": [{"id": "raw", "kind": "raw-file", "location": "https://example.org/raw/"},
                    {"id": "paper", "kind": "publication", "location": "PMC1"}],
        "claims": claims,
    }
    if any("scope" in c for c in claims):
        doc["artifact_sha256"] = sha or artifact_digest(sdrf)
    if analyses:
        doc["analyses"] = [{"id": a, "description": f"analysis {a}"} for a in analyses]
    doc.update(extra)
    manifest = tmp_path / "x.evidence.json"
    manifest.write_text(json.dumps(doc), encoding="utf-8")
    return manifest


def run(tmp_path, columns, rows, claims, **kwargs):
    sdrf = write_sdrf(tmp_path, columns, rows)
    return check_scope(sdrf, write_manifest(tmp_path, sdrf, claims, **kwargs))


def kinds(report):
    return sorted(p.kind for p in report.problems)


THREE_RUNS = (
    ["source name", "assay name", DF, CE],
    [["s1", "r1", "a.raw", "30 NCE"], ["s2", "r2", "b.raw", "30 NCE"], ["s3", "r3", "c.raw", "30 NCE"]],
)
TMT = (["source name", "assay name", DF, LABEL, CE],
       [["s1", "r1", "f.raw", "TMT126", "30 NCE"], ["s2", "r1", "f.raw", "TMT127", "30 NCE"]])


# --- acceptance cases ----------------------------------------------------------------------------

def test_case01_claim_for_one_of_three_runs(tmp_path):
    report = run(tmp_path, *THREE_RUNS, [claim("ce", CE, "30 NCE", runs=[{"data_file": "a.raw"}])])
    assert report.columns[CE] == {"claimed": 1, "unclaimed": 2}
    assert report.cells[(1, CE)] == "claimed" and report.cells[(2, CE)] == "unclaimed"
    assert report.exit_code == 0


def test_case02_shared_value_on_all_rows(tmp_path):
    report = run(tmp_path, *THREE_RUNS, [claim("ce", CE, "30 NCE", all_rows=3)])
    assert report.columns[CE] == {"claimed": 3}
    assert report.exit_code == 0


def test_case03_all_rows_claim_one_value_differs(tmp_path):
    columns, rows = copy.deepcopy(THREE_RUNS)
    rows[1][3] = "23% NCE"
    report = run(tmp_path, columns, rows, [claim("ce", CE, "30 NCE", all_rows=3)])
    assert report.cells[(2, CE)] == "mismatch"
    assert report.counts["claimed"] == 2
    (problem,) = report.problems
    assert (problem.kind, problem.rows, problem.claim_ids, problem.runs) == ("mismatch", [2], ["ce"],
                                                                                 ["b.raw assay name=r2"])
    assert report.exit_code == 1


def test_case04_expected_rows_differs(tmp_path):
    report = run(tmp_path, *THREE_RUNS, [claim("ce", CE, "30 NCE", all_rows=4)])
    assert kinds(report) == ["unresolved"]
    assert report.counts["claimed"] == 0 and report.counts["unclaimed"] == 3
    assert report.exit_code == 1


def test_case05_one_label_of_two(tmp_path):
    report = run(tmp_path, *TMT, [claim("ce", CE, "30 NCE", runs=[{"data_file": "f.raw", "label": "TMT126"}])])
    assert report.cells[(1, CE)] == "claimed" and report.cells[(2, CE)] == "unclaimed"
    assert report.exit_code == 0


def test_case06_shared_file_without_label_is_ambiguous(tmp_path):
    report = run(tmp_path, *TMT, [claim("ce", CE, "30 NCE", runs=[{"data_file": "f.raw"}])])
    assert kinds(report) == ["ambiguous"]
    assert report.problems[0].rows == [1, 2]
    assert report.counts["claimed"] == 0
    assert report.exit_code == 1


def test_case07_all_labels(tmp_path):
    report = run(tmp_path, *TMT, [claim("ce", CE, "30 NCE", runs=[{"data_file": "f.raw", "all_labels": True}])])
    assert report.columns[CE] == {"claimed": 2}
    assert report.exit_code == 0


def test_case08_repeated_label_is_ambiguous_even_with_all_labels(tmp_path):
    columns, rows = copy.deepcopy(TMT)
    rows[1][3] = "TMT126"
    for selector in ({"data_file": "f.raw", "all_labels": True}, {"data_file": "f.raw", "label": "TMT126"}):
        report = run(tmp_path, columns, rows, [claim("ce", CE, "30 NCE", runs=[selector])])
        assert kinds(report) == ["ambiguous"]
        assert report.exit_code == 1


@pytest.mark.parametrize("name", ["missing.raw", "A.raw", "a.RAW"])
def test_case09_unknown_or_differently_cased_file_is_unmatched(tmp_path, name):
    report = run(tmp_path, *THREE_RUNS, [claim("ce", CE, "30 NCE", runs=[{"data_file": name}])])
    assert kinds(report) == ["unmatched"]
    assert report.counts["claimed"] == 0
    assert report.exit_code == 1


def test_case10_sdrf_edited_after_digest(tmp_path):
    sdrf = write_sdrf(tmp_path, *THREE_RUNS)
    manifest = write_manifest(tmp_path, sdrf, [claim("ce", CE, "30 NCE", all_rows=3)])
    sdrf.write_text(sdrf.read_text().replace("s3\t", "s3x\t"))
    report = check_scope(sdrf, manifest)
    assert report.binding["status"] == "stale"
    assert report.counts is None and report.cells == {}
    assert kinds(report) == ["stale"]
    assert report.exit_code == 1
    assert "no cells counted" in report.render()


def test_case11_legacy_manifest_with_text_location_only(tmp_path):
    report = run(tmp_path, *THREE_RUNS, [text_claim(f"{CE} for a.raw")])
    assert not report.scope_checked
    assert report.binding == {"status": "not_checked"}
    assert report.columns[CE] == {"text_only": 3}
    assert report.counts["claimed"] == 0
    assert report.exit_code == 0
    assert "Scope not checked" in report.render()


def test_case12_equivalent_claims_are_listed_as_duplicates(tmp_path):
    report = run(tmp_path, *THREE_RUNS, [
        claim("a", CE, "30 NCE", all_rows=3),
        claim("b", CE, "30 NCE", runs=[{"data_file": f} for f in ("a.raw", "b.raw", "c.raw")]),
    ])
    assert report.duplicates == [["a", "b"]]
    assert report.exit_code == 0
    assert "equivalent duplicate claims a, b" in report.render()


def test_case13_two_values_for_one_cell_conflict(tmp_path):
    report = run(tmp_path, *THREE_RUNS, [
        claim("a", CE, "30 NCE", runs=[{"data_file": "a.raw"}]),
        claim("b", CE, "35 NCE", runs=[{"data_file": "a.raw"}]),
    ])
    assert report.cells[(1, CE)] == "conflict"
    assert kinds(report) == ["conflict"]
    assert report.problems[0].claim_ids == ["a", "b"]
    assert report.exit_code == 1


TOL = (["source name", "assay name", DF, "comment[precursor mass tolerance]", "comment[fragment mass tolerance]"],
       [["s1", "r1", "a.raw", "2.2 Da", "10 ppm"], ["s2", "r2", "b.raw", "2.2 Da", "10 ppm"]])
PREC, FRAG = TOL[0][3], TOL[0][4]


def test_case14_two_analyses_one_matches(tmp_path):
    report = run(tmp_path, *TOL, [
        claim("tight", PREC, "2.2 Da", all_rows=2, analysis="tight"),
        claim("bio", PREC, "10 ppm", all_rows=2, analysis="bio"),
    ], analyses=["tight", "bio"])
    assert report.columns[PREC] == {"context_only": 2}
    assert report.context == [{"column": PREC, "matching_analyses": ["tight"], "differing_analyses": ["bio"],
                               "rows": [1, 2]}]
    assert report.exit_code == 0


def test_case15_no_analysis_matches(tmp_path):
    report = run(tmp_path, *TOL, [
        claim("tight", PREC, "2.0 Da", all_rows=2, analysis="tight"),
        claim("bio", PREC, "10 ppm", all_rows=2, analysis="bio"),
    ], analyses=["tight", "bio"])
    assert report.columns[PREC] == {"mismatch": 2}
    assert kinds(report) == ["mismatch"]
    assert report.exit_code == 1


def test_case16_rows_reordered_and_digest_refreshed(tmp_path):
    columns, rows = THREE_RUNS
    claims = [claim("ce", CE, "30 NCE", runs=[{"data_file": "b.raw"}])]
    first = run(tmp_path, columns, rows, claims)
    second = run(tmp_path, columns, list(reversed(rows)), claims)
    assert first.cells[(2, CE)] == "claimed" and second.cells[(2, CE)] == "claimed"
    assert second.cells[(1, CE)] == "unclaimed"
    assert second.exit_code == 0


MOD = "comment[modification parameters]"
OX = "NT=Oxidation;AC=UNIMOD:35;TA=M;MT=Variable"
CAM = "NT=Carbamidomethyl;AC=UNIMOD:4;TA=C;MT=Fixed"


def test_case17_two_values_in_a_repeated_column(tmp_path):
    report = run(tmp_path, ["source name", DF, MOD, MOD], [["s1", "a.raw", CAM, OX], ["s2", "b.raw", OX, CAM]],
                 [claim("cam", MOD, CAM, all_rows=2), claim("ox", MOD, OX, all_rows=2)])
    assert report.columns[MOD] == {"claimed": 4}
    assert report.exit_code == 0


ARCHIVE = (["source name", "assay name", DF, CE],
           [["s1", "run 1", "all.zip", "30 NCE"], ["s2", "run 2", "all.zip", "30 NCE"]])


def test_case18_archive_run_selected_by_assay_name(tmp_path):
    report = run(tmp_path, *ARCHIVE, [claim("ce", CE, "30 NCE", runs=[{"data_file": "all.zip", "assay_name": "run 2"}])])
    assert report.cells[(2, CE)] == "claimed" and report.cells[(1, CE)] == "unclaimed"
    assert report.exit_code == 0


def test_case19_file_label_and_assay_name_all_repeated(tmp_path):
    columns = ["source name", "assay name", DF, LABEL, CE]
    rows = [["s1", "run 1", "all.zip", "label free sample", "30 NCE"],
            ["s2", "run 1", "all.zip", "label free sample", "30 NCE"]]
    report = run(tmp_path, columns, rows, [claim("ce", CE, "30 NCE", runs=[
        {"data_file": "all.zip", "label": "label free sample", "assay_name": "run 1"}])])
    assert kinds(report) == ["ambiguous"]
    assert report.exit_code == 1


def test_case20_only_inferred_claim(tmp_path):
    report = run(tmp_path, *THREE_RUNS, [claim("ce", CE, "30 NCE", runs=[{"data_file": "a.raw"}], basis="inferred")])
    assert report.cells[(1, CE)] == "inferred"
    assert report.counts["claimed"] == 0 and report.counts["inferred"] == 1
    assert report.exit_code == 0


def test_case20_direct_claim_wins_over_inferred(tmp_path):
    report = run(tmp_path, *THREE_RUNS, [
        claim("a", CE, "30 NCE", runs=[{"data_file": "a.raw"}], basis="inferred"),
        claim("b", CE, "30 NCE", runs=[{"data_file": "a.raw"}]),
    ])
    assert report.cells[(1, CE)] == "claimed"


def test_case21_inferred_claim_differs(tmp_path):
    report = run(tmp_path, *THREE_RUNS, [claim("ce", CE, "35 NCE", runs=[{"data_file": "a.raw"}], basis="inferred")])
    assert report.cells[(1, CE)] == "mismatch"
    assert report.exit_code == 1


def _scoped(**scope_changes):
    c = claim("ce", CE, "30 NCE", all_rows=3)
    c["scope"].update(scope_changes)
    return c


def _without_scope_key(*keys):
    c = claim("ce", CE, "30 NCE", all_rows=3)
    for key in keys:
        del c["scope"][key]
    return c


def _runs_with_expected_rows():
    c = claim("ce", CE, "30 NCE", runs=[{"data_file": "a.raw"}])
    c["scope"]["expected_rows"] = 1
    return c


INVALID = {  # case: (part of the expected error, claims)
    "neither all_rows nor runs": (
        "exactly one of all_rows or runs", lambda: [_without_scope_key("all_rows", "expected_rows")]),
    "both all_rows and runs": (
        "exactly one of all_rows or runs", lambda: [_scoped(runs=[{"data_file": "a.raw"}])]),
    "undeclared analysis": ("is not declared in analyses[].id", lambda: [_scoped(analysis="tight")]),
    "missing basis": ("scope.basis is required", lambda: [_without_scope_key("basis")]),
    "unknown basis": ("scope.basis must be one of", lambda: [_scoped(basis="guessed")]),
    "label and all_labels": ("both label and all_labels", lambda: [
        claim("ce", CE, "30 NCE", runs=[{"data_file": "a.raw", "label": "x", "all_labels": True}])]),
    "duplicate id": ("is already used by claims[0]", lambda: [
        claim("ce", CE, "30 NCE", all_rows=3), claim("ce", CE, "30 NCE", all_rows=3)]),
    "scoped claim without id": (
        "id is required when the claim has scope", lambda: [{k: v for k, v in _scoped().items() if k != "id"}]),
    "all_rows without expected_rows": (
        "expected_rows is required with all_rows", lambda: [_without_scope_key("expected_rows")]),
    "expected_rows without all_rows": (
        "expected_rows is allowed only with all_rows", lambda: [_runs_with_expected_rows()]),
    "unknown scope key": ("scope.rows is not allowed", lambda: [_scoped(rows="1-3")]),
    "unknown run key": ("runs[0].channel is not allowed", lambda: [
        claim("ce", CE, "30 NCE", runs=[{"data_file": "a.raw", "channel": "x"}])]),
    "all_rows false": ("all_rows must be true", lambda: [_scoped(all_rows=False)]),
    "location names another column": ("does not occur in its location", lambda: [
        claim("ce", CE, "30 NCE", all_rows=3, location="comment[fragment mass tolerance] rows 1-3")]),
    "locator key not cited": ("locators has key 'paper'", lambda: [_scoped() | {"locators": {"paper": "Table 1"}}]),
    "claim on the data file column": ("run-key column", lambda: [
        claim("df", DF, "a.raw", runs=[{"data_file": "a.raw"}])]),
    "claim on the label column": ("run-key column", lambda: [claim("l", LABEL, "TMT126", all_rows=3)]),
    "claim on an anchor column": ("anchor or SDRF metadata", lambda: [
        claim("an", "assay name", "r1", runs=[{"data_file": "a.raw"}])]),
    "claim on a metadata column": ("anchor or SDRF metadata", lambda: [
        claim("v", "comment[sdrf version]", "v1.1.0", all_rows=3)]),
}


@pytest.mark.parametrize("case", sorted(INVALID))
def test_case22_invalid_manifest_exits_2(tmp_path, case):
    expected, claims = INVALID[case]
    report = run(tmp_path, *THREE_RUNS, claims())
    assert len(report.errors) == 1 and expected in report.errors[0]
    assert report.exit_code == 2
    assert report.counts is None


def test_case22_missing_digest(tmp_path):
    sdrf = write_sdrf(tmp_path, *THREE_RUNS)
    manifest = write_manifest(tmp_path, sdrf, [claim("ce", CE, "30 NCE", all_rows=3)])
    doc = json.loads(manifest.read_text())
    del doc["artifact_sha256"]
    manifest.write_text(json.dumps(doc))
    report = check_scope(sdrf, manifest)
    assert report.errors == ["artifact_sha256 is required when a claim has scope"]
    assert report.exit_code == 2


@pytest.mark.parametrize("bad", ["ABC", "F" * 64, "0" * 63])
def test_case22_malformed_digest(tmp_path, bad):
    report = run(tmp_path, *THREE_RUNS, [claim("ce", CE, "30 NCE", all_rows=3)], sha=bad)
    assert report.exit_code == 2


def test_case22_key_column_error_explains_why(tmp_path):
    report = run(tmp_path, *THREE_RUNS, INVALID["claim on the data file column"][1]())
    assert "audit-existing --runs" in report.errors[0]


def test_case23_missing_data_file_column(tmp_path):
    report = run(tmp_path, ["source name", CE], [["s1", "30 NCE"]],
                 [claim("ce", CE, "30 NCE", runs=[{"data_file": "a.raw"}])])
    assert kinds(report) == ["unresolved"]
    assert "no comment[data file] column" in report.problems[0].message
    assert report.exit_code == 1


def test_case23_missing_claim_column(tmp_path):
    report = run(tmp_path, *THREE_RUNS, [claim("d", "comment[dissociation method]", "HCD", all_rows=3)])
    assert kinds(report) == ["unresolved"]
    assert report.exit_code == 1


@pytest.mark.parametrize("selector,column", [
    ({"data_file": "a.raw", "label": "TMT126"}, LABEL),
    ({"data_file": "a.raw", "all_labels": True}, LABEL),
    ({"data_file": "a.raw", "assay_name": "r1"}, "assay name"),
])
def test_case23_missing_key_column_for_selector(tmp_path, selector, column):
    report = run(tmp_path, ["source name", DF, CE], [["s1", "a.raw", "30 NCE"]],
                 [claim("ce", CE, "30 NCE", runs=[selector])])
    assert kinds(report) == ["unresolved"]
    assert f"no {column} column" in report.problems[0].message


FACTOR = (["source name", DF, "characteristics[disease]", "factor value[disease]"],
          [["s1", "a.raw", "normal", "normal"], ["s2", "b.raw", "normal", "normal (control)"]])


def test_case24_mirrored_factor_value_differs_in_one_row(tmp_path):
    report = run(tmp_path, *FACTOR, [claim("d", "characteristics[disease]", "normal", all_rows=2)])
    assert report.cells[(1, "factor value[disease]")] == "claimed"
    assert report.cells[(2, "factor value[disease]")] == "unclaimed"
    assert report.columns["characteristics[disease]"] == {"claimed": 2}
    assert report.exit_code == 0


def test_mirror_works_from_the_factor_side(tmp_path):
    report = run(tmp_path, *FACTOR, [claim("d", "factor value[disease]", "normal", runs=[{"data_file": "a.raw"}])])
    assert report.cells[(1, "characteristics[disease]")] == "claimed"
    assert report.cells[(2, "characteristics[disease]")] == "unclaimed"


def test_case25_manifest_coverage_output_is_unchanged():
    report = check_coverage(COVERAGE_FIX / "PXD074155.sdrf.tsv", COVERAGE_FIX / "PXD074155.evidence.json")
    assert [g.column for g in report.gaps] == [
        "comment[dissociation method]", "comment[precursor mass tolerance]", "comment[fragment mass tolerance]",
    ]


def test_manifest_coverage_still_accepts_scoped_manifest(tmp_path):
    sdrf = write_sdrf(tmp_path, *THREE_RUNS)
    manifest = write_manifest(tmp_path, sdrf, [claim("ce", CE, "30 NCE", all_rows=3)])
    report = check_coverage(sdrf, manifest)
    assert report.schema_errors == []
    assert CE in report.covered and [g.column for g in report.gaps] == [DF]


# --- first review ----------------------------------------------------------------------------------

def test_review1_case1_channels_of_one_file_disagree_on_collision_energy(tmp_path):
    columns, rows = copy.deepcopy(TMT)
    rows[1][4] = "23 NCE"
    report = run(tmp_path, columns, rows, [
        claim("a", CE, "30 NCE", runs=[{"data_file": "f.raw", "label": "TMT126"}]),
        claim("b", CE, "23 NCE", runs=[{"data_file": "f.raw", "label": "TMT127"}]),
    ])
    assert report.columns[CE] == {"claimed": 2}
    (problem,) = report.problems
    assert problem.kind == "acquisition_conflict"
    assert problem.runs == ["f.raw"] and problem.column == CE
    assert problem.details["values"] == ["23 NCE", "30 NCE"]
    assert report.exit_code == 1


def test_review1_case2_mixed_analyses_in_one_row(tmp_path):
    columns, rows = copy.deepcopy(TOL)
    rows[0][4] = "20 ppm"
    rows[1][4] = "20 ppm"
    report = run(tmp_path, columns, rows, [
        claim("a-prec", PREC, "2.2 Da", all_rows=2, analysis="A"),
        claim("a-frag", FRAG, "10 ppm", all_rows=2, analysis="A"),
        claim("b-prec", PREC, "10 ppm", all_rows=2, analysis="B"),
        claim("b-frag", FRAG, "20 ppm", all_rows=2, analysis="B"),
    ], analyses=["A", "B"])
    assert report.counts["context_only"] == 4
    assert kinds(report) == ["mixed_analyses", "mixed_analyses"]
    assert report.problems[0].details["analyses"] == {PREC: ["A"], FRAG: ["B"]}
    assert report.exit_code == 1


def test_review1_case2_one_analysis_supports_the_row(tmp_path):
    report = run(tmp_path, *TOL, [
        claim("a-prec", PREC, "2.2 Da", all_rows=2, analysis="A"),
        claim("a-frag", FRAG, "10 ppm", all_rows=2, analysis="A"),
        claim("b-prec", PREC, "10 ppm", all_rows=2, analysis="B"),
        claim("b-frag", FRAG, "10 ppm", all_rows=2, analysis="B"),
    ], analyses=["A", "B"])
    assert report.exit_code == 0


def test_review1_case3_location_and_scope_column_disagree():
    """PXD074155: both tolerances are 20 ppm, so a scope pointing at the other column would match."""
    manifest = json.loads((COVERAGE_FIX / "PXD074155.evidence.json").read_text())
    manifest["artifact_sha256"] = "0" * 64
    manifest["claims"].append({
        "id": "prec", "location": "comment[precursor mass tolerance], all rows", "value": "20 ppm",
        "source_ids": manifest["claims"][0]["source_ids"], "evidence": "e",
        "scope": {"column": "comment[fragment mass tolerance]", "all_rows": True, "expected_rows": 2,
                  "basis": "direct"},
    })
    errors = manifest_errors(manifest)
    assert len(errors) == 1 and "does not occur in its location" in errors[0]


def test_review1_case4_basis_is_required():
    errors = manifest_errors(_valid_manifest() | {"claims": [_without_scope_key("basis")]})
    assert errors == ["claims[0].scope.basis is required"]


# --- second review ---------------------------------------------------------------------------------

def test_review2_point1_identity_columns_get_no_state(tmp_path):
    report = run(tmp_path, *TMT, [claim("ce", CE, "30 NCE", runs=[{"data_file": "f.raw", "all_labels": True}])])
    assert report.identity_columns == [DF, LABEL]
    assert not any(key in (DF, LABEL) for _, key in report.cells)
    assert "Identity columns" in report.render()


def test_review2_point5_digest_folds_crlf(tmp_path):
    lf = tmp_path / "lf.sdrf.tsv"
    crlf = tmp_path / "crlf.sdrf.tsv"
    lf.write_bytes(b"source name\tassay name\ns1\tr1\n")
    crlf.write_bytes(b"source name\tassay name\r\ns1\tr1\r\n")
    assert digest(lf) == digest(crlf)
    assert digest(crlf) != hashlib.sha256(crlf.read_bytes()).hexdigest()
    assert digest(lf) == hashlib.sha256(lf.read_bytes()).hexdigest()


def test_crlf_checkout_still_binds(tmp_path):
    sdrf = write_sdrf(tmp_path, *THREE_RUNS)
    manifest = write_manifest(tmp_path, sdrf, [claim("ce", CE, "30 NCE", all_rows=3)])
    sdrf.write_bytes(sdrf.read_bytes().replace(b"\n", b"\r\n"))
    report = check_scope(sdrf, manifest)
    assert report.binding["status"] == "ok" and report.exit_code == 0


# --- further rules ---------------------------------------------------------------------------------

def test_sentinel_cells(tmp_path):
    columns = ["source name", DF, "characteristics[age]"]
    rows = [["s1", "a.raw", "not available"], ["s2", "b.raw", "not available"], ["s3", "c.raw", "42Y"]]
    report = run(tmp_path, columns, rows, [
        claim("age-a", "characteristics[age]", "not available", runs=[{"data_file": "a.raw"}]),
        claim("age-b", "characteristics[age]", "40Y", runs=[{"data_file": "b.raw"}]),
    ])
    assert report.cells[(1, "characteristics[age]")] == "claimed"  # reserved word matched literally
    assert report.cells[(2, "characteristics[age]")] == "mismatch"  # sentinel cell, other claimed value
    assert report.cells[(3, "characteristics[age]")] == "unclaimed"
    assert report.counts["sentinel"] == 0
    report = run(tmp_path, columns, rows, [claim("age-c", "characteristics[age]", "42Y", runs=[{"data_file": "c.raw"}])])
    assert report.counts["sentinel"] == 2
    assert (1, "characteristics[age]") not in report.cells
    assert report.exit_code == 0


def test_values_are_exact_after_strip(tmp_path):
    report = run(tmp_path, *THREE_RUNS, [
        claim("a", CE, " 30 NCE ", runs=[{"data_file": "a.raw"}]),
        claim("b", CE, "30 nce", runs=[{"data_file": "b.raw"}]),
        claim("c", CE, "30% NCE", runs=[{"data_file": "c.raw"}]),
    ])
    assert [report.cells[(r, CE)] for r in (1, 2, 3)] == ["claimed", "mismatch", "mismatch"]


def test_repeated_column_value_absent_is_mismatch_for_every_occurrence(tmp_path):
    report = run(tmp_path, ["source name", DF, MOD, MOD], [["s1", "a.raw", CAM, OX]],
                 [claim("p", MOD, "NT=Phospho;AC=UNIMOD:21;TA=S,T,Y;MT=Variable", all_rows=1)])
    assert report.columns[MOD] == {"mismatch": 2}
    assert report.exit_code == 1


def test_repeated_column_claim_covers_only_its_occurrence(tmp_path):
    report = run(tmp_path, ["source name", DF, MOD, MOD], [["s1", "a.raw", CAM, OX]],
                 [claim("ox", MOD, OX, all_rows=1)])
    assert report.cells[(1, MOD)] == "unclaimed" and report.cells[(1, f"{MOD}__2")] == "claimed"


def test_text_only_is_per_cell(tmp_path):
    report = run(tmp_path, *THREE_RUNS, [
        claim("ce", CE, "30 NCE", runs=[{"data_file": "a.raw"}]),
        text_claim(f"{CE} rows 2-3"),
    ])
    assert report.columns[CE] == {"claimed": 1, "text_only": 2}
    assert report.exit_code == 0


def test_unqualified_and_analysis_claims_together(tmp_path):
    claims = [claim("plain", PREC, "2.2 Da", all_rows=2), claim("t", PREC, "2.2 Da", all_rows=2, analysis="t")]
    report = run(tmp_path, *TOL, claims, analyses=["t"])
    assert report.columns[PREC] == {"claimed": 2}
    claims[1] = claim("t", PREC, "5 ppm", all_rows=2, analysis="t")
    report = run(tmp_path, *TOL, claims, analyses=["t"])
    assert report.columns[PREC] == {"mismatch": 2}


def test_same_analysis_different_values_conflict(tmp_path):
    report = run(tmp_path, *TOL, [
        claim("t1", PREC, "2.2 Da", all_rows=2, analysis="t"),
        claim("t2", PREC, "5 ppm", all_rows=2, analysis="t"),
    ], analyses=["t"])
    assert report.columns[PREC] == {"conflict": 2}
    assert kinds(report) == ["conflict"]


def test_duplicates_skip_claims_that_resolve_to_nothing(tmp_path):
    report = run(tmp_path, *THREE_RUNS, [
        claim("a", CE, "30 NCE", runs=[{"data_file": "missing.raw"}]),
        claim("b", CE, "30 NCE", runs=[{"data_file": "missing.raw"}]),
    ])
    assert report.duplicates == []
    assert kinds(report) == ["unmatched", "unmatched"]


def test_duplicates_need_the_same_basis(tmp_path):
    report = run(tmp_path, *THREE_RUNS, [
        claim("a", CE, "30 NCE", all_rows=3), claim("b", CE, "30 NCE", all_rows=3, basis="inferred"),
    ])
    assert report.duplicates == []


def test_artifact_name_differs_only_warns(tmp_path):
    sdrf = write_sdrf(tmp_path, *THREE_RUNS)
    manifest = write_manifest(tmp_path, sdrf, [claim("ce", CE, "30 NCE", all_rows=3)],
                              artifact="datasets/PXD1/other.sdrf.tsv")
    report = check_scope(sdrf, manifest)
    assert report.exit_code == 0
    assert any("other.sdrf.tsv" in w for w in report.warnings)
    sdrf2 = write_sdrf(tmp_path, *THREE_RUNS)
    report = check_scope(sdrf2, write_manifest(tmp_path, sdrf2, [claim("ce", CE, "30 NCE", all_rows=3)],
                                               artifact="datasets/PXD1/x.sdrf.tsv"))
    assert report.warnings == []


def test_no_scoped_claims_tolerates_unrelated_digest(tmp_path):
    sdrf = write_sdrf(tmp_path, *THREE_RUNS)
    report = check_scope(sdrf, write_manifest(tmp_path, sdrf, [text_claim(CE)], artifact_sha256="0" * 64))
    assert report.exit_code == 0 and not report.scope_checked


def test_acquisition_check_runs_only_when_scope_is_checked(tmp_path):
    columns, rows = copy.deepcopy(TMT)
    rows[1][4] = "23 NCE"
    report = run(tmp_path, columns, rows, [text_claim(CE)])
    assert report.exit_code == 0


def test_acquisition_check_compares_all_occurrences(tmp_path):
    columns = ["source name", DF, LABEL, "comment[instrument]", "comment[instrument]"]
    rows = [["s1", "f.raw", "TMT126", "A", "B"], ["s2", "f.raw", "TMT127", "A", "C"]]
    report = run(tmp_path, columns, rows, [claim("i", "comment[instrument]", "A", all_rows=2)])
    assert kinds(report) == ["acquisition_conflict"]


def test_header_match_is_normalised(tmp_path):
    report = run(tmp_path, *THREE_RUNS, [claim("ce", "Comment[ Collision Energy ]", "30 NCE", all_rows=3,
                                               location="comment[collision energy] all rows")])
    assert report.columns[CE] == {"claimed": 3}


def test_unreadable_inputs_exit_2(tmp_path):
    sdrf = write_sdrf(tmp_path, *THREE_RUNS)
    bad = tmp_path / "bad.json"
    bad.write_text("{not json")
    assert check_scope(sdrf, bad).exit_code == 2
    manifest = write_manifest(tmp_path, sdrf, [claim("ce", CE, "30 NCE", all_rows=3)])
    assert check_scope(tmp_path / "missing.sdrf.tsv", manifest).exit_code == 2


def test_json_output_has_the_report_sections(tmp_path):
    columns, rows = copy.deepcopy(THREE_RUNS)
    rows[1][3] = "23% NCE"
    data = run(tmp_path, columns, rows, [claim("ce", CE, "30 NCE", all_rows=3)]).to_dict()
    assert set(data) >= {"binding", "counts", "columns", "problems", "duplicates", "warnings", "scope_checked"}
    assert data["problems"][0]["rows"] == [2] and data["problems"][0]["claim_ids"] == ["ce"]
    json.dumps(data)


# --- the real PXD026178 example ----------------------------------------------------------------------

def test_pxd026178_example():
    report = check_scope(FIX / "PXD026178.sdrf.tsv", FIX / "PXD026178.evidence.json")
    assert report.binding["status"] == "ok"
    # 19 value columns x 18 rows; data file, file uri and label (54 cells) are identity columns
    assert report.counts["claimed"] == 18
    assert report.counts["context_only"] == 18
    assert report.counts["unclaimed"] == 252
    assert report.counts["sentinel"] == 72
    assert report.context[0]["matching_analyses"] == ["tight"]
    assert report.context[0]["differing_analyses"] == ["biomarker"]
    assert report.problems == [] and report.exit_code == 0


# --- schema --------------------------------------------------------------------------------------------

def _valid_manifest():
    return json.loads((FIX / "PXD026178.evidence.json").read_text())


def test_example_manifest_is_valid():
    assert manifest_errors(_valid_manifest()) == []


# --- CLI -------------------------------------------------------------------------------------------------

def _cli(monkeypatch, *argv: str) -> int:
    from tools.cli import main

    monkeypatch.setattr(sys, "argv", ["tools", *argv])
    with pytest.raises(SystemExit) as exit_info:
        main()
    return exit_info.value.code


def test_cli_manifest_scope_exit_codes(tmp_path, monkeypatch, capsys):
    assert _cli(monkeypatch, "manifest-scope", str(FIX / "PXD026178.sdrf.tsv"),
                str(FIX / "PXD026178.evidence.json")) == 0
    assert "claimed 18" in capsys.readouterr().out

    columns, rows = copy.deepcopy(THREE_RUNS)
    rows[1][3] = "23% NCE"
    sdrf = write_sdrf(tmp_path, columns, rows)
    manifest = write_manifest(tmp_path, sdrf, [claim("ce", CE, "30 NCE", all_rows=3)])
    assert _cli(monkeypatch, "manifest-scope", str(sdrf), str(manifest), "--json") == 1
    assert json.loads(capsys.readouterr().out)["problems"][0]["kind"] == "mismatch"

    manifest = write_manifest(tmp_path, sdrf, INVALID["duplicate id"][1]())
    assert _cli(monkeypatch, "manifest-scope", str(sdrf), str(manifest)) == 2
    assert "already used" in capsys.readouterr().out


def test_cli_digest(tmp_path, monkeypatch, capsys):
    sdrf = FIX / "PXD026178.sdrf.tsv"
    assert _cli(monkeypatch, "digest", str(sdrf)) == 0
    assert capsys.readouterr().out.strip() == _valid_manifest()["artifact_sha256"]
    assert _cli(monkeypatch, "digest", str(tmp_path / "missing.sdrf.tsv")) == 2
    captured = capsys.readouterr()
    assert captured.out == "" and "file not found" in captured.err


# --- review of the implementation ----------------------------------------------------------------

MS2 = "comment[ms2 mass analyzer]"


def test_mixed_analyses_three_cells_without_a_common_analysis(tmp_path):
    """{x,y}, {y,z} and {x,z} overlap pairwise, but no one analysis supports all three cells."""
    columns = ["source name", DF, PREC, FRAG, MS2]
    rows = [["s1", "a.raw", "10 ppm", "0.02 Da", "orbitrap"]]
    claims = [
        claim("px", PREC, "10 ppm", all_rows=1, analysis="x"), claim("py", PREC, "10 ppm", all_rows=1, analysis="y"),
        claim("pz", PREC, "5 ppm", all_rows=1, analysis="z"),
        claim("fy", FRAG, "0.02 Da", all_rows=1, analysis="y"), claim("fz", FRAG, "0.02 Da", all_rows=1, analysis="z"),
        claim("fx", FRAG, "0.5 Da", all_rows=1, analysis="x"),
        claim("ix", MS2, "orbitrap", all_rows=1, analysis="x"), claim("iz", MS2, "orbitrap", all_rows=1, analysis="z"),
        claim("iy", MS2, "ion trap", all_rows=1, analysis="y"),
    ]
    report = run(tmp_path, columns, rows, claims, analyses=["x", "y", "z"])
    assert report.counts["context_only"] == 3
    (problem,) = report.problems
    assert problem.kind == "mixed_analyses" and problem.rows == [1]
    assert problem.details["analyses"] == {PREC: ["x", "y"], FRAG: ["y", "z"], MS2: ["x", "z"]}


def test_repeated_column_two_claims_on_one_occurrence_conflict(tmp_path):
    """Claim b matches no occurrence, so it lands on the only valued one, which claim a matches."""
    report = run(tmp_path, ["source name", DF, MOD, MOD], [["s1", "a.raw", CAM, ""]],
                 [claim("a", MOD, CAM, all_rows=1), claim("b", MOD, OX, all_rows=1)])
    assert report.cells[(1, MOD)] == "conflict"
    assert kinds(report) == ["conflict"]


def test_run_keys_match_after_stripping_whitespace(tmp_path):
    report = run(tmp_path, ["source name", DF, LABEL, CE], [["s1", "a.raw ", " TMT126", "30 NCE"]],
                 [claim("ce", CE, "30 NCE", runs=[{"data_file": " a.raw", "label": "TMT126 "}])])
    assert report.cells[(1, CE)] == "claimed" and report.exit_code == 0
    report = run(tmp_path, ["source name", DF, CE], [["s1", "a.raw", "30 NCE"]],
                 [claim("ce", CE, "30 NCE", runs=[{"data_file": "A.raw"}])])
    assert kinds(report) == ["unmatched"]


def test_claim_on_an_empty_cell_is_a_mismatch(tmp_path):
    columns = ["source name", "assay name", DF, CE]
    report = run(tmp_path, columns, [["s1", "r1", "a.raw", ""], ["s2", "r2", "b.raw", "30 NCE"]],
                 [claim("ce", CE, "30 NCE", runs=[{"data_file": "a.raw"}, {"data_file": "b.raw"}])])
    (problem,) = report.problems
    assert problem.kind == "mismatch" and problem.rows == [1] and "empty" in problem.message
    assert report.columns[CE] == {"claimed": 1}
    assert report.exit_code == 1


def test_runs_of_one_archive_may_differ_in_acquisition(tmp_path):
    acq = "comment[proteomics data acquisition method]"
    columns = ["source name", "assay name", DF, acq, "characteristics[organism]"]
    rows = [["s1", "runA", "all.zip", "DDA", "Homo sapiens"], ["s2", "runB", "all.zip", "DIA", "Homo sapiens"]]
    selectors = [{"data_file": "all.zip", "assay_name": "runA"}, {"data_file": "all.zip", "assay_name": "runB"}]
    report = run(tmp_path, columns, rows, [claim("org", "characteristics[organism]", "Homo sapiens", runs=selectors)])
    assert report.exit_code == 0
    # Without an assay_name selector the file is one run, and its rows must agree.
    report = run(tmp_path, columns, rows, [claim("org", "characteristics[organism]", "Homo sapiens", all_rows=2)])
    assert kinds(report) == ["acquisition_conflict"]


def test_problem_rows_are_unique_and_sorted(tmp_path):
    rows = [["s1", "a.raw", CAM, OX], ["s2", "b.raw", OX, CAM]]
    report = run(tmp_path, ["source name", DF, MOD, MOD], rows,
                 [claim("p", MOD, "NT=Phospho;AC=UNIMOD:21;TA=S,T,Y;MT=Variable", all_rows=2)])
    (problem,) = report.problems
    assert problem.rows == [1, 2]


def test_many_selectors_stay_fast(tmp_path):
    import time

    n = 3000
    rows = [[f"s{i}", f"r{i}", f"f{i}.raw", "30 NCE"] for i in range(n)]
    claims = [claim("all", CE, "30 NCE", runs=[{"data_file": f"f{i}.raw"} for i in range(n)])]
    claims += [claim(f"c{i}", CE, "30 NCE", runs=[{"data_file": f"f{i}.raw"}]) for i in range(n)]
    start = time.perf_counter()
    report = run(tmp_path, ["source name", "assay name", DF, CE], rows, claims)
    assert report.counts["claimed"] == n
    assert time.perf_counter() - start < 3  # quadratic selection took several seconds here
