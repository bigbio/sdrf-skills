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
