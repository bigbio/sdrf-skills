"""The evidence manifest's `unavailable` list: schema, derived transience, schema-check output and
`sdrf-tools unavailable` over a corpus."""

from __future__ import annotations

import copy
import json
import re
import sys
from pathlib import Path

import pytest

from tools import json_schema
from tools.json_schema import (
    TRANSIENT_REASONS,
    load_schema,
    manifest_errors,
    manifest_warnings,
    schema_errors,
    transience,
    unavailable_summary,
)
from tools.unavailable import collect

REPO = Path(__file__).resolve().parent.parent

BASE = {
    "schema_version": 1,
    "artifact": "PXD000001.sdrf.tsv",
    "dataset": "PXD000001",
    "sources": [
        {"id": "pride", "kind": "repository", "location": "https://www.ebi.ac.uk/pride/archive/projects/PXD000001"},
        {"id": "abstract", "kind": "publication", "location": "PMID:1"},
    ],
    "claims": [{
        "location": "characteristics[organism] rows 1-12",
        "value": "Homo sapiens",
        "source_ids": ["pride"],
        "evidence": "Organism in the project record.",
    }],
    "limitations": ["The full text could not be read; age and sex come from the abstract only."],
}

FULL_ENTRY = {
    "location": "https://www.ebi.ac.uk/europepmc/webservices/rest/PMC1/fullTextXML",
    "reason": "server-error",
    "http_status": 500,
    "tried_at": "2026-12-24T10:15:00Z",
    "attempts": 3,
    "columns": ["characteristics[age]", "characteristics[sex]"],
    "fallback": "abstract",
    "note": "Europe PMC answered 500 three times in ten minutes.",
}


def _manifest(*entries: dict, dataset: str = "PXD000001") -> dict:
    manifest = copy.deepcopy(BASE)
    manifest["dataset"] = dataset
    if entries:
        manifest["unavailable"] = [copy.deepcopy(e) for e in entries]
    return manifest


# --- schema -------------------------------------------------------------------------------------------------------

def test_old_manifest_without_the_field_is_valid_and_quiet():
    manifest = _manifest()
    assert manifest_errors(manifest) == []
    assert manifest_warnings(manifest) == []
    assert unavailable_summary(manifest) is None


def test_full_and_minimal_entries_are_valid():
    manifest = _manifest(FULL_ENTRY, {"location": "sdrf-tools curated", "reason": "rate-limited"})
    assert manifest_errors(manifest) == []
    assert manifest_warnings(manifest) == []


def test_empty_list_is_valid():
    manifest = _manifest()
    manifest["unavailable"] = []
    assert manifest_errors(manifest) == []
    assert unavailable_summary(manifest) is None


@pytest.mark.parametrize("change,message", [
    ({"location": " "}, "unavailable[0].location must not be blank"),
    ({"reason": "blocked"}, "unavailable[0].reason must be one of:"),
    ({"http_status": 99}, "unavailable[0].http_status must be at least 100"),
    ({"http_status": 600}, "unavailable[0].http_status must be at most 599"),
    ({"http_status": "429"}, "unavailable[0].http_status must be an integer"),
    ({"attempts": 0}, "unavailable[0].attempts must be at least 1"),
    ({"tried_at": "2026-12-24"}, "unavailable[0].tried_at must match"),
    ({"tried_at": "2026-12-24T10:15:00"}, "unavailable[0].tried_at must match"),
    ({"tried_at": "2026-13-24T10:15:00Z"}, "unavailable[0].tried_at '2026-13-24T10:15:00Z' is not a valid date and time"),
    ({"columns": ["characteristics[age]", ""]}, "unavailable[0].columns[1] must not be blank"),
    ({"columns": "characteristics[age]"}, "unavailable[0].columns must be an array"),
    ({"fallback": ""}, "unavailable[0].fallback must not be blank"),
    ({"transient": True}, "unavailable[0].transient is not allowed"),
])
def test_bad_entries_are_rejected(change, message):
    manifest = _manifest({**FULL_ENTRY, **change})
    errors = manifest_errors(manifest)
    assert any(message in error for error in errors), errors


@pytest.mark.parametrize("key", ["location", "reason"])
def test_location_and_reason_are_required(key):
    entry = dict(FULL_ENTRY)
    del entry[key]
    assert f"unavailable[0].{key} is required" in manifest_errors(_manifest(entry))


def test_unavailable_must_be_a_list_of_objects():
    manifest = _manifest()
    manifest["unavailable"] = ["Europe PMC 500"]
    assert manifest_errors(manifest) == ["unavailable[0] must be an object"]


@pytest.mark.parametrize("tried_at", ["2026-12-24T10:15Z", "2026-12-24T10:15:00.5+01:00", "2026-12-24T10:15:00.123456-05:00"])
def test_tried_at_accepts_iso_forms(tried_at):
    assert manifest_errors(_manifest({**FULL_ENTRY, "tried_at": tried_at})) == []


def test_validator_agrees_with_reference_implementation():
    jsonschema = pytest.importorskip("jsonschema")
    schema = load_schema("evidence-manifest")
    validator = jsonschema.Draft202012Validator(schema)
    documents = [_manifest(), _manifest(FULL_ENTRY), _manifest({"location": "x"}), _manifest({**FULL_ENTRY, "extra": 1}),
                 _manifest({**FULL_ENTRY, "http_status": 600}), _manifest({**FULL_ENTRY, "tried_at": "yesterday"}),
                 _manifest({**FULL_ENTRY, "http_status": 500.0, "attempts": 2.0}),
                 _manifest({**FULL_ENTRY, "http_status": 500.5}), _manifest({**FULL_ENTRY, "attempts": True})]
    for document in documents:
        assert (schema_errors(schema, document) == []) == validator.is_valid(document), document


# --- transience -----------------------------------------------------------------------------------------------------

def test_transience_mapping():
    assert {r: transience(r) for r in TRANSIENT_REASONS} == {
        "rate-limited": "transient", "server-error": "transient", "timeout": "transient", "offline": "transient",
        "paywall": "permanent", "not-found": "permanent", "captcha": "permanent", "other": "unknown",
    }


def test_mapping_covers_exactly_the_schema_enum():
    enum = load_schema("evidence-manifest")["properties"]["unavailable"]["items"]["properties"]["reason"]["enum"]
    assert list(TRANSIENT_REASONS) == enum


def test_mapping_is_documented_in_the_schema_and_the_skill():
    description = load_schema("evidence-manifest")["properties"]["unavailable"]["description"]
    text = (REPO / "skills" / "sdrf-annotate" / "references" / "gather-context.md").read_text(encoding="utf-8")
    for reason in TRANSIENT_REASONS:
        assert reason in description and reason in text
    assert "transient" in text and "permanent" in text


# --- warnings and summary --------------------------------------------------------------------------------------------

def test_one_word_fallback_that_is_no_source_id_warns():
    manifest = _manifest({**FULL_ENTRY, "fallback": "Cellosaurus"})
    assert manifest_errors(manifest) == []
    assert manifest_warnings(manifest) == [(
        "unavailable[0].fallback 'Cellosaurus' is not a sources[].id; "
        "cite the source used instead by its id, or describe it in words")]


def test_fallback_in_words_or_by_id_is_quiet():
    assert manifest_warnings(_manifest({**FULL_ENTRY, "fallback": "the abstract only"})) == []
    assert manifest_warnings(_manifest({**FULL_ENTRY, "fallback": "abstract"})) == []


def test_url_or_identifier_fallback_is_quiet():
    for fallback in ("https://cellosaurus.org", "doi:10.1/x", "PMC1/supplement"):
        assert manifest_warnings(_manifest({**FULL_ENTRY, "fallback": fallback})) == [], fallback


def test_other_without_note_warns():
    assert manifest_warnings(_manifest({"location": "x", "reason": "other"})) == [
        "unavailable[0] has reason 'other' and no note; say in note what went wrong"]
    assert manifest_warnings(_manifest({"location": "x", "reason": "other", "note": "Empty PDF."})) == []


def test_integral_float_counts_as_integer():
    assert manifest_errors(_manifest({**FULL_ENTRY, "http_status": 500.0})) == []
    assert manifest_errors(_manifest({**FULL_ENTRY, "http_status": 500.5})) == [
        "unavailable[0].http_status must be an integer"]


def test_repeated_entry_warns():
    manifest = _manifest(FULL_ENTRY, {"location": FULL_ENTRY["location"] + " ", "reason": "server-error"})
    assert manifest_warnings(manifest) == ["unavailable[1] repeats unavailable[0]"]


def test_warnings_skip_a_manifest_with_schema_errors():
    manifest = _manifest({**FULL_ENTRY, "fallback": "Cellosaurus"})
    del manifest["claims"]
    assert json_schema._unavailable_warnings(manifest) == []
    assert unavailable_summary(manifest) is None


def test_summary_counts_by_transience():
    manifest = _manifest(FULL_ENTRY, {"location": "https://doi.org/10.1/x", "reason": "paywall"},
                         {"location": "OLS", "reason": "other", "note": "empty answer"})
    assert unavailable_summary(manifest) == "unavailable: 3 source(s); 1 transient, 1 permanent, 1 unknown"


def _schema_check(monkeypatch, *argv: str) -> int:
    from tools.cli import main

    monkeypatch.setattr(sys, "argv", ["tools", "schema-check", *argv])
    with pytest.raises(SystemExit) as exit_info:
        main()
    return exit_info.value.code


def test_schema_check_prints_the_summary_only_when_present(tmp_path, monkeypatch, capsys):
    path = tmp_path / "PXD000001.evidence.json"
    path.write_text(json.dumps(_manifest(FULL_ENTRY)), encoding="utf-8")
    assert _schema_check(monkeypatch, str(path)) == 0
    assert "uncertainties: 0\nunavailable: 1 source(s); 1 transient, 0 permanent, 0 unknown" in capsys.readouterr().out
    path.write_text(json.dumps(_manifest()), encoding="utf-8")
    assert _schema_check(monkeypatch, str(path)) == 0
    assert "unavailable" not in capsys.readouterr().out


def test_schema_check_fails_on_a_bad_entry(tmp_path, monkeypatch, capsys):
    path = tmp_path / "PXD000001.evidence.json"
    path.write_text(json.dumps(_manifest({"location": "OLS", "reason": "down"})), encoding="utf-8")
    assert _schema_check(monkeypatch, str(path)) == 1
    assert "unavailable[0].reason must be one of:" in capsys.readouterr().out


def test_gather_context_example_is_valid():
    text = (REPO / "skills" / "sdrf-annotate" / "references" / "gather-context.md").read_text(encoding="utf-8")
    block = next(json.loads(b) for b in re.findall(r"```json\n(.*?)```", text, flags=re.DOTALL) if '"unavailable"' in b)
    manifest = {**_manifest(), "sources": block["sources"], "unavailable": block["unavailable"]}
    manifest["claims"][0]["source_ids"] = ["pride"]
    assert manifest_errors(manifest) == []
    assert manifest_warnings(manifest) == []


# --- sdrf-tools unavailable ------------------------------------------------------------------------------------------

def _corpus(root: Path) -> Path:
    corpus = root / "datasets"
    for name, manifest in {
        "PXD1/PXD1.evidence.json": _manifest(FULL_ENTRY, {"location": "https://doi.org/10.1/x", "reason": "paywall"},
                                             dataset="PXD1"),
        "PXD2/PXD2.evidence.json": _manifest({"location": "https://doi.org/10.1/y", "reason": "captcha"},
                                             dataset="PXD2"),
        "PXD3/PXD3.evidence.json": _manifest(dataset="PXD3"),
        "PXD4/PXD4.evidence.json": _manifest({"location": "sdrf-tools curated", "reason": "rate-limited",
                                              "http_status": 429}, {"location": "OLS", "reason": "other", "note": "empty answer"},
                                             dataset="PXD4"),
    }.items():
        path = corpus / name
        path.parent.mkdir(parents=True)
        path.write_text(json.dumps(manifest), encoding="utf-8")
    (corpus / "PXD1" / "PXD1.sdrf.tsv").write_text("source name\n", encoding="utf-8")
    return corpus


def test_collect_counts_a_mixed_corpus(tmp_path):
    corpus = _corpus(tmp_path)
    report = collect([corpus])
    assert report.exit_code == 0
    data = report.to_dict()
    assert schema_errors(load_schema("unavailable-report"), data) == []
    assert data["manifests"] == 4 and data["with_unavailable"] == 3 and data["entries"] == 5
    assert data["by_reason"] == {"rate-limited": 1, "server-error": 1, "timeout": 0, "paywall": 1, "not-found": 0,
                                 "captcha": 1, "offline": 0, "other": 1}
    assert data["by_transience"] == {"transient": 2, "permanent": 2, "unknown": 1}
    assert data["rerun_candidates"] == [str(corpus / "PXD1/PXD1.evidence.json"), str(corpus / "PXD4/PXD4.evidence.json")]
    first = data["files"][0]
    assert first["dataset"] == "PXD1" and first["rerun"] is True
    assert first["by_transience"] == {"transient": 1, "permanent": 1}
    assert first["entries"][0] == {**FULL_ENTRY, "transience": "transient"}
    assert data["files"][1]["rerun"] is False


def test_each_file_is_read_once(tmp_path):
    corpus = _corpus(tmp_path)
    report = collect([corpus, corpus / "PXD1" / "PXD1.evidence.json"])
    assert report.manifests == 4


def test_unreadable_file_is_reported_and_exits_2(tmp_path):
    corpus = _corpus(tmp_path)
    (corpus / "PXD5").mkdir()
    (corpus / "PXD5" / "PXD5.evidence.json").write_text("{not json", encoding="utf-8")
    report = collect([corpus, tmp_path / "missing.evidence.json"])
    assert report.exit_code == 2
    assert set(report.unreadable) == {str(corpus / "PXD5/PXD5.evidence.json"), str(tmp_path / "missing.evidence.json")}
    assert report.manifests == 4
    assert schema_errors(load_schema("unavailable-report"), report.to_dict()) == []


def test_invalid_manifest_and_empty_directory_exit_1(tmp_path):
    corpus = _corpus(tmp_path)
    bad = _manifest({"location": "OLS", "reason": "down"}, dataset="PXD6")
    (corpus / "PXD6").mkdir()
    (corpus / "PXD6" / "PXD6.evidence.json").write_text(json.dumps(bad), encoding="utf-8")
    report = collect([corpus])
    assert report.exit_code == 1 and report.manifests == 4
    assert list(report.invalid) == [str(corpus / "PXD6/PXD6.evidence.json")]
    (tmp_path / "empty").mkdir()
    report = collect([tmp_path / "empty"])
    assert report.exit_code == 1 and report.empty == [str(tmp_path / "empty")]


def test_report_schema_rejects_a_missing_count():
    data = collect([]).to_dict()
    assert schema_errors(load_schema("unavailable-report"), data) == []
    del data["by_reason"]["timeout"]
    assert any("by_reason.timeout is required" in e for e in schema_errors(load_schema("unavailable-report"), data))


def test_report_validator_agrees_with_reference_implementation(tmp_path):
    jsonschema = pytest.importorskip("jsonschema")
    schema = load_schema("unavailable-report")
    data = collect([_corpus(tmp_path)]).to_dict()
    assert jsonschema.Draft202012Validator(schema).is_valid(data)
    data["files"][0]["entries"][0]["transience"] = "maybe"
    assert not jsonschema.Draft202012Validator(schema).is_valid(data)
    assert schema_errors(schema, data)


def _run(monkeypatch, *argv: str) -> int:
    from tools.cli import main

    monkeypatch.setattr(sys, "argv", ["tools", "unavailable", *argv])
    with pytest.raises(SystemExit) as exit_info:
        main()
    return exit_info.value.code


def test_cli_text_output(tmp_path, monkeypatch, capsys):
    corpus = _corpus(tmp_path)
    assert _run(monkeypatch, str(corpus)) == 0
    out = capsys.readouterr().out
    assert out.startswith("4 evidence manifest(s) read; 3 record unavailable sources, 5 entries.\n")
    assert "by transience: 2 transient, 2 permanent, 1 unknown" in out
    assert "  transient  server-error  " + FULL_ENTRY["location"] + " (HTTP 500, 3 attempt(s), 2026-12-24T10:15:00Z)" in out
    assert "    columns: characteristics[age], characteristics[sex]\n    fallback: abstract" in out
    assert "  unknown  other  OLS\n    note: empty answer" in out
    tail = out.split("re-run candidates (at least one transient entry): 2\n", 1)[1]
    assert "PXD1.evidence.json" in tail and "PXD4.evidence.json" in tail and "PXD2" not in tail


def test_cli_json_output_passes_schema_check(tmp_path, monkeypatch, capsys):
    corpus = _corpus(tmp_path)
    (corpus / "PXD5").mkdir()
    (corpus / "PXD5" / "PXD5.evidence.json").write_bytes(b"\xff\xfe\x00")
    assert _run(monkeypatch, str(corpus), "--json") == 2
    out = tmp_path / "report.json"
    out.write_text(capsys.readouterr().out, encoding="utf-8")
    data = json.loads(out.read_text(encoding="utf-8"))
    assert data["metric_version"] == "unavailable/1" and list(data["unreadable"]) == [str(corpus / "PXD5/PXD5.evidence.json")]
    assert _schema_check(monkeypatch, str(out)) == 0
    assert "valid unavailable-report" in capsys.readouterr().out


def test_cli_escapes_control_characters(tmp_path, monkeypatch, capsys):
    path = tmp_path / "PXD1.evidence.json"
    path.write_text(json.dumps(_manifest({"location": "x\nre-run candidates", "reason": "timeout"})), encoding="utf-8")
    assert _run(monkeypatch, str(path)) == 0
    assert "'x\\nre-run candidates'" in capsys.readouterr().out
