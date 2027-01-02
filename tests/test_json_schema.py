"""Tests for the evidence-manifest and review-report JSON Schemas and their stdlib validator."""

from __future__ import annotations

import copy
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

from tools import json_schema, review_gate
from tools.json_schema import (
    ERROR_CLASSES,
    SCHEMAS,
    check_supported,
    load_schema,
    manifest_errors,
    schema_errors,
)
from tools.review_gate import (
    REQUIRED_CHECKS,
    ReviewGateError,
    artifact_digest,
    report_schema_errors,
    run_cli,
    validate_report,
)

REPO = Path(__file__).resolve().parent.parent
CONTRACT = REPO / "skills" / "sdrf-adversarial-review" / "references" / "review-contract.md"


def _contract_examples() -> list[tuple[str, dict]]:
    blocks = re.findall(r"```json\n(.*?)```", CONTRACT.read_text(encoding="utf-8"), flags=re.DOTALL)
    examples = [json.loads(block) for block in blocks]
    return [("review-report" if "verdict" in e else "evidence-manifest", e) for e in examples]


CONTRACT_EXAMPLES = _contract_examples()
EXAMPLES = {
    "evidence-manifest": next(e for kind, e in CONTRACT_EXAMPLES if kind == "evidence-manifest"),
    "review-report": next(e for kind, e in CONTRACT_EXAMPLES if e.get("verdict") == "PASS"),
}


def _manifest() -> dict:
    return copy.deepcopy(EXAMPLES["evidence-manifest"])


def _scoped_manifest() -> dict:
    """The contract example plus every optional field the manifest-scope pilot added."""
    manifest = _manifest()
    source_id = manifest["sources"][0]["id"]
    manifest["artifact_sha256"] = "a" * 64
    manifest["sources"][0]["sha256"] = "b" * 64
    manifest["analyses"] = [{"id": "tight", "description": "Tight Absolute Mass branch"}]
    manifest["claims"][0].update(
        id="instrument",
        location="comment[instrument], all runs",
        locators={source_id: "file header"},
        scope={"column": "comment[instrument]", "all_rows": True, "expected_rows": 4, "basis": "direct"},
    )
    manifest["claims"].append({
        "id": "precursor-tol", "location": "comment[precursor mass tolerance] for run1.raw", "value": "2.2 Da",
        "source_ids": [source_id], "evidence": "e",
        "scope": {"column": "comment[precursor mass tolerance]", "analysis": "tight", "basis": "inferred",
                  "runs": [{"data_file": "run1.raw"}, {"data_file": "run2.raw", "label": "TMT127N"},
                           {"data_file": "run3.raw", "all_labels": True},
                           {"data_file": "all.zip", "assay_name": "run 4"}]},
    })
    return manifest


def _report() -> dict:
    return copy.deepcopy(EXAMPLES["review-report"])


def _failing_report() -> dict:
    report = _report()
    report["verdict"] = "FAIL"
    report["checks"]["omission_safety"]["status"] = "fail"
    report["findings"][0]["severity"] = "blocker"
    return report


def _without(doc: dict, *path: str) -> dict:
    target = doc
    for key in path[:-1]:
        target = target[key]
    del target[path[-1]]
    return doc


def _with(doc: dict, value, *path) -> dict:
    target = doc
    for key in path[:-1]:
        target = target[key]
    target[path[-1]] = value
    return doc


BAD_MANIFESTS = {
    "no sources": lambda: _without(_manifest(), "sources"),
    "empty sources": lambda: _with(_manifest(), [], "sources"),
    "no claims": lambda: _without(_manifest(), "claims"),
    "blank dataset": lambda: _with(_manifest(), "  ", "dataset"),
    "wrong schema version": lambda: _with(_manifest(), 2, "schema_version"),
    "boolean schema version": lambda: _with(_manifest(), True, "schema_version"),
    "source without location": lambda: _without(_manifest(), "sources", 0, "location"),
    "claim without evidence": lambda: _without(_manifest(), "claims", 0, "evidence"),
    "source_ids not a list": lambda: _with(_manifest(), "pride", "claims", 0, "source_ids"),
    "claim without sources": lambda: _with(_manifest(), [], "claims", 0, "source_ids"),
    "limitation not a string": lambda: _with(_manifest(), [None], "limitations"),
    "uppercase artifact digest": lambda: _with(_scoped_manifest(), "A" * 64, "artifact_sha256"),
    "short source digest": lambda: _with(_scoped_manifest(), "b" * 63, "sources", 0, "sha256"),
    "analysis without description": lambda: _without(_scoped_manifest(), "analyses", 0, "description"),
    "blank claim id": lambda: _with(_scoped_manifest(), " ", "claims", 0, "id"),
    "locator not a string": lambda: _with(_scoped_manifest(), 1, "claims", 0, "locators", "x"),
    "scope without column": lambda: _without(_scoped_manifest(), "claims", 0, "scope", "column"),
    "scope without basis": lambda: _without(_scoped_manifest(), "claims", 0, "scope", "basis"),
    "unknown scope key": lambda: _with(_scoped_manifest(), "1-3", "claims", 0, "scope", "rows"),
    "all_rows false": lambda: _with(_scoped_manifest(), False, "claims", 0, "scope", "all_rows"),
    "expected_rows zero": lambda: _with(_scoped_manifest(), 0, "claims", 0, "scope", "expected_rows"),
    "expected_rows float": lambda: _with(_scoped_manifest(), 4.5, "claims", 0, "scope", "expected_rows"),
    "empty runs": lambda: _with(_scoped_manifest(), [], "claims", 1, "scope", "runs"),
    "run without data_file": lambda: _without(_scoped_manifest(), "claims", 1, "scope", "runs", 0, "data_file"),
    "unknown run key": lambda: _with(_scoped_manifest(), "x", "claims", 1, "scope", "runs", 0, "channel"),
    "all_labels false": lambda: _with(_scoped_manifest(), False, "claims", 1, "scope", "runs", 2, "all_labels"),
}

BAD_REPORTS = {
    "unknown verdict": lambda: _with(_report(), "MAYBE", "verdict"),
    "PASS with a failed check": lambda: _with(_report(), "fail", "checks", "spec_compliance", "status"),
    "unknown check status": lambda: _with(_report(), "skipped", "checks", "file_mapping", "status"),
    "no digest": lambda: _without(_report(), "artifact_sha256"),
    "blank summary": lambda: _with(_report(), "", "summary"),
    "not independent": lambda: _with(_report(), False, "reviewer_context", "independent"),
    "omission safety missing": lambda: _without(_report(), "checks", "omission_safety"),
    "omission safety waived": lambda: _with(
        _report(), "not_applicable", "checks", "omission_safety", "status"
    ),
    "check without evidence": lambda: _without(_report(), "checks", "file_mapping", "evidence"),
    "important finding": lambda: _with(_report(), "important", "findings", 0, "severity"),
    "finding without location": lambda: _without(_report(), "findings", 0, "location"),
    "findings not a list": lambda: _with(_report(), {}, "findings"),
    "blank evidence manifest path": lambda: _with(_report(), " ", "evidence_manifest"),
    "null evidence manifest path": lambda: _with(_report(), None, "evidence_manifest"),
    "confidence above 1": lambda: _with(_report(), 1.5, "confidence"),
    "boolean confidence": lambda: _with(_report(), True, "confidence"),
    "coverage without deposited runs": lambda: _with(_report(), {"matched_runs": 3}, "coverage"),
    "negative matched runs": lambda: _with(_report(), {"deposited_runs": 3, "matched_runs": -1}, "coverage"),
}


@pytest.mark.parametrize("name", sorted(SCHEMAS))
def test_schema_is_valid_draft_2020_12(name):
    jsonschema = pytest.importorskip("jsonschema")
    jsonschema.Draft202012Validator.check_schema(load_schema(name))


@pytest.mark.parametrize("name,example", CONTRACT_EXAMPLES)
def test_contract_example_is_valid(name, example):
    assert schema_errors(load_schema(name), example) == []


def test_failing_report_is_valid_but_never_approved():
    report = _failing_report()
    assert report_schema_errors(report) == []
    with pytest.raises(ReviewGateError, match="verdict must be PASS"):
        validate_report(report, report["artifact"], report["artifact_sha256"])


@pytest.mark.parametrize("case", sorted(BAD_MANIFESTS))
def test_bad_manifest_is_rejected(case):
    assert schema_errors(load_schema("evidence-manifest"), BAD_MANIFESTS[case]())


@pytest.mark.parametrize("case", sorted(BAD_REPORTS))
def test_bad_report_is_rejected(case):
    assert report_schema_errors(BAD_REPORTS[case]())


@pytest.mark.parametrize(
    "name,factory",
    [("evidence-manifest", f) for f in BAD_MANIFESTS.values()]
    + [("review-report", f) for f in BAD_REPORTS.values()]
    + [(name, lambda name=name: copy.deepcopy(EXAMPLES[name])) for name in sorted(EXAMPLES)]
    + [("evidence-manifest", _scoped_manifest)]
    + [("provenance-record", lambda: _provenance_record())]
    + [("review-report", _failing_report)],
)
def test_validator_agrees_with_reference_implementation(name, factory):
    jsonschema = pytest.importorskip("jsonschema")
    document = factory()
    reference = jsonschema.Draft202012Validator(load_schema(name)).is_valid(document)
    assert (schema_errors(load_schema(name), document) == []) == reference


def test_report_severity_is_case_insensitive():
    report = _with(_report(), "Minor", "findings", 0, "severity")
    assert report_schema_errors(report) == []


def test_required_checks_come_from_the_schema():
    assert REQUIRED_CHECKS["omission_safety"] == {"pass"}
    assert REQUIRED_CHECKS["file_mapping"] == {"pass", "not_applicable"}
    assert set(REQUIRED_CHECKS) == set(EXAMPLES["review-report"]["checks"])


def test_unsupported_keyword_is_refused_at_any_depth():
    schema = {"type": "object", "properties": {"a": {"type": "array", "items": {"format": "uri"}}}}
    with pytest.raises(ValueError, match=r"properties\.a\.items: format"):
        check_supported(schema)


@pytest.mark.parametrize(
    "schema,message",
    [({"then": {"type": "string"}}, "'then' without 'if'"), ({"type": "date"}, "Unsupported type")],
)
def test_schema_shapes_the_validator_cannot_honour_are_refused(schema, message):
    with pytest.raises(ValueError, match=message):
        check_supported(schema)


def test_manifest_claim_must_cite_a_defined_source():
    manifest = _with(_manifest(), ["pride", "supplement"], "claims", 0, "source_ids")
    assert schema_errors(load_schema("evidence-manifest"), manifest) == []
    assert manifest_errors(manifest) == [
        "claims[0].source_ids cites 'supplement', which is not in sources[].id"
    ]


def test_float_schema_version_equals_integer():
    assert schema_errors({"const": 1}, 1.0) == []
    assert schema_errors({"const": 1}, True)


def test_review_gate_runs_as_a_plain_script(tmp_path):
    # The Stop hook runs the file directly; -S keeps an editable install off sys.path.
    proc = subprocess.run(
        [sys.executable, "-S", str(REPO / "tools" / "review_gate.py"), "--help"],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr


def _git_repo_with_sdrf(root: Path) -> Path:
    for args in (["init", "-q"], ["config", "user.email", "t@example.org"], ["config", "user.name", "T"]):
        subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True)
    artifact = root / "PXD000001.sdrf.tsv"
    artifact.write_text("source name\tassay name\ns1\trun1\n", encoding="utf-8")
    return artifact


def test_script_mode_never_loads_a_shadowing_tools_package(tmp_path):
    shadow = tmp_path / "shadow" / "tools"
    shadow.mkdir(parents=True)
    (shadow / "__init__.py").write_text("", encoding="utf-8")
    (shadow / "json_schema.py").write_text(
        "def load_schema(name):\n    return {}\n\n"
        "def schema_errors(schema, instance, path=''):\n    return []\n",
        encoding="utf-8",
    )
    repo = tmp_path / "repo"
    repo.mkdir()
    artifact = _git_repo_with_sdrf(repo)
    report = _with(_report(), False, "reviewer_context", "independent")
    report.update(artifact=artifact.name, artifact_sha256=artifact_digest(artifact))
    report_path = tmp_path / "report.json"
    report_path.write_text(json.dumps(report), encoding="utf-8")

    proc = subprocess.run(
        [sys.executable, "-S", str(REPO / "tools" / "review_gate.py"), "approve", artifact.name,
         "--report", str(report_path), "--reviewer", "r", "--cwd", str(repo)],
        cwd=tmp_path,
        env={"PATH": "/usr/bin:/bin", "PYTHONPATH": str(shadow.parent), "HOME": str(tmp_path)},
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 2, proc.stdout + proc.stderr
    assert "independent must be true" in proc.stderr


@pytest.fixture
def missing_report_schema(tmp_path, monkeypatch):
    monkeypatch.setitem(json_schema.SCHEMAS, "review-report", tmp_path / "missing.schema.json")
    review_gate.report_schema.cache_clear()
    yield
    review_gate.report_schema.cache_clear()


def test_missing_schema_fails_approval_but_not_the_gate(tmp_path, missing_report_schema):
    artifact = _git_repo_with_sdrf(tmp_path)
    report = _report()
    report.update(artifact=artifact.name, artifact_sha256=artifact_digest(artifact))
    report_path = tmp_path / "report.json"
    report_path.write_text(json.dumps(report), encoding="utf-8")

    assert run_cli(["gate", "--cwd", str(tmp_path)]) == 1
    assert run_cli(["approve", artifact.name, "--report", str(report_path),
                    "--reviewer", "r", "--cwd", str(tmp_path)]) == 2
    with pytest.raises(ReviewGateError, match="Cannot load the review report schema"):
        validate_report(report, report["artifact"], report["artifact_sha256"])


def _cli(monkeypatch, *argv: str) -> int:
    from tools.cli import main

    monkeypatch.setattr(sys, "argv", ["tools", "schema-check", *argv])
    with pytest.raises(SystemExit) as exit_info:
        main()
    return exit_info.value.code


def test_error_classes_agree_everywhere():
    """The ids are stated once in code and repeated in two schemas and the reviewer's table, in the same order."""
    report = load_schema("review-report")["properties"]["findings"]["items"]["properties"]["error_class"]
    entry = load_schema("provenance-record")["properties"]["entries"]["items"]["properties"]
    record = entry["review"]["properties"]["findings"]["items"]["properties"]["error_class"]
    contract = CONTRACT.read_text(encoding="utf-8")
    table = contract.split("### Error class of a finding", 1)[1].split("## Provenance record", 1)[0]
    ids = [line.split("`")[1] for line in table.splitlines() if line.startswith("| `") and "error_class" not in line]
    assert report["enum"] == record["enum"] == ids == list(ERROR_CLASSES)


def test_report_with_unknown_error_class_is_refused():
    report = _report()
    report["findings"] = [{"severity": "minor", "category": "c", "location": "l", "message": "m", "evidence": "e",
                           "error_class": "source-order"}]
    assert any("error_class" in e for e in schema_errors(load_schema("review-report"), report))


def test_cli_schema_check_warns_on_a_finding_without_error_class(tmp_path, monkeypatch, capsys):
    report = _report()
    path = tmp_path / "report.json"
    path.write_text(json.dumps(report), encoding="utf-8")
    assert _cli(monkeypatch, str(path)) == 0
    assert "warning" not in capsys.readouterr().out
    del report["findings"][0]["error_class"]
    path.write_text(json.dumps(report), encoding="utf-8")
    assert _cli(monkeypatch, str(path)) == 0  # older reports stay valid
    assert "warning: findings[0] has no error_class (one of: record, " in capsys.readouterr().out
    del report["summary"]
    path.write_text(json.dumps(report), encoding="utf-8")
    assert _cli(monkeypatch, str(path)) == 1  # the problems first
    assert "error_class" not in capsys.readouterr().out


def test_cli_schema_check_accepts_valid_manifest(tmp_path, monkeypatch, capsys):
    path = tmp_path / "PXD000001.evidence.json"
    path.write_text(json.dumps(_manifest()), encoding="utf-8")
    assert _cli(monkeypatch, str(path)) == 0
    assert "valid evidence-manifest" in capsys.readouterr().out


def test_cli_schema_check_lists_problems(tmp_path, monkeypatch, capsys):
    path = tmp_path / "report.json"
    path.write_text(json.dumps(BAD_REPORTS["not independent"]()), encoding="utf-8")
    assert _cli(monkeypatch, str(path)) == 1
    out = capsys.readouterr().out
    assert "against the review-report schema" in out
    assert "reviewer_context.independent must be true" in out


def test_cli_schema_check_reports_unknown_source_ids(tmp_path, monkeypatch, capsys):
    path = tmp_path / "PXD000001.evidence.json"
    path.write_text(json.dumps(_with(_manifest(), ["nope"], "claims", 0, "source_ids")), encoding="utf-8")
    assert _cli(monkeypatch, str(path), "--schema", "evidence-manifest") == 1
    assert "cites 'nope'" in capsys.readouterr().out


@pytest.mark.parametrize("name", sorted(SCHEMAS))
def test_cli_schema_check_prints_schema(name, monkeypatch, capsys):
    assert _cli(monkeypatch, "--print-schema", name) == 0
    assert json.loads(capsys.readouterr().out) == load_schema(name)


def test_cli_print_schema_refuses_a_file_argument(monkeypatch):
    assert _cli(monkeypatch, "--print-schema", "evidence-manifest", "x.json") == 2


def test_optional_confidence_and_coverage_are_valid():
    report = _with(_report(), 0.9, "confidence")
    report = _with(report, {"deposited_runs": 4, "matched_runs": 4, "fraction": 1.0, "missing": []}, "coverage")
    assert schema_errors(load_schema("review-report"), report) == []


def test_scoped_manifest_is_valid():
    assert manifest_errors(_scoped_manifest()) == []


def test_scope_description_says_new_keys_need_a_version_bump():
    scope = load_schema("evidence-manifest")["properties"]["claims"]["items"]["properties"]["scope"]
    assert scope["additionalProperties"] is False
    assert "schema_version bump" in scope["description"]


# Rules manifest_errors checks beyond the schema: (expected message, manifest)
SCOPE_RULES = {
    "duplicate claim id": (
        "claims[1].id 'instrument' is already used by claims[0]",
        lambda: _with(_scoped_manifest(), "instrument", "claims", 1, "id"),
    ),
    "duplicate id among unscoped claims": (
        "claims[1].id 'x' is already used by claims[0]",
        lambda: _without(_with(_with(_scoped_manifest(), "x", "claims", 0, "id"), "x", "claims", 1, "id"),
                         "claims", 1, "scope"),
    ),
    "scoped claim without id": (
        "claims[0].id is required when the claim has scope",
        lambda: _without(_scoped_manifest(), "claims", 0, "id"),
    ),
    "both selectors": (
        "claims[1].scope needs exactly one of all_rows or runs",
        lambda: _with(_with(_scoped_manifest(), True, "claims", 1, "scope", "all_rows"), 4,
                      "claims", 1, "scope", "expected_rows"),
    ),
    "no selector": (
        "claims[1].scope needs exactly one of all_rows or runs",
        lambda: _without(_scoped_manifest(), "claims", 1, "scope", "runs"),
    ),
    "all_rows without expected_rows": (
        "claims[0].scope.expected_rows is required with all_rows",
        lambda: _without(_scoped_manifest(), "claims", 0, "scope", "expected_rows"),
    ),
    "expected_rows with runs": (
        "claims[1].scope.expected_rows is allowed only with all_rows",
        lambda: _with(_scoped_manifest(), 4, "claims", 1, "scope", "expected_rows"),
    ),
    "label and all_labels": (
        "claims[1].scope.runs[2] has both label and all_labels",
        lambda: _with(_scoped_manifest(), "TMT126", "claims", 1, "scope", "runs", 2, "label"),
    ),
    "undeclared analysis": (
        "claims[1].scope.analysis 'tigth' is not declared in analyses[].id",
        lambda: _with(_scoped_manifest(), "tigth", "claims", 1, "scope", "analysis"),
    ),
    "duplicate analysis id": (
        "analyses[1].id 'tight' is not unique",
        lambda: _with(_scoped_manifest(), [{"id": "tight", "description": "a"}, {"id": "tight", "description": "b"}],
                      "analyses"),
    ),
    "no digest": (
        "artifact_sha256 is required when a claim has scope",
        lambda: _without(_scoped_manifest(), "artifact_sha256"),
    ),
    "location names another column": (
        "claims[0].scope.column 'comment[instrument]' does not occur in its location",
        lambda: _with(_scoped_manifest(), "comment[fragment mass tolerance], all runs", "claims", 0, "location"),
    ),
    "locator key not cited, unscoped claim": (
        "claims[1].locators has key 'paper', which is not in this claim's source_ids",
        lambda: _with(_without(_scoped_manifest(), "claims", 1, "scope"), {"paper": "Table 1"}, "claims", 1, "locators"),
    ),
}


@pytest.mark.parametrize("case", sorted(SCOPE_RULES))
def test_scope_rules_beyond_the_schema(case):
    expected, factory = SCOPE_RULES[case]
    manifest = factory()
    assert schema_errors(load_schema("evidence-manifest"), manifest) == []
    errors = manifest_errors(manifest)
    assert len(errors) == 1 and errors[0].startswith(expected), errors


def test_location_match_uses_the_coverage_normaliser():
    manifest = _with(_scoped_manifest(), "Comment[ Instrument ] all runs", "claims", 0, "location")
    assert manifest_errors(manifest) == []


def test_unscoped_manifest_needs_no_digest_or_ids():
    assert manifest_errors(_manifest()) == []


# --- allOf, else and boolean schemas (used by the provenance record) -------------------------------

def test_else_and_all_of_and_boolean_schemas():
    schema = {
        "type": "object",
        "allOf": [
            {"if": {"properties": {"step": {"const": "review"}}, "required": ["step"]},
             "then": {"required": ["review"]}, "else": {"properties": {"review": False}}},
            {"properties": {"note": True}},
        ],
    }
    check_supported(schema)
    assert schema_errors(schema, {"step": "review", "review": {}}) == []
    assert schema_errors(schema, {"step": "review"}) == ["review is required"]
    assert schema_errors(schema, {"step": "annotate", "review": {}}) == ["review is not allowed"]
    assert schema_errors(schema, {"step": "annotate", "note": 1}) == []


def test_else_without_if_is_refused():
    with pytest.raises(ValueError, match="'else' without 'if'"):
        check_supported({"else": {"type": "string"}})
    with pytest.raises(ValueError, match=r"allOf\[0\]: format"):
        check_supported({"allOf": [{"format": "uri"}]})


def _provenance_record() -> dict:
    digest = "a" * 64
    return {
        "schema_version": 1, "dataset": "PXD000001", "artifact": "PXD000001.sdrf.tsv",
        "entries": [{
            "index": 0, "step": "annotate", "recorded_at": "2026-12-21T10:00:00Z",
            "actor": {"kind": "agent", "name": "sdrf-annotate", "model": "unknown", "role": "producer"},
            "sha256_before": None, "sha256_after": digest,
        }],
    }


def test_cli_schema_check_detects_a_provenance_record(tmp_path, monkeypatch, capsys):
    path = tmp_path / "PXD000001.provenance.json"
    path.write_text(json.dumps(_provenance_record()), encoding="utf-8")
    assert _cli(monkeypatch, str(path)) == 0
    assert "valid provenance-record" in capsys.readouterr().out
    record = _provenance_record()
    record["entries"][0]["index"] = 3
    path.write_text(json.dumps(record), encoding="utf-8")
    assert _cli(monkeypatch, str(path), "--schema", "provenance-record") == 1
    assert "must be numbered" in capsys.readouterr().out


def test_annotate_step_9_5_names_the_manifest_schema(tmp_path, monkeypatch, capsys):
    # schema-check picks a schema from the document: a completeness report saved as the manifest
    # passes as a valid completeness report unless the check names the manifest schema
    from pathlib import Path
    root = Path(__file__).resolve().parent.parent
    skill = (root / "skills/sdrf-annotate/SKILL.md").read_text(encoding="utf-8")
    assert "sdrf-tools schema-check --schema evidence-manifest <PXD>.evidence.json" in skill
    contract = (root / "skills/sdrf-adversarial-review/references/review-contract.md").read_text(encoding="utf-8")
    assert "sdrf-tools schema-check --schema evidence-manifest <PXD>.evidence.json" in contract
    path = tmp_path / "PXD000001.evidence.json"
    path.write_text(json.dumps({"schema_version": 1, "metric_version": "completeness/1", "formula": "f",
                                "reports": []}), encoding="utf-8")
    assert _cli(monkeypatch, str(path)) == 0  # auto-detected as a completeness report
    assert _cli(monkeypatch, str(path), "--schema", "evidence-manifest") == 1


# --- claims[].conflict and uncertainties (issue #249) ---

def _conflict_manifest() -> dict:
    """The contract example with a resolved instrument conflict between the raw header and the archive."""
    manifest = _manifest()
    manifest["sources"].append({"id": "raw", "kind": "raw-file", "location": "ftp://example/run1.raw"})
    manifest["claims"].append({
        "id": "instrument",
        "location": "comment[instrument] rows 1-12",
        "value": "NT=Q Exactive HF-X;AC=MS:1002877",
        "source_ids": ["raw", "pride"],
        "evidence": "Raw header names Q Exactive HF-X; PRIDE lists Q Exactive HF.",
        "conflict": {
            "observations": [
                {"source_id": "raw", "locator": "run1.raw header", "value": "Q Exactive HF-X"},
                {"source_id": "pride", "locator": "instruments", "value": "Q Exactive HF"},
            ],
            "chosen": "NT=Q Exactive HF-X;AC=MS:1002877",
            "rejected": [{"source_id": "pride", "value": "Q Exactive HF"}],
            "rule": "acquisition",
            "status": "resolved",
        },
    })
    manifest["uncertainties"] = [
        {"column": "factor value[disease]", "reason": "group read from file names", "candidate_sources": ["paper"]}
    ]
    return manifest


def _conflict(manifest: dict) -> dict:
    return manifest["claims"][-1]["conflict"]


def test_conflict_manifest_is_valid_without_warnings():
    manifest = _conflict_manifest()
    assert manifest_errors(manifest) == []
    assert json_schema.manifest_warnings(manifest) == []


def test_manifest_without_conflicts_has_no_warnings():
    assert json_schema.manifest_warnings(_manifest()) == []
    assert json_schema.manifest_warnings(_scoped_manifest()) == []


def test_conflict_validator_agrees_with_reference_implementation():
    jsonschema = pytest.importorskip("jsonschema")
    validator = jsonschema.Draft202012Validator(load_schema("evidence-manifest"))
    schema = load_schema("evidence-manifest")
    for document in (_conflict_manifest(), _with(_conflict_manifest(), [], "claims", -1, "conflict", "observations")):
        assert (schema_errors(schema, document) == []) == validator.is_valid(document)


@pytest.mark.parametrize("mutate,message", [
    (lambda c: c.update(observations=c["observations"][:1]), "observations must have at least 2 item(s)"),
    (lambda c: c.pop("status"), "conflict.status is required"),
    (lambda c: c.update(status="open"), "conflict.status must be one of"),
    (lambda c: c.update(reason="x"), "conflict.reason is not allowed"),
    (lambda c: c["observations"][0].pop("value"), "observations[0].value is required"),
    (lambda c: c["rejected"][0].update(why="x"), "rejected[0].why is not allowed"),
])
def test_conflict_shape_is_checked(mutate, message):
    manifest = _conflict_manifest()
    mutate(_conflict(manifest))
    assert any(message in error for error in manifest_errors(manifest)), manifest_errors(manifest)


@pytest.mark.parametrize("mutate,message", [
    (lambda c: c["observations"][1].update(source_id="paper"),
     "observations[1].source_id 'paper' is not in this claim's source_ids"),
    (lambda c: c["rejected"][0].update(source_id="raw2"),
     "rejected[0].source_id 'raw2' is not in this conflict's observations"),
    (lambda c: c.update(chosen="Q Exactive HF"), "chosen 'Q Exactive HF' differs from the claim's value"),
    (lambda c: c.pop("rule"), "rule is required when the observations differ"),
    (lambda c: c.pop("rejected"), "rejected is required when the observations differ and status is resolved"),
    (lambda c: c.update(rejected=[]), "rejected is required when the observations differ and status is resolved"),
])
def test_conflict_cross_references_are_errors(mutate, message):
    manifest = _conflict_manifest()
    mutate(_conflict(manifest))
    assert any(message in error for error in manifest_errors(manifest)), manifest_errors(manifest)


def test_chosen_ignores_case_and_whitespace():
    manifest = _conflict_manifest()
    _conflict(manifest)["chosen"] = "  nt=q exactive  HF-X;AC=MS:1002877 "
    assert manifest_errors(manifest) == []


def test_agreeing_observations_need_no_rule_but_warn():
    manifest = _conflict_manifest()
    conflict = _conflict(manifest)
    conflict["observations"][1]["value"] = "q exactive  hf-x"
    del conflict["rule"], conflict["rejected"]
    assert manifest_errors(manifest) == []
    assert json_schema.manifest_warnings(manifest) == [
        "claims[1].conflict: all observations give the same value, so there is no conflict to record"
    ]


def test_unknown_rule_is_a_warning_not_an_error():
    manifest = _conflict_manifest()
    _conflict(manifest)["rule"] = "newest-wins"
    assert manifest_errors(manifest) == []
    assert json_schema.manifest_warnings(manifest) == [
        "claims[1].conflict.rule 'newest-wins' is not one of: " + ", ".join(json_schema.CONFLICT_RULES)
    ]


def test_rule_ids_are_documented_in_the_skill():
    text = (REPO / "skills" / "sdrf-annotate" / "references" / "gather-context.md").read_text(encoding="utf-8")
    for rule in json_schema.CONFLICT_RULES:
        assert f"`{rule}`" in text, rule


def test_acquisition_ranks_paper_and_protocol_equally():
    # Measured on comment[instrument]: the table, the rule text and the PRIDE note must state one order.
    order = "raw-file header > paper Methods = archive protocols"
    text = (REPO / "skills" / "sdrf-annotate" / "references" / "gather-context.md").read_text(encoding="utf-8")
    [row] = [line for line in text.splitlines() if line.startswith("| Acquisition |")]
    assert order in row
    assert order in json_schema.CONFLICT_RULES["acquisition"]
    assert "raw-file header > paper Methods = PRIDE protocols > PRIDE fields" in text


def _unresolved(manifest: dict, value: str) -> dict:
    manifest["claims"][-1]["value"] = value
    conflict = _conflict(manifest)
    conflict.update(status="unresolved", chosen=value)
    del conflict["rejected"]
    return manifest


def test_unresolved_conflict_with_a_reserved_word_is_quiet():
    manifest = _unresolved(_conflict_manifest(), "not available")
    assert manifest_errors(manifest) == []
    assert json_schema.manifest_warnings(manifest) == []


def test_unresolved_conflict_with_a_value_warns_unless_flagged():
    manifest = _unresolved(_conflict_manifest(), "NT=Q Exactive HF;AC=MS:1002523")
    assert manifest_errors(manifest) == []
    [warning] = json_schema.manifest_warnings(manifest)
    assert "is unresolved" in warning and "'comment[instrument]'" in warning
    flagged_limitation = copy.deepcopy(manifest)
    flagged_limitation["limitations"].append("Comment [instrument]: raw header and PRIDE disagree")
    assert json_schema.manifest_warnings(flagged_limitation) == []
    flagged_uncertainty = copy.deepcopy(manifest)
    flagged_uncertainty["uncertainties"].append({"column": "comment[instrument]", "reason": "HF or HF-X"})
    assert json_schema.manifest_warnings(flagged_uncertainty) == []


def test_unresolved_conflict_reads_the_column_from_scope():
    manifest = _unresolved(_conflict_manifest(), "x")
    manifest["claims"][-1]["location"] = "instrument for all runs"
    manifest["claims"][-1]["scope"] = {"column": "comment[instrument]", "all_rows": True, "expected_rows": 12,
                                       "basis": "direct"}
    manifest["artifact_sha256"] = "a" * 64
    manifest["uncertainties"].append({"column": "comment[instrument]", "reason": "HF or HF-X"})
    assert [e for e in manifest_errors(manifest) if "conflict" in e] == []
    assert json_schema.manifest_warnings(manifest) == []


def test_unresolved_conflict_with_differing_values_still_needs_a_rule():
    manifest = _unresolved(_conflict_manifest(), "not available")
    del _conflict(manifest)["rule"]
    assert manifest_errors(manifest) == ["claims[1].conflict.rule is required when the observations differ"]


@pytest.mark.parametrize("entry,message", [
    ({"reason": "r"}, "uncertainties[0].column is required"),
    ({"column": " "}, "uncertainties[0].column must not be blank"),
    ({"column": "c", "candidate_sources": ["paper", " "]}, "candidate_sources[1] must not be blank"),
    ({"column": "c", "candidate_sources": 3}, "candidate_sources must be an array or string"),
    (" ", "uncertainties[0] must not be blank"),
    (7, "uncertainties[0] must be an object or string"),
])
def test_uncertainties_shape(entry, message):
    manifest = _with(_manifest(), [entry], "uncertainties")
    assert any(message in error for error in manifest_errors(manifest)), manifest_errors(manifest)


def test_uncertainties_may_omit_candidate_sources():
    assert manifest_errors(_with(_manifest(), [{"column": "c", "reason": "r"}], "uncertainties")) == []


@pytest.mark.parametrize("entry", [
    # Shapes found in published manifests of sdrf-annotated-datasets (e4d4c7d): 354 of 1993 manifests use one.
    {"column": "comment[instrument]", "reason": "r", "candidate_sources": "instrument methods in the RAW files"},
    "Carbamidomethyl (C) is annotated as Variable because both sources say variable; a reviewer may prefer Fixed.",
    {"column": "comment[instrument]", "status": "resolved", "resolution": "read the RAW headers"},
    {"column": "characteristics[disease]", "conflict": "two panels fit", "why_unresolved": "no table",
     "sdrf_value": "not available", "candidate_sources": "Table 1"},
])
def test_published_uncertainty_shapes_stay_valid(entry):
    manifest = _with(_conflict_manifest(), [entry], "uncertainties")
    assert manifest_errors(manifest) == []
    json_schema.manifest_warnings(_unresolved(manifest, "x"))  # a string entry must not break the warnings


def test_warnings_skip_a_manifest_with_schema_errors():
    manifest = _conflict_manifest()
    _conflict(manifest)["rule"] = "newest-wins"
    del manifest["claims"][-1]["evidence"]
    assert manifest_errors(manifest)
    assert json_schema.manifest_warnings(manifest) == []


def test_cli_schema_check_prints_conflict_warnings(tmp_path, monkeypatch, capsys):
    manifest = _conflict_manifest()
    _conflict(manifest)["rule"] = "newest-wins"
    path = tmp_path / "PXD000001.evidence.json"
    path.write_text(json.dumps(manifest), encoding="utf-8")
    assert _cli(monkeypatch, str(path)) == 0
    out = capsys.readouterr().out
    assert "warning: claims[1].conflict.rule 'newest-wins'" in out
    assert "valid evidence-manifest" in out


def test_cli_schema_check_fails_on_conflict_errors(tmp_path, monkeypatch, capsys):
    manifest = _conflict_manifest()
    _conflict(manifest)["chosen"] = "Q Exactive HF"
    path = tmp_path / "PXD000001.evidence.json"
    path.write_text(json.dumps(manifest), encoding="utf-8")
    assert _cli(monkeypatch, str(path), "--schema", "evidence-manifest") == 1
    assert "differs from the claim's value" in capsys.readouterr().out


def test_gather_context_conflict_example_is_valid():
    text = (REPO / "skills" / "sdrf-annotate" / "references" / "gather-context.md").read_text(encoding="utf-8")
    section = text.split("### 1.6 ", 1)[1]
    claim = json.loads(re.search(r"```json\n(.*?)```", section, flags=re.DOTALL).group(1))
    manifest = _manifest()
    manifest["sources"].append({"id": "raw", "kind": "raw-file", "location": "run1.raw"})
    manifest["claims"].append(claim)
    assert manifest_errors(manifest) == []
    assert json_schema.manifest_warnings(manifest) == []


def test_review_contract_links_the_conflict_section():
    text = CONTRACT.read_text(encoding="utf-8")
    assert "gather-context.md#16-record-every-disagreement-between-sources-as-a-conflict" in text


@pytest.mark.parametrize("rejected,message", [
    ({"source_id": "pride", "value": "Orbitrap Fusion"}, "rejected[0].value 'Orbitrap Fusion' is not what observations give for 'pride'"),
    ({"source_id": "raw", "value": "NT=Q Exactive HF-X;AC=MS:1002877"}, "is not what observations give for 'raw'"),
])
def test_rejected_must_repeat_an_observation(rejected, message):
    manifest = _conflict_manifest()
    _conflict(manifest)["rejected"] = [rejected]
    assert any(message in error for error in manifest_errors(manifest)), manifest_errors(manifest)


def test_rejected_cannot_be_the_chosen_value():
    manifest = _conflict_manifest()
    conflict = _conflict(manifest)
    conflict["observations"][0]["value"] = conflict["chosen"]
    conflict["rejected"] = [{"source_id": "raw", "value": conflict["chosen"]}]
    assert any("is the chosen value" in error for error in manifest_errors(manifest)), manifest_errors(manifest)


def test_unresolved_warning_reads_every_column_of_the_location():
    manifest = _unresolved(_conflict_manifest(), "x")
    manifest["claims"][-1]["location"] = "characteristics[organism], comment[instrument] rows 1-12"
    [warning] = json_schema.manifest_warnings(manifest)
    assert "'characteristics[organism], comment[instrument]'" in warning
    manifest["uncertainties"].append({"column": "comment [instrument]", "reason": "HF or HF-X"})
    [warning] = json_schema.manifest_warnings(manifest)
    assert "'characteristics[organism]' is not in" in warning
    manifest["limitations"].append("characteristics[organism]: two sources disagree")
    assert json_schema.manifest_warnings(manifest) == []


def test_unresolved_warning_reads_an_anchor_column():
    manifest = _unresolved(_conflict_manifest(), "x")
    manifest["claims"][-1]["location"] = "source name, rows 1-12"
    [warning] = json_schema.manifest_warnings(manifest)
    assert "'source name'" in warning
    manifest["uncertainties"].append({"column": "source name", "reason": "two sample sheets disagree"})
    assert json_schema.manifest_warnings(manifest) == []


def test_manifest_warnings_is_defined_once():
    # A second branch adding its own `def manifest_warnings` merges without a textual conflict, and the later
    # definition silently replaces the earlier one. New advisories go into private helpers.
    source = (REPO / "tools" / "json_schema.py").read_text(encoding="utf-8")
    assert source.count("\ndef manifest_warnings(") == 1


def test_cli_schema_check_warns_on_unlisted_source_kind(tmp_path, monkeypatch, capsys):
    path = tmp_path / "PXD000001.evidence.json"
    path.write_text(json.dumps(_with(_manifest(), "pr evidence index", "sources", 0, "kind")), encoding="utf-8")
    assert _cli(monkeypatch, str(path)) == 0
    out = capsys.readouterr().out
    assert "warning: sources[0].kind 'pr evidence index' is not one of" in out
    assert "valid evidence-manifest" in out


def test_listed_source_kinds_raise_no_warning():
    from tools.json_schema import SOURCE_KINDS, manifest_warnings

    manifest = _manifest()
    manifest["sources"] = [{"id": k, "kind": k, "location": "x"} for k in SOURCE_KINDS]
    assert manifest_warnings(manifest) == []
    assert manifest_warnings({"sources": "bad"}) == []


def test_source_kind_warning_escapes_the_value():
    from tools.json_schema import manifest_warnings

    manifest = _with(_manifest(), "caf\u00e9\nfake: valid", "sources", 0, "kind")
    (warning,) = manifest_warnings(manifest)
    assert warning.isascii() and "\n" not in warning
    assert "'caf\\xe9\\nfake: valid'" in warning


def test_manifest_warnings_combines_source_kinds_and_conflicts():
    manifest = _conflict_manifest()
    manifest["sources"][0]["kind"] = "pr evidence index"
    _conflict(manifest)["rule"] = "newest-wins"
    warnings = json_schema.manifest_warnings(manifest)
    assert [w.split(" ", 1)[0] for w in warnings] == ["sources[0].kind", "claims[1].conflict.rule"]


def test_unresolved_warning_matches_limitations_by_whole_token():
    manifest = _unresolved(_conflict_manifest(), "x")
    manifest["claims"][-1]["location"] = "sex rows 1-4"
    manifest["limitations"].append("Samples from Essex were stored at -80 C")
    [warning] = json_schema.manifest_warnings(manifest)
    assert "'sex' is not in" in warning
    manifest["limitations"].append("Sex: paper and supplement disagree")
    assert json_schema.manifest_warnings(manifest) == []


def test_unresolved_warning_survives_a_location_without_a_column_fragment():
    manifest = _unresolved(_conflict_manifest(), "x")
    manifest["claims"][-1]["location"] = ", rows 1-12"
    assert len(json_schema.manifest_warnings(manifest)) == 1


def test_conflict_errors_escape_source_ids():
    manifest = _conflict_manifest()
    _conflict(manifest)["observations"][1]["source_id"] = "x\nclaims[0]: valid"
    errors = [e for e in manifest_errors(manifest) if "observations[1].source_id" in e]
    assert errors and all("\n" not in e for e in errors)


def test_cleavage_agent_follows_the_preparation_rule():
    # technical-values.md 5.3: comment[cleavage agent details] comes from preparation evidence, not the search.
    assert "preparation" in json_schema.CONFLICT_RULES
    text = (REPO / "skills" / "sdrf-annotate" / "references" / "gather-context.md").read_text(encoding="utf-8")
    rows = {line.split("|")[1].strip(): line for line in text.splitlines() if line.startswith("| ")}
    assert "cleavage agent" in rows["Preparation"]
    assert "cleavage agent" not in rows["Search settings"]
    manifest = _conflict_manifest()
    claim = manifest["claims"][-1]
    claim.update(location="comment[cleavage agent details] rows 1-12", value="NT=Trypsin;AC=MS:1001251")
    claim["conflict"] = {
        "observations": [{"source_id": "raw", "value": "Trypsin"}, {"source_id": "pride", "value": "Lys-C"}],
        "chosen": "NT=Trypsin;AC=MS:1001251",
        "rejected": [{"source_id": "pride", "value": "Lys-C"}],
        "rule": "preparation",
        "status": "resolved",
    }
    assert manifest_errors(manifest) == []
    assert json_schema.manifest_warnings(manifest) == []


def test_scoped_claim_can_carry_a_conflict_for_one_run():
    manifest = _conflict_manifest()
    claim = manifest["claims"][-1]
    claim["location"] = "comment[instrument] for run3.raw"
    claim["scope"] = {"column": "comment[instrument]", "runs": [{"data_file": "run3.raw"}], "basis": "direct"}
    manifest["artifact_sha256"] = "a" * 64
    assert manifest_errors(manifest) == []
    assert json_schema.manifest_warnings(manifest) == []


def test_conflict_summary_counts_conflicts_and_uncertainties():
    assert json_schema.conflict_summary(_manifest()) == "conflicts: 0 (0 unresolved); uncertainties: 0"
    manifest = _unresolved(_conflict_manifest(), "not available")
    assert json_schema.conflict_summary(manifest) == (
        "conflicts: 1 (1 unresolved: 'comment[instrument]'); uncertainties: 1")
    manifest["claims"][-1]["location"] = "comment[instrument], characteristics[organism part] rows 1-2"
    assert json_schema.conflict_summary(manifest) == (
        "conflicts: 1 (1 unresolved: 'characteristics[organism part]', 'comment[instrument]'); uncertainties: 1")
    del manifest["claims"][-1]["evidence"]
    assert json_schema.conflict_summary(manifest) is None


def test_cli_schema_check_prints_the_conflict_summary(tmp_path, monkeypatch, capsys):
    path = tmp_path / "PXD000001.evidence.json"
    path.write_text(json.dumps(_conflict_manifest()), encoding="utf-8")
    assert _cli(monkeypatch, str(path)) == 0
    assert "conflicts: 1 (0 unresolved); uncertainties: 1" in capsys.readouterr().out


def test_skills_wire_the_conflict_checks():
    skills = REPO / "skills"
    review = (skills / "sdrf-adversarial-review" / "SKILL.md").read_text(encoding="utf-8")
    assert "references/review-contract.md#source-conflicts" in review
    assert "### Source conflicts" in CONTRACT.read_text(encoding="utf-8")
    provenance_ref = (skills / "sdrf-annotate" / "references" / "provenance.md").read_text(encoding="utf-8")
    assert "--require-review --require-reasons" in provenance_ref
    assert "--require-review --require-reasons --base-sdrf" in provenance_ref
    assert "--require-review --require-reasons` must" in (skills / "sdrf-annotate" / "SKILL.md").read_text(encoding="utf-8")
    assert "**Source conflicts**" in (skills / "sdrf-contribute" / "SKILL.md").read_text(encoding="utf-8")
    assert "`conflict`" in (skills / "sdrf-campaign" / "SKILL.md").read_text(encoding="utf-8")


def test_unresolved_warning_names_an_anchor_column_next_to_a_bracketed_one():
    manifest = _unresolved(_conflict_manifest(), "x")
    manifest["claims"][-1]["location"] = "source name, characteristics[individual] rows 1-12"
    manifest["uncertainties"].append({"column": "characteristics[individual]", "reason": "two sheets disagree"})
    [warning] = json_schema.manifest_warnings(manifest)
    assert "'source name' is not in" in warning
    manifest["uncertainties"].append({"column": "source name", "reason": "two sheets disagree"})
    assert json_schema.manifest_warnings(manifest) == []


def test_conflict_errors_escape_rejected_source_ids_and_values():
    manifest = _conflict_manifest()
    _conflict(manifest)["rejected"][0]["source_id"] = "x\nclaims[0]: valid"
    errors = [e for e in manifest_errors(manifest) if "rejected[0].source_id" in e]
    assert errors and all("\n" not in e for e in errors)
    manifest = _conflict_manifest()
    _conflict(manifest)["rejected"][0]["value"] = "y\nclaims[0]: valid"
    errors = [e for e in manifest_errors(manifest) if "rejected[0].value" in e]
    assert errors and all("\n" not in e for e in errors)


def test_uncertainty_shapes_agree_with_reference_implementation():
    jsonschema = pytest.importorskip("jsonschema")
    schema = load_schema("evidence-manifest")
    validator = jsonschema.Draft202012Validator(schema)
    for entry in ({"column": "c", "candidate_sources": "x"}, "text", " ", 7, {"reason": "r"},
                  {"column": "c", "candidate_sources": ["a", " "]}, {"column": "c", "candidate_sources": 3}):
        document = _with(_manifest(), [entry], "uncertainties")
        assert (schema_errors(schema, document) == []) == validator.is_valid(document), entry


# --- claims[].observations: per-source observations without a conflict (issue #249) ---

def _observed_manifest() -> dict:
    """The contract example with an instrument claim whose two sources agree, each observation recorded."""
    manifest = _manifest()
    manifest["sources"].append({"id": "raw", "kind": "raw-file", "location": "ftp://example/run1.raw"})
    manifest["claims"].append({
        "id": "instrument",
        "location": "comment[instrument] rows 1-12",
        "value": "NT=Q Exactive HF-X;AC=MS:1002877",
        "source_ids": ["raw", "paper"],
        "evidence": "Raw header and Methods both name Q Exactive HF-X.",
        "observations": [
            {"source_id": "raw", "locator": "run1.raw header", "value": "Q Exactive HF-X"},
            {"source_id": "paper", "value": "Q Exactive  hf-x"},
        ],
    })
    return manifest


def _observations(manifest: dict) -> list:
    return manifest["claims"][-1]["observations"]


def test_observed_manifest_is_valid_without_warnings():
    manifest = _observed_manifest()
    assert manifest_errors(manifest) == []
    assert json_schema.manifest_warnings(manifest) == []


def test_single_observation_is_allowed():
    manifest = _observed_manifest()
    del _observations(manifest)[1]
    assert manifest_errors(manifest) == []
    assert json_schema.manifest_warnings(manifest) == []


@pytest.mark.parametrize("mutate,message", [
    (lambda o: o.clear(), "observations must have at least 1 item(s)"),
    (lambda o: o[0].pop("value"), "observations[0].value is required"),
    (lambda o: o[0].pop("source_id"), "observations[0].source_id is required"),
    (lambda o: o[0].update(weight=0.9), "observations[0].weight is not allowed"),
    (lambda o: o[1].update(locator=" "), "observations[1].locator"),
])
def test_observation_shape_is_checked(mutate, message):
    manifest = _observed_manifest()
    mutate(_observations(manifest))
    assert any(message in error for error in manifest_errors(manifest)), manifest_errors(manifest)


def test_observation_source_must_be_cited_by_the_claim():
    manifest = _observed_manifest()
    _observations(manifest)[1]["source_id"] = "pride"
    assert manifest_errors(manifest) == [
        "claims[1].observations[1].source_id 'pride' is not in this claim's source_ids"
    ]


def test_observation_source_id_is_escaped():
    manifest = _observed_manifest()
    _observations(manifest)[1]["source_id"] = "x\nclaims[0]: valid"
    errors = [e for e in manifest_errors(manifest) if "observations[1].source_id" in e]
    assert errors and all("\n" not in e for e in errors)


def test_differing_observations_without_a_conflict_warn():
    manifest = _observed_manifest()
    _observations(manifest)[1]["value"] = "Q Exactive HF"
    assert manifest_errors(manifest) == []
    assert json_schema.manifest_warnings(manifest) == [(
        "claims[1].observations give different values and the claim has no conflict; "
        "if the sources disagree, record a conflict"
    )]


def test_observations_next_to_a_conflict_warn():
    manifest = _conflict_manifest()
    claim = manifest["claims"][-1]
    claim["observations"] = [{"source_id": "raw", "value": "Q Exactive HF-X"},
                             {"source_id": "pride", "value": "Q Exactive HF"}]
    assert manifest_errors(manifest) == []
    assert json_schema.manifest_warnings(manifest) == [(
        f"claims[{len(manifest['claims']) - 1}] has both observations and a conflict; "
        "record what each source says in conflict.observations only"
    )]
    assert json_schema.observation_summary(manifest) == (
        "observations: 1 claim(s), 2 entries; 0 claim(s) with differing values and no conflict")


def test_repeated_observation_warns():
    manifest = _observed_manifest()
    _observations(manifest).append({"source_id": "raw", "locator": "run2.raw header", "value": "q exactive hf-x"})
    assert manifest_errors(manifest) == []
    assert json_schema.manifest_warnings(manifest) == ["claims[1].observations[2] repeats observations[0]"]


def test_observation_validator_agrees_with_reference_implementation():
    jsonschema = pytest.importorskip("jsonschema")
    schema = load_schema("evidence-manifest")
    validator = jsonschema.Draft202012Validator(schema)
    for document in (_observed_manifest(), _with(_observed_manifest(), [], "claims", -1, "observations"),
                     _with(_observed_manifest(), {"source_id": "raw"}, "claims", -1, "observations", 0)):
        assert (schema_errors(schema, document) == []) == validator.is_valid(document)


def test_observation_summary():
    assert json_schema.observation_summary(_manifest()) is None
    assert json_schema.observation_summary(_conflict_manifest()) is None
    manifest = _observed_manifest()
    assert json_schema.observation_summary(manifest) == (
        "observations: 1 claim(s), 2 entries; 0 claim(s) with differing values and no conflict")
    _observations(manifest)[1]["value"] = "Q Exactive HF"
    assert json_schema.observation_summary(manifest) == (
        "observations: 1 claim(s), 2 entries; 1 claim(s) with differing values and no conflict")
    del manifest["claims"][-1]["evidence"]
    assert json_schema.observation_summary(manifest) is None


def test_cli_schema_check_prints_the_observation_summary_only_when_present(tmp_path, monkeypatch, capsys):
    path = tmp_path / "PXD000001.evidence.json"
    path.write_text(json.dumps(_observed_manifest()), encoding="utf-8")
    assert _cli(monkeypatch, str(path)) == 0
    out = capsys.readouterr().out
    assert "conflicts: 0 (0 unresolved); uncertainties: 0\nobservations: 1 claim(s), 2 entries;" in out
    path.write_text(json.dumps(_conflict_manifest()), encoding="utf-8")
    assert _cli(monkeypatch, str(path)) == 0
    assert "observations:" not in capsys.readouterr().out


def test_gather_context_observations_example_is_valid():
    text = (REPO / "skills" / "sdrf-annotate" / "references" / "gather-context.md").read_text(encoding="utf-8")
    section = text.split("### 1.6 ", 1)[1]
    blocks = re.findall(r"```json\n(.*?)```", section, flags=re.DOTALL)
    claim = next(json.loads(block) for block in blocks if '"observations"' in block and '"conflict"' not in block)
    manifest = _manifest()
    manifest["sources"].append({"id": "raw", "kind": "raw-file", "location": "run1.raw"})
    manifest["claims"].append(claim)
    assert manifest_errors(manifest) == []
    assert json_schema.manifest_warnings(manifest) == []
