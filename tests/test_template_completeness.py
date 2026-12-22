"""Tests for tools.template_completeness: `sdrf-tools completeness`, metric completeness/1."""

from __future__ import annotations

import json

import pytest

pytest.importorskip("sdrf_pipelines")

from tools import template_completeness as tc  # noqa: E402
from tools.json_schema import load_schema, schema_errors  # noqa: E402

MS = "proteomic profiling by mass spectrometry"

# Every required column of ms-proteomics 2.0.0 + human 1.1.0, filled.
BASE = {
    "source name": ["s1", "s2"],
    "characteristics[organism]": ["Homo sapiens", "Homo sapiens"],
    "characteristics[organism part]": ["liver", "liver"],
    "characteristics[disease]": ["normal", "normal"],
    "characteristics[age]": ["40Y", "50Y"],
    "characteristics[sex]": ["male", "female"],
    "assay name": ["run 1", "run 2"],
    "technology type": [MS, MS],
    "comment[data file]": ["a.raw", "b.raw"],
    "comment[proteomics data acquisition method]": ["NT=Data-Dependent Acquisition;AC=MS:1003221"] * 2,
    "comment[instrument]": ["NT=Q Exactive;AC=MS:1001911"] * 2,
    "comment[cleavage agent details]": ["NT=Trypsin;AC=MS:1001251"] * 2,
    "comment[label]": ["label free sample"] * 2,
    "comment[fraction identifier]": ["1", "1"],
}
DECL_HUMAN = ["NT=ms-proteomics;VV=v2.0.0", "NT=human;VV=v1.1.0"]


def sdrf(cols: dict[str, list[str]] | list[tuple[str, list[str]]], templates: list[str] | None = None) -> str:
    items = list(cols.items()) if isinstance(cols, dict) else list(cols)
    for t in templates or []:
        items.append(("comment[sdrf template]", [t] * len(items[0][1])))
    header = [name for name, _ in items]
    n = len(items[0][1])
    rows = ["\t".join(values[i] for _, values in items) for i in range(n)]
    return "\n".join(["\t".join(header)] + rows) + "\n"


def with_(**changes) -> dict[str, list[str]]:
    cols = dict(BASE)
    for k, v in changes.items():
        cols[k.replace("__", " ")] = v
    return cols


def col(report: tc.CompletenessReport, name: str) -> tc.ColumnResult:
    return next(c for c in report.columns if c.name == name)


def codes(report: tc.CompletenessReport) -> set[str]:
    return {i.code for i in report.issues}


# ---------------------------------------------------------------------------
# Template resolution
# ---------------------------------------------------------------------------

class TestTemplates:
    def test_declared_nt_syntax(self):
        r = tc.score_file(sdrf(BASE, DECL_HUMAN))
        assert r.templates_source == "declared"
        assert [(t["name"], t["status"], t["scored_version"]) for t in r.templates] == [
            ("ms-proteomics", "current", "2.0.0"), ("human", "current", "1.1.0")]
        assert r.metrics()["required_columns_present"]["present"] == r.metrics()["required_columns_present"]["total"]

    def test_free_text_syntax_scores_like_nt_syntax(self):
        nt = tc.score_file(sdrf(BASE, DECL_HUMAN))
        free = tc.score_file(sdrf(BASE, ["ms-proteomics v2.0.0", "human v1.1.0"]))
        assert free.templates_source == "declared"
        assert [t["status"] for t in free.templates] == ["current", "current"]
        assert free.metrics() == nt.metrics()
        assert [c.as_dict() for c in free.columns] == [c.as_dict() for c in nt.columns]

    def test_packed_declaration_cell(self):
        decl = tc.parse_declaration_cell("NT=ms-proteomics;VV=v2.0.0;NT=human;VV=v1.1.0")
        assert [(d.name, d.version) for d in decl] == [("ms-proteomics", "2.0.0"), ("human", "1.1.0")]
        assert tc.parse_declaration_cell("not available") == []
        assert [(d.name, d.version) for d in tc.parse_declaration_cell("human")] == [("human", None)]

    def test_inferred_when_nothing_declared(self):
        r = tc.score_file(sdrf(BASE))
        assert r.templates_source == "inferred"
        assert [t["name"] for t in r.templates] == ["ms-proteomics", "human"]
        assert all(t["status"] == "inferred" for t in r.templates)
        assert "inferred_templates" in codes(r)

    def test_inference_adds_a_technology_template(self):
        cols = {k: v for k, v in BASE.items() if k != "technology type"}
        r = tc.score_file(sdrf(cols))
        assert [t["name"] for t in r.templates] == ["ms-proteomics", "human"]
        assert r.missing_required == ["technology type"]

    def test_declaration_without_technology_template_gets_one(self):
        # human is not usable alone: the technology columns must still be scored
        r = tc.score_file(sdrf(BASE, ["NT=human;VV=v1.1.0"]))
        assert r.templates_source == "declared"
        assert [(t["name"], t["status"]) for t in r.templates] == [("human", "current"), ("ms-proteomics", "inferred")]
        assert "added_technology_template" in codes(r)
        assert "comment[instrument]" in {c.name for c in r.columns}
        assert r.metrics() == tc.score_file(sdrf(BASE, DECL_HUMAN)).metrics()
        assert schema_errors(load_schema("template-completeness"), json.loads(tc.to_json([r]))) == []
        assert "added_technology_template" not in codes(tc.score_file(sdrf(BASE, DECL_HUMAN)))

    def test_given_overrides_declaration(self):
        r = tc.score_file(sdrf(BASE, DECL_HUMAN), given=["ms-proteomics"])
        assert r.templates_source == "given"
        assert [t["name"] for t in r.templates] == ["ms-proteomics"]
        assert "characteristics[age]" not in {c.name for c in r.columns}

    def test_given_unknown_template_is_an_error(self):
        with pytest.raises(tc.CompletenessError):
            tc.score_file(sdrf(BASE), given=["no-such-template"])

    def test_inheritance_brings_ancestor_columns(self):
        cols = with_(**{"characteristics[cell line]": ["HeLa", "HeLa"],
                        "characteristics[cellosaurus accession]": ["CVCL_0030", "CVCL_0030"]})
        r = tc.score_file(sdrf(cols, ["NT=cell-lines;VV=v1.1.0"]))
        entry = r.templates[0]
        assert entry["chain"] == ["cell-lines", "sample-metadata", "base"]
        names = {c.name for c in r.columns}
        # base (data file), sample-metadata (organism) and cell-lines' own columns
        assert {"comment[data file]", "characteristics[organism]", "characteristics[cell line]"} <= names
        assert "base" in col(r, "comment[data file]").defined_by
        assert col(r, "characteristics[cell line]").defined_by == ["cell-lines"]
        assert col(r, "characteristics[cell line]").requirement == "required"

    def test_outdated_core_declaration(self):
        r = tc.score_file(sdrf(BASE, ["NT=ms-proteomics;VV=v1.1.0", "NT=human;VV=v1.1.0"]))
        ms = r.templates[0]
        assert (ms["name"], ms["declared_version"], ms["scored_version"], ms["status"]) == (
            "ms-proteomics", "1.1.0", "2.0.0", "outdated_declaration")
        assert "outdated_declaration" in codes(r)
        # scored exactly as the current declaration would be
        assert r.metrics() == tc.score_file(sdrf(BASE, DECL_HUMAN)).metrics()

    def test_outdated_sample_metadata_declaration(self):
        r = tc.score_file(sdrf(BASE, ["NT=sample-metadata;VV=v1.0.0", "NT=ms-proteomics;VV=v2.0.0"]))
        sm = next(t for t in r.templates if t["name"] == "sample-metadata")
        assert (sm["status"], sm["scored_version"]) == ("outdated_declaration", "2.0.0")

    def test_unknown_version_and_unknown_template(self):
        r = tc.score_file(sdrf(BASE, ["NT=ms-proteomics;VV=v9.9.9", "NT=imaginary;VV=v1.0.0"]))
        assert [t["status"] for t in r.templates] == ["unknown_version"]
        assert {"unknown_version", "unknown_template"} <= codes(r)

    def test_only_unknown_templates_falls_back_to_inference(self):
        r = tc.score_file(sdrf(BASE, ["NT=imaginary;VV=v1.0.0"]))
        assert r.templates_source == "inferred"
        assert {"unknown_template", "inferred_templates"} <= codes(r)

    def test_multi_template_union_and_order_independence(self):
        cols = with_(**{"characteristics[cell line]": ["HeLa", "HeLa"],
                        "characteristics[cellosaurus accession]": ["CVCL_0030", "CVCL_0030"]})
        decl = ["NT=ms-proteomics;VV=v2.0.0", "NT=human;VV=v1.1.0", "NT=cell-lines;VV=v1.1.0"]
        a = tc.score_file(sdrf(cols, decl))
        b = tc.score_file(sdrf(cols, list(reversed(decl))))
        names = {c.name for c in a.columns}
        assert {"characteristics[age]", "characteristics[cell line]", "comment[instrument]"} <= names
        # human requires the disease; ms-proteomics (via sample-metadata) only recommends it: strictest wins
        assert col(a, "characteristics[disease]").requirement == "required"
        assert a.metrics() == b.metrics()
        assert sorted(json.dumps(c.as_dict()) for c in a.columns) == sorted(json.dumps(c.as_dict()) for c in b.columns)

    def test_mutually_exclusive_templates_reported(self):
        r = tc.score_file(sdrf(BASE, DECL_HUMAN + ["NT=vertebrates;VV=v1.1.0"]))
        assert "mutually_exclusive_templates" in codes(r)

    def test_mutual_exclusion_listed_on_one_side_is_reported_in_either_order(self):
        # the manifest lists ms-proteomics under ms-metabolomics only
        for order in (["ms-proteomics", "ms-metabolomics"], ["ms-metabolomics", "ms-proteomics"]):
            assert "mutually_exclusive_templates" in codes(tc.score_file(sdrf(BASE), given=order)), order


# ---------------------------------------------------------------------------
# Cells
# ---------------------------------------------------------------------------

class TestCells:
    def test_not_available_is_unfilled(self):
        r = tc.score_file(sdrf(with_(**{"characteristics[age]": ["not available", "40Y"]}), DECL_HUMAN))
        age = col(r, "characteristics[age]")
        assert (age.filled, age.not_available_cells, age.fill_rate) == (1, 1, 0.5)

    def test_reserved_word_wrong_case_detected_and_reported(self):
        r = tc.score_file(sdrf(with_(**{"characteristics[age]": ["Not Available", "40Y"]}), DECL_HUMAN))
        age = col(r, "characteristics[age]")
        assert age.not_available_cells == 1 and age.filled == 1
        assert any(i.code == "reserved_word_case" and i.column == "characteristics[age]" for i in r.issues)

    def test_wrong_reserved_word_is_invalid(self):
        r = tc.score_file(sdrf(with_(**{"characteristics[age]": ["N/A", "unknown"]}), DECL_HUMAN))
        age = col(r, "characteristics[age]")
        assert (age.invalid_cells, age.filled) == (2, 0)
        assert any(i.code == "wrong_reserved_word" and i.count == 2 for i in r.issues)

    def test_not_applicable_where_permitted_is_an_exemption(self):
        r = tc.score_file(sdrf(with_(**{"characteristics[sex]": ["not applicable", "male"]}), DECL_HUMAN))
        sex = col(r, "characteristics[sex]")
        assert (sex.filled, sex.not_applicable_cells, sex.value_cells) == (2, 1, 1)
        assert r.metrics()["not_applicable_share"] > 0

    def test_not_applicable_where_not_permitted_is_unfilled(self):
        # characteristics[age] allows 'not available' but not 'not applicable'
        r = tc.score_file(sdrf(with_(**{"characteristics[age]": ["not applicable", "40Y"]}), DECL_HUMAN))
        org = col(r, "characteristics[age]")
        assert (org.filled, org.invalid_cells) == (1, 1)
        assert any(i.code == "reserved_word_not_allowed" for i in r.issues)

    def test_repeated_column_row_filled_when_any_occurrence_is(self):
        items = list(BASE.items()) + [
            ("comment[modification parameters]", ["NT=Oxidation;AC=UNIMOD:35;TA=M;MT=Variable"] * 2),
            ("comment[modification parameters]", ["NT=Carbamidomethyl;AC=UNIMOD:4;TA=C;MT=Fixed", ""]),
        ]
        r = tc.score_file(sdrf(items, DECL_HUMAN))
        mods = col(r, "comment[modification parameters]")
        assert (mods.occurrences, mods.filled, mods.fill_rate) == (2, 2, 1.0)

    def test_extra_columns_listed_not_scored(self):
        r = tc.score_file(sdrf(with_(**{"comment[my note]": ["x", "y"]}), DECL_HUMAN))
        assert "comment[my note]" in r.extra_columns
        assert "comment[my note]" not in {c.name for c in r.columns}


# ---------------------------------------------------------------------------
# Metrics and formula
# ---------------------------------------------------------------------------

class TestMetrics:
    def test_formula(self):
        r = tc.score_file(sdrf(with_(**{"characteristics[age]": ["not available", "40Y"]}), DECL_HUMAN))
        m = r.metrics()
        assert not m["capped"]
        expected = (2 * r.level_fill("required") + r.level_fill("recommended")) / 3
        assert m["completeness"] == round(expected, 4)
        req = [c for c in r.columns if c.requirement == "required"]
        assert m["required_cell_fill"] == round(sum(c.filled for c in req) / (2 * len(req)), 4)

    def test_missing_required_column_caps_the_score(self):
        cols = {k: v for k, v in BASE.items() if k != "characteristics[sex]"}
        r = tc.score_file(sdrf(cols, DECL_HUMAN))
        m = r.metrics()
        assert m["capped"] and m["completeness"] <= 0.5
        assert r.missing_required == ["characteristics[sex]"]
        rp = m["required_columns_present"]
        assert rp["present"] == rp["total"] - 1

    def test_distance_counts_cells(self):
        r = tc.score_file(sdrf(with_(**{"characteristics[age]": ["", "40Y"]}), DECL_HUMAN))
        d = r.distance()
        rec_missing = [c for c in r.columns if c.requirement == "recommended" and not c.present]
        assert d["missing_recommended_columns"] == [c.name for c in rec_missing]
        assert d["required_cells_to_fill"] == 1
        assert d["recommended_cells_to_fill"] == sum(c.unfilled for c in r.columns if c.requirement == "recommended")
        assert d["cells_to_fill"] == d["required_cells_to_fill"] + d["recommended_cells_to_fill"]

    def test_complete_file_scores_one(self):
        cols = dict(BASE)
        r0 = tc.score_file(sdrf(cols, DECL_HUMAN))
        for c in r0.columns:
            if c.requirement == "recommended" and not c.present:
                cols[c.name] = ["x", "y"]
        r = tc.score_file(sdrf(cols, DECL_HUMAN))
        assert r.metrics()["completeness"] == 1.0
        assert r.distance()["cells_to_fill"] == 0

    def test_no_data_rows(self):
        r = tc.score_file("\t".join(BASE) + "\tcomment[sdrf template]\n", given=["ms-proteomics"])
        assert r.rows == 0 and r.metrics()["completeness"] == 0.0
        assert "no_data_rows" in codes(r)


# ---------------------------------------------------------------------------
# Output
# ---------------------------------------------------------------------------

class TestOutput:
    def _reports(self):
        return [tc.score_file(sdrf(BASE, DECL_HUMAN)),
                tc.score_file(sdrf(with_(**{"characteristics[age]": ["N/A", "Not Available"]}))),
                tc.score_file(sdrf(BASE), given=["ms-proteomics@2.0.0", "human"])]

    def test_json_matches_schema(self):
        doc = json.loads(tc.to_json(self._reports()))
        assert doc["metric_version"] == tc.METRIC_VERSION == "completeness/1"
        assert schema_errors(load_schema("template-completeness"), doc) == []
        jsonschema = pytest.importorskip("jsonschema")
        jsonschema.Draft202012Validator(load_schema("template-completeness")).validate(doc)

    def test_schema_rejects_a_broken_report(self):
        doc = json.loads(tc.to_json(self._reports()[:1]))
        doc["reports"][0]["metrics"]["completeness"] = 1.5
        assert schema_errors(load_schema("template-completeness"), doc)

    def test_deterministic(self, tmp_path):
        p = tmp_path / "x.sdrf.tsv"
        p.write_text(sdrf(with_(**{"characteristics[age]": ["N/A", "40Y"]}), DECL_HUMAN))
        first = tc.to_json([tc.score_file(p)])
        tc._contract.cache_clear()
        second = tc.to_json([tc.score_file(p)])
        assert first == second
        assert tc.render_text(tc.score_file(p)) == tc.render_text(tc.score_file(p))

    def test_cli(self, tmp_path, capsys):
        p = tmp_path / "x.sdrf.tsv"
        p.write_text(sdrf(BASE, DECL_HUMAN))
        assert tc.main([str(p)], None, True) == 0
        doc = json.loads(capsys.readouterr().out)
        assert doc["reports"][0]["file"] == str(p)
        assert tc.main([str(p)]) == 0
        out = capsys.readouterr().out
        assert "completeness" in out and "templates (declared)" in out
        assert tc.main([str(p)], ["imaginary"]) == 2


# ---------------------------------------------------------------------------
# The shared requirement source
# ---------------------------------------------------------------------------

def test_contract_union_takes_the_strictest_requirement():
    from tools.contract import template_contract
    for order in (["ms-proteomics", "human"], ["human", "ms-proteomics"]):
        c = {x.name: x.requirement for x in template_contract(order).columns}
        assert c["characteristics[disease]"] == "required", order


def test_score_no_longer_requires_spec_2_recommended_columns():
    from tools.completeness import MS_PROTEOMICS_REQUIRED, score_sdrf
    for name in ("comment[technical replicate]", "comment[sdrf version]", "comment[modification parameters]"):
        assert name not in MS_PROTEOMICS_REQUIRED
    report = score_sdrf(sdrf(BASE, DECL_HUMAN))
    required = [i for i in report.completeness.issues if i.startswith("Missing required")]
    assert required == []
    assert not any("technical replicate" in i for i in report.design.issues)


def test_blank_header_is_reported_not_listed():
    items = list(BASE.items()) + [("", ["x", "y"])]
    r = tc.score_file(sdrf(items, DECL_HUMAN))
    assert "" not in r.extra_columns
    assert "blank_column_header" in codes(r)
    assert schema_errors(load_schema("template-completeness"), json.loads(tc.to_json([r]))) == []


# ---------------------------------------------------------------------------
# Found by scoring the published corpus
# ---------------------------------------------------------------------------

def test_prerelease_version_reads_without_a_doubled_v(tmp_path):
    # 'VV=v1.0.0-dev' is declared by real files; it used to print as 'declares vv1.0.0-dev'
    assert [d.version for d in tc.parse_declaration_cell("NT=human;VV=v1.0.0-dev")] == ["1.0.0-dev"]
    p = tmp_path / "x.sdrf.tsv"
    p.write_text(sdrf(BASE, ["NT=ms-proteomics;VV=v2.0.0", "NT=human;VV=v1.0.0-dev"]))
    r = tc.score_file(p)
    human = next(t for t in r.templates if t["name"] == "human")
    assert human["declared_version"] == "1.0.0-dev" and human["status"] == "unknown_version"
    assert not any("vv" in i.message for i in r.issues)


def test_empty_declared_name_is_no_declaration(tmp_path):
    p = tmp_path / "x.sdrf.tsv"
    p.write_text(sdrf(BASE, ["NT=;VV=", "@"]))
    r = tc.score_file(p)
    assert r.templates_source == "inferred"
    assert "unknown_template" not in codes(r)


def test_cli_scores_the_other_files_when_one_cannot_be_read(tmp_path, capsys):
    good = tmp_path / "good.sdrf.tsv"
    good.write_text(sdrf(BASE, DECL_HUMAN))
    bad = tmp_path / "bad.sdrf.tsv"
    bad.write_bytes(b"\xff\xfes\x00o\x00u\x00r\x00c\x00e\x00")  # UTF-16, not UTF-8
    with pytest.raises(tc.CompletenessError, match="UTF-8"):
        tc.score_file(bad)
    assert tc.main([str(bad), str(good), str(tmp_path / "missing.sdrf.tsv")], None, True) == 2
    out = capsys.readouterr()
    doc = json.loads(out.out)  # stdout stays valid JSON
    assert [r["file"] for r in doc["reports"]] == [str(good)]
    assert "bad.sdrf.tsv" in out.err and "missing.sdrf.tsv" in out.err
    assert tc.main([str(good)], ["imaginary"]) == 2
    assert "--template" in capsys.readouterr().err


# ---------------------------------------------------------------------------
# Review findings
# ---------------------------------------------------------------------------

META = {k: v for k, v in BASE.items()
        if k not in ("characteristics[organism]", "characteristics[organism part]", "characteristics[disease]",
                     "characteristics[age]", "characteristics[sex]")}
META = {**META, "characteristics[sample name]": ["m1", "m2"],
        "characteristics[environmental medium]": ["NT=soil;AC=ENVO:00001998"] * 2}


def test_metaproteomics_drops_the_sample_metadata_columns_it_excludes():
    # metaproteomics excludes sample-metadata (spec templates.yaml): with ms-proteomics, organism and
    # organism part are not required, as sdrf-pipelines' effective_schemas() (the validator) reads it
    from sdrf_pipelines.sdrf.schemas.registry import SchemaRegistry

    from tools.contract import template_contract
    reg = SchemaRegistry()
    union = ["metaproteomics", "ms-proteomics"]
    effective = {c.name for s in reg.effective_schemas(union).values() for c in s.columns}
    for order in (union, union[::-1]):
        names = {c.name for c in template_contract(order).columns}
        assert names == effective, order
        assert "characteristics[organism]" not in names
        assert "comment[instrument]" in names and "characteristics[environmental medium]" in names
    # a single template keeps its own columns
    assert "characteristics[organism]" in {c.name for c in template_contract(["ms-proteomics"]).columns}
    r = tc.score_file(sdrf(META, ["NT=ms-proteomics;VV=v2.0.0", "NT=metaproteomics;VV=v1.0.0"]))
    assert r.missing_required == []
    assert not r.metrics()["capped"]


def test_cli_keeps_going_when_a_file_cannot_be_opened(tmp_path, capsys, monkeypatch):
    from pathlib import Path
    good = tmp_path / "good.sdrf.tsv"
    good.write_text(sdrf(BASE, DECL_HUMAN))
    locked = tmp_path / "locked.sdrf.tsv"
    locked.write_text(sdrf(BASE, DECL_HUMAN))
    real = Path.read_text

    def read_text(self, *a, **kw):  # chmod 000 does not stop root, so simulate the denial
        if self.name == "locked.sdrf.tsv":
            raise PermissionError(13, "Permission denied", str(self))
        return real(self, *a, **kw)

    monkeypatch.setattr(Path, "read_text", read_text)
    assert tc.main([str(locked), str(good)], None, True) == 2
    out = capsys.readouterr()
    assert [r["file"] for r in json.loads(out.out)["reports"]] == [str(good)]
    assert "locked.sdrf.tsv" in out.err and "Permission denied" in out.err


def test_all_failed_batch_output_matches_the_schema(tmp_path, capsys):
    assert tc.main([str(tmp_path / "missing.sdrf.tsv")], None, True) == 2
    doc = json.loads(capsys.readouterr().out)
    assert doc["reports"] == []
    assert schema_errors(load_schema("template-completeness"), doc) == []


def test_conflicting_pins_for_one_template_are_rejected(tmp_path, capsys):
    # the entry contract (argument order) and the scoring contract (sorted) used to keep different
    # pins: scored_version said 1.1.0 while the columns came from 2.0.0
    with pytest.raises(tc.CompletenessError, match="ms-proteomics"):
        tc.score_file(sdrf(BASE), given=["ms-proteomics@2.0.0", "ms-proteomics@1.1.0"])
    p = tmp_path / "x.sdrf.tsv"
    p.write_text(sdrf(BASE))
    assert tc.main([str(p)], ["ms-proteomics@2.0.0", "ms-proteomics@1.1.0"]) == 2
    assert "--template" in capsys.readouterr().err
    # the same pin twice, or a bare name next to its pin, is not a conflict
    r = tc.score_file(sdrf(BASE), given=["ms-proteomics@2.0.0", "human", "ms-proteomics"])
    assert [(t["name"], t["scored_version"]) for t in r.templates] == [("ms-proteomics", "2.0.0"), ("human", "1.1.0")]


def test_not_available_where_not_permitted_is_invalid():
    # comment[label] permits neither reserved word; the schema counts such a cell in invalid_cells
    r = tc.score_file(sdrf(with_(**{"comment[label]": ["not available", "label free sample"]}), DECL_HUMAN))
    label = col(r, "comment[label]")
    assert (label.filled, label.invalid_cells, label.not_available_cells) == (1, 1, 0)
    assert any(i.code == "reserved_word_not_allowed" and i.column == "comment[label]" for i in r.issues)
    assert "1 invalid" in tc.render_text(r)


def test_quality_score_exposes_its_requirement_basis(monkeypatch):
    # sdrf-tools score falls back to built-in lists when the registry cannot resolve the templates;
    # the campaign compares scores across rounds, so the basis must be visible
    from tools.completeness import score_sdrf
    normal = score_sdrf(sdrf(BASE, DECL_HUMAN))
    assert normal.requirement_basis == "templates"
    assert "fallback" not in normal.summary()

    def broken(*a, **kw):
        raise RuntimeError("registry unavailable")

    monkeypatch.setattr(tc, "resolve_templates", broken)
    fallback = score_sdrf(sdrf(BASE, DECL_HUMAN))
    assert fallback.requirement_basis == "fallback lists"
    assert "fallback" in fallback.completeness.issues[0]
    assert "requirement levels: fallback lists" in fallback.summary()


def test_cli_does_not_score_a_missing_name_as_inline_content(tmp_path, capsys, monkeypatch):
    # parse_sdrf reads a missing name without a suffix or a separator as TSV text; the CLI must not
    # report such a name as scored
    monkeypatch.chdir(tmp_path)
    good = tmp_path / "good.sdrf.tsv"
    good.write_text(sdrf(BASE, DECL_HUMAN))
    assert tc.main(["nosuchfile", str(good)], None, True) == 2
    out = capsys.readouterr()
    assert [r["file"] for r in json.loads(out.out)["reports"]] == [str(good)]
    assert "nosuchfile" in out.err


def test_cli_keeps_going_when_a_field_is_over_the_csv_limit(tmp_path, capsys):
    import csv
    big = tmp_path / "big.sdrf.tsv"
    big.write_text("source name\tcomment[data file]\ns1\t" + "x" * (csv.field_size_limit() + 1) + "\n")
    good = tmp_path / "good.sdrf.tsv"
    good.write_text(sdrf(BASE, DECL_HUMAN))
    assert tc.main([str(big), str(good)], None, True) == 2
    out = capsys.readouterr()
    assert [r["file"] for r in json.loads(out.out)["reports"]] == [str(good)]
    assert "big.sdrf.tsv" in out.err and "TSV" in out.err
