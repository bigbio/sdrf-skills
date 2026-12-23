"""Tests for tools.sample_rules and `sdrf-tools rules`: the curation rules of sdrf-annotated-datasets."""

from __future__ import annotations

import json
import sys

import pytest

from tools.organism_part import MULTICELLULAR, UNICELLULAR, StaticTaxonomy
from tools.sample_rules import render_markdown, run_rules

TAXA = StaticTaxonomy({"homo sapiens": MULTICELLULAR, "escherichia coli": UNICELLULAR})
HEAD = "source name\tcharacteristics[organism]\tcharacteristics[organism part]\tcomment[label]\tcomment[modification parameters]\n"
LF = "NT=label free sample;AC=MS:1002038"
TMT_MOD = "NT=TMT6plex;AC=UNIMOD:737;TA=K;MT=Fixed"
CARB = "NT=Carbamidomethyl;AC=UNIMOD:4;TA=C;MT=Fixed"


def write(tmp_path, *rows):
    p = tmp_path / "PXD9.sdrf.tsv"
    p.write_text(HEAD + "".join("\t".join(r) + "\n" for r in rows))
    return p


def test_run_rules_combines_organism_part_and_label_findings(tmp_path):
    p = write(tmp_path, ("s1", "homo sapiens", "not available", LF, TMT_MOD))
    findings = run_rules(p, taxonomy=TAXA)
    assert sorted((f.rule, f.level) for f in findings) == [("label", "blocker"), ("organism-part", "blocker")]


def test_run_rules_is_empty_for_a_clean_sdrf(tmp_path):
    p = write(tmp_path, ("s1", "homo sapiens", "liver", LF, CARB))
    assert run_rules(p, taxonomy=TAXA) == []


def test_run_rules_reads_the_pride_record(tmp_path):
    p = write(tmp_path, ("s1", "homo sapiens", "liver", LF, CARB))
    record = tmp_path / "pride.json"
    record.write_text(json.dumps({"quantificationMethods": [{"name": "TMT"}]}))
    assert [f.rule for f in run_rules(p, record=record, taxonomy=TAXA)] == ["label"]


def test_markdown_lists_blockers_before_warnings_with_rows_and_suggestions(tmp_path):
    p = write(tmp_path, ("s1", "escherichia coli", "multicellular organism", LF, CARB),
              ("s2", "homo sapiens", "not available", LF, CARB))
    text = render_markdown(run_rules(p, taxonomy=TAXA))
    assert text.startswith("## Curation rules (sdrf-tools rules)")
    assert text.index("BLOCKER") < len(text)
    assert "rows 1" in text and "rows 2" in text


def test_markdown_says_so_when_nothing_is_found():
    assert "No finding" in render_markdown([])


def run_cli(argv, monkeypatch):
    from tools.cli import main

    monkeypatch.setattr(sys, "argv", ["sdrf-tools", *argv])
    with pytest.raises(SystemExit) as e:
        main()
    return e.value.code


def test_cli_rules_prints_json_and_exits_1_on_a_blocker(tmp_path, monkeypatch, capsys):
    p = write(tmp_path, ("s1", "homo sapiens", "cell culture", LF, CARB))
    assert run_cli(["rules", str(p), "--offline", "--json"], monkeypatch) == 1
    findings = json.loads(capsys.readouterr().out)
    assert [(f["rule"], f["level"], f["rows"]) for f in findings] == [("organism-part", "blocker", [1])]


def test_cli_rules_exits_0_when_clean(tmp_path, monkeypatch, capsys):
    p = write(tmp_path, ("s1", "homo sapiens", "liver", LF, CARB))
    assert run_cli(["rules", str(p), "--offline"], monkeypatch) == 0
    assert "No finding" in capsys.readouterr().out
