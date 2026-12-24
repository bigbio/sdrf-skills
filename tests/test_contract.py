from __future__ import annotations

import json

import pytest

from tools.contract import load_terms, render_json, render_text, template_contract


def test_contract_orders_source_first_and_factor_last():
    c = template_contract(["ms-proteomics", "human"])
    names = [col.name for col in c.columns]
    assert names[0] == "source name"
    order = ["source name", "characteristics", "special", "comment", "factor value"]
    sections = [col.section for col in c.columns]
    assert sections == sorted(sections, key=order.index)


def test_contract_flags_required_and_multiple():
    c = template_contract(["ms-proteomics"])
    by = {col.name: col for col in c.columns}
    assert by["comment[label]"].requirement == "required"
    assert by["comment[modification parameters]"].multiple is True
    assert by["comment[label]"].multiple is False


TERMS_FIXTURE = (  # the spec file's shape: CRLF-terminated, a trailing blank row
    "term\ttype\tontology_term_accession\tusage\tvalues\tdescription\tallow_not_available\tallow_not_applicable\tallow_pooled\r\n"
    "organism part\tcharacteristics\t\tms-proteomics\tUBERON, BTO\t\ttrue\ttrue\tfalse\r\n"
    "disease\tcharacteristics\t\tms-proteomics\tMONDO, EFO, DOID\t\ttrue\ttrue\tfalse\r\n"
    "label\tcomment\t\tms-proteomics\tMS\t\tfalse\tfalse\tfalse\r\n"
    "fraction identifier\tcomment\t\tms-proteomics\tinteger\t\tfalse\tfalse\tfalse\r\n"
    "\r\n"
)


@pytest.fixture
def terms_path(tmp_path):
    p = tmp_path / "TERMS.tsv"
    p.write_bytes(TERMS_FIXTURE.encode())
    return p


def test_contract_reads_reserved_word_permissions_from_terms(terms_path):
    c = template_contract(["ms-proteomics", "human"], terms_path=terms_path)
    by = {col.name: col for col in c.columns}
    assert by["characteristics[organism part]"].allow_not_available is True
    assert by["comment[label]"].allow_not_available is False


def test_contract_value_forms():
    c = template_contract(["ms-proteomics"])
    by = {col.name: col for col in c.columns}
    assert by["comment[precursor mass tolerance]"].value_form == "<number> ppm|Da"
    assert by["comment[fraction identifier]"].value_form == "integer"
    assert by["characteristics[organism]"].value_form == "bare value"
    assert by["comment[instrument]"].value_form == "NT=<name>;AC=<accession>"
    assert by["characteristics[spiked compound]"].value_form.startswith("CT=<type>;QY=")
    assert "SN=" in by["characteristics[pooled sample]"].value_form
    # samples.tsv splits a cell on '|', so a key form must not use it
    assert "|" not in by["characteristics[spiked compound]"].value_form
    sc = {col.name: col for col in template_contract(["ms-proteomics", "single-cell"]).columns}
    assert sc["characteristics[spatial coordinates]"].value_form == "X=<number>;Y=<number>"


def test_contract_fixes_technology_type_for_ms_unions():
    assert template_contract(["ms-proteomics", "human"]).technology_type == "proteomic profiling by mass spectrometry"
    assert template_contract(["affinity-proteomics"]).technology_type is None


def test_contract_carries_ontology_hint_from_terms(terms_path):
    c = template_contract(["ms-proteomics", "human"], terms_path=terms_path)
    by = {col.name: col for col in c.columns}
    assert "MONDO" in by["characteristics[disease]"].ontologies
    assert "<- " in render_text(c)


def test_contract_unknown_template_names_known_ones():
    with pytest.raises(ValueError) as e:
        template_contract(["ms-proteomics", "not-a-template"])
    assert "not-a-template" in str(e.value)
    assert "ms-proteomics" in str(e.value)


def test_render_text_is_compact_and_lists_every_column():
    c = template_contract(["ms-proteomics", "human"])
    text = render_text(c)
    assert len(text) < 8000  # ~2k tokens
    for col in c.columns:
        assert col.name in text
    assert "factor value[...] last" in text


def test_render_json_roundtrips_names():
    c = template_contract(["ms-proteomics"])
    data = json.loads(render_json(c))
    assert data["templates"] == ["ms-proteomics"]
    assert [x["name"] for x in data["columns"]] == [col.name for col in c.columns]


def test_load_terms_keys_are_inner_names(terms_path):
    terms = load_terms(terms_path)
    assert "fraction identifier" in terms
    assert "label" in terms
    assert terms["organism part"]["allow_not_available"] is True


def test_cli_contract_prints_text(capsys):
    import sys

    from tools.cli import main
    argv = sys.argv
    sys.argv = ["tools", "contract", "-t", "ms-proteomics", "-t", "human"]
    try:
        with pytest.raises(SystemExit) as e:
            main()
        assert e.value.code == 0
    finally:
        sys.argv = argv
    out = capsys.readouterr().out
    assert "CONTRACT for templates: ms-proteomics" in out
    assert "comment[label]" in out


def test_interpreter_for_sdrf_pipelines_reads_shebang(tmp_path, monkeypatch):
    from tools.__main__ import interpreter_for_sdrf_pipelines
    exe = tmp_path / "parse_sdrf"
    exe.write_text(f"#!{__import__('sys').executable}\nprint('x')\n")
    exe.chmod(0o755)
    monkeypatch.setattr("shutil.which", lambda name: str(exe) if name == "parse_sdrf" else None)
    assert interpreter_for_sdrf_pipelines() == __import__("sys").executable
    monkeypatch.setattr("shutil.which", lambda name: None)
    assert interpreter_for_sdrf_pipelines() is None


def test_cli_doctor_reports_each_dependency(capsys):
    import sys

    from tools.cli import main
    argv = sys.argv
    sys.argv = ["tools", "doctor"]
    try:
        with pytest.raises(SystemExit):
            main()
    finally:
        sys.argv = argv
    out = capsys.readouterr().out
    for what in ("parse_sdrf", "sdrf_pipelines importable", "sdrf-tools on PATH", "spec TERMS.tsv", "prideqc"):
        assert what in out
    assert "techsdrf" not in out


def test_contract_pins_a_template_version():
    c = template_contract(["ms-proteomics@1.1.0", "human"])
    assert c.templates == ["ms-proteomics", "human"]
    assert c.versions["ms-proteomics"] == "1.1.0"


def test_contract_rejects_an_unavailable_pin():
    with pytest.raises(ValueError):
        template_contract(["ms-proteomics@9.9.9"])
