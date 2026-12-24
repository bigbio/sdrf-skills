"""Tests for tools.organism_part: the organism-part curation rules of sdrf-annotated-datasets.

The SDRF specification accepts `not available` for characteristics[organism part]; the curated corpus does not.
These rules are that curation policy, not specification checks.
"""

from __future__ import annotations

import pytest

from tools.cellline_db import CellLineDatabase
from tools.organism_part import (
    METAGENOME,
    MULTICELLULAR,
    UNICELLULAR,
    StaticTaxonomy,
    check_organism_part,
    kind_from_lineage,
)

TAXA = StaticTaxonomy({
    "homo sapiens": MULTICELLULAR,
    "caenorhabditis elegans": MULTICELLULAR,
    "escherichia coli": UNICELLULAR,
    "saccharomyces cerevisiae": UNICELLULAR,
})


@pytest.fixture(scope="module")
def celllines() -> CellLineDatabase:
    db = CellLineDatabase()
    db.load()
    return db


def sdrf(rows, extra=()):
    """SDRF text with organism, organism part and any extra (header, values-per-row) columns."""
    head = ["source name", "characteristics[organism]", "characteristics[organism part]", *[h for h, _ in extra]]
    lines = ["\t".join(head)]
    for i, (organism, part) in enumerate(rows):
        lines.append("\t".join([f"s{i + 1}", organism, part, *[vals[i] for _, vals in extra]]))
    return "\n".join(lines) + "\n"


def check(text, celllines=None):
    return check_organism_part(text, taxonomy=TAXA, celllines=celllines)


def levels(findings):
    return [f.level for f in findings]


# --- blocked values --------------------------------------------------------------------------

def test_not_available_is_a_blocker():
    findings = check(sdrf([("homo sapiens", "not available")]))
    assert levels(findings) == ["blocker"]
    assert findings[0].rows == [1]


@pytest.mark.parametrize("value", ["cell culture", "Cell Culture", "cell", "cells", "cell line", "primary cell", ""])
def test_placeholder_values_are_blockers(value):
    assert levels(check(sdrf([("homo sapiens", value)]))) == ["blocker"]


def test_a_real_anatomical_value_passes():
    assert check(sdrf([("homo sapiens", "liver")])) == []


def test_rows_with_the_same_problem_are_reported_once_with_their_numbers():
    findings = check(sdrf([("homo sapiens", "liver"), ("homo sapiens", "not available"), ("homo sapiens", "not available")]))
    assert len(findings) == 1
    assert findings[0].rows == [2, 3]


def test_a_missing_organism_part_column_is_a_blocker():
    text = "source name\tcharacteristics[organism]\ns1\thomo sapiens\n"
    assert levels(check_organism_part(text, taxonomy=TAXA)) == ["blocker"]


def test_every_organism_part_column_is_checked():
    text = ("source name\tcharacteristics[organism]\tcharacteristics[organism part]\tcharacteristics[organism part]\n"
            "s1\thomo sapiens\tliver\tnot available\n")
    assert levels(check_organism_part(text, taxonomy=TAXA)) == ["blocker"]


# --- not applicable -----------------------------------------------------------------------------

def test_not_applicable_passes_for_a_unicellular_organism():
    assert check(sdrf([("escherichia coli", "not applicable")])) == []


def test_not_applicable_is_a_blocker_for_a_multicellular_organism():
    assert levels(check(sdrf([("homo sapiens", "not applicable")]))) == ["blocker"]


def test_not_applicable_passes_for_a_metagenome_by_name():
    assert check(sdrf([("human gut metagenome", "not applicable")])) == []


def test_not_applicable_passes_for_synthetic_material():
    text = sdrf([("homo sapiens", "not applicable")], extra=[("characteristics[material type]", ["synthetic"])])
    assert check(text) == []


def test_not_applicable_for_an_unclassified_organism_is_a_warning():
    findings = check(sdrf([("unknown bug", "not applicable")]))
    assert levels(findings) == ["warning"]


# --- whole organisms ---------------------------------------------------------------------------

def test_multicellular_organism_passes_for_a_multicellular_organism():
    assert check(sdrf([("caenorhabditis elegans", "multicellular organism")])) == []


def test_multicellular_organism_is_a_blocker_for_a_unicellular_organism():
    assert levels(check(sdrf([("saccharomyces cerevisiae", "multicellular organism")]))) == ["blocker"]


# --- cell lines -----------------------------------------------------------------------------------

def test_cell_culture_on_a_known_cell_line_suggests_its_tissue_of_origin(celllines):
    text = sdrf([("homo sapiens", "cell culture")], extra=[("characteristics[cell line]", ["HeLa"])])
    findings = check(text, celllines)
    assert levels(findings) == ["blocker"]
    assert findings[0].suggestion == "uterine cervix"


def test_a_cell_line_with_its_tissue_of_origin_passes(celllines):
    text = sdrf([("homo sapiens", "kidney")], extra=[("characteristics[cell line]", ["HEK293"])])
    assert check(text, celllines) == []


def test_a_cell_line_with_a_different_organism_part_is_a_warning(celllines):
    text = sdrf([("homo sapiens", "liver")], extra=[("characteristics[cell line]", ["MCF-7"])])
    findings = check(text, celllines)
    assert levels(findings) == ["warning"]
    assert findings[0].suggestion.lower() == "breast"


# --- lineage classification ------------------------------------------------------------------------

@pytest.mark.parametrize("lineage,kind", [
    ({1, 131567, 2759, 33208, 7742, 9606}, MULTICELLULAR),   # human: Metazoa
    ({1, 131567, 2759, 33090, 3193, 3702}, MULTICELLULAR),   # Arabidopsis: Embryophyta
    ({1, 131567, 2759, 4751, 147538, 5062}, MULTICELLULAR),  # Aspergillus: Pezizomycotina
    ({1, 131567, 2759, 4751, 147537, 4932}, UNICELLULAR),    # yeast: Saccharomycotina
    ({1, 131567, 2, 1224, 562}, UNICELLULAR),                # E. coli: Bacteria
    ({1, 131567, 2759, 4751, 5204, 5302, 155616, 5207}, UNICELLULAR),  # Cryptococcus: a yeast in Agaricomycotina
    ({1, 131567, 2157, 2242}, UNICELLULAR),                  # Archaea
    ({1, 10239, 11676}, UNICELLULAR),                        # a virus: no anatomy
    ({1, 131567, 2759, 5794, 5833}, UNICELLULAR),            # Plasmodium: other eukaryote
    ({1, 12908, 408169, 410657, 408170}, METAGENOME),        # human gut metagenome
    ({1, 28384}, None),                                      # other sequences: unknown
])
def test_kind_from_lineage(lineage, kind):
    assert kind_from_lineage(lineage) == kind


# --- OLS-backed taxonomy --------------------------------------------------------------------------

from tools.ols_client import OLSClient, OLSTerm  # noqa: E402
from tools.organism_part import OLSTaxonomy, default_taxonomy  # noqa: E402


def test_ols_client_returns_ancestor_ids_with_the_term_itself(monkeypatch):
    client = OLSClient()
    seen = {}

    def fake_get(endpoint, params=None):
        seen["endpoint"], seen["params"] = endpoint, params
        return {"_embedded": {"terms": [{"obo_id": "NCBITaxon:1"}, {"obo_id": "NCBITaxon:2"}, {"obo_id": "NCBITaxon:561"}]}}

    monkeypatch.setattr(client, "_get", fake_get)
    assert client.get_ancestor_ids("NCBITaxon:562") == {1, 2, 561, 562}
    assert seen["endpoint"].endswith("/hierarchicalAncestors")
    assert seen["params"]["size"] >= 500


class StubClient:
    """Stands in for OLSClient's two NCBITaxon calls; records what was asked."""

    def __init__(self, lineages, fail=False):
        self.lineages, self.fail, self.searched = lineages, fail, []

    def search_term(self, query, ontology_id=None, exact=False, rows=10):
        self.searched.append(query)
        if self.fail:
            raise ConnectionError("offline")
        hit = self.lineages.get(query.lower())
        return [OLSTerm(iri="", label=query, short_form=hit[0], ontology_name="ncbitaxon")] if hit else []

    def get_ancestor_ids(self, accession):
        return next(lin for acc, lin in self.lineages.values() if acc.replace("_", ":") == accession)


def test_ols_taxonomy_prefers_the_offline_table():
    client = StubClient({})
    taxa = OLSTaxonomy(client, offline=StaticTaxonomy({"homo sapiens": MULTICELLULAR}))
    assert taxa.kind("Homo sapiens") == MULTICELLULAR
    assert client.searched == []


def test_ols_taxonomy_classifies_an_unknown_name_by_its_lineage():
    client = StubClient({"vibrio cholerae": ("NCBITaxon:666", {1, 131567, 2, 1224, 666})})
    taxa = OLSTaxonomy(client, offline=StaticTaxonomy({}))
    assert taxa.kind("Vibrio cholerae") == UNICELLULAR
    assert taxa.kind("Vibrio cholerae") == UNICELLULAR
    assert client.searched == ["Vibrio cholerae"]  # cached after the first lookup


def test_ols_taxonomy_returns_none_when_ols_is_unreachable():
    taxa = OLSTaxonomy(StubClient({}, fail=True), offline=StaticTaxonomy({}))
    assert taxa.kind("Vibrio cholerae") is None


def test_ols_taxonomy_returns_none_for_a_name_ncbitaxon_does_not_have():
    taxa = OLSTaxonomy(StubClient({}), offline=StaticTaxonomy({}))
    assert taxa.kind("not a species") is None


@pytest.mark.parametrize("name,kind", [
    ("homo sapiens", MULTICELLULAR), ("mus musculus", MULTICELLULAR), ("arabidopsis thaliana", MULTICELLULAR),
    ("caenorhabditis elegans", MULTICELLULAR), ("escherichia coli", UNICELLULAR),
    ("saccharomyces cerevisiae", UNICELLULAR), ("plasmodium falciparum", UNICELLULAR),
])
def test_the_default_offline_table_classifies_frequent_organisms(name, kind):
    assert default_taxonomy(offline_only=True).kind(name) == kind


def test_ols_taxonomy_accepts_the_underscore_short_form_ols_search_returns():
    """OLS /search reports short_form as NCBITaxon_666, not NCBITaxon:666."""
    client = StubClient({"vibrio cholerae": ("NCBITaxon_666", {1, 131567, 2, 1224, 666})})
    assert OLSTaxonomy(client, offline=StaticTaxonomy({})).kind("Vibrio cholerae") == UNICELLULAR


def test_ols_client_ancestor_ids_accept_the_underscore_form(monkeypatch):
    client = OLSClient()
    monkeypatch.setattr(client, "_get", lambda endpoint, params=None: {"_embedded": {"terms": [{"obo_id": "NCBITaxon:2"}]}})
    assert client.get_ancestor_ids("NCBITaxon_562") == {2, 562}


@pytest.mark.parametrize("value", ["culture medium", "cell suspension culture"])
def test_culture_terms_are_blockers(value):
    assert levels(check(sdrf([("homo sapiens", value)]))) == ["blocker"]


@pytest.mark.parametrize("value", ["HeLa cell", "hela", "HeLa cells"])
def test_the_cell_line_named_as_its_own_organism_part_is_a_blocker(celllines, value):
    text = sdrf([("homo sapiens", value)], extra=[("characteristics[cell line]", ["HeLa"])])
    findings = check(text, celllines)
    assert levels(findings) == ["blocker"]
    assert findings[0].suggestion == "uterine cervix"


class OneLineDatabase:
    """A cell-line database holding one line, for origins the curated table writes as placeholders."""

    def __init__(self, origin):
        from tools.cellline_db import CellLineEntry, MatchResult
        entry = CellLineEntry.from_row({"cell line": "X1", "organism": "homo sapiens", "organism part": origin})
        self.result = MatchResult(query="X1", entry=entry, match_type="exact", confidence=1.0, matched_name="X1")

    def find(self, query):
        return self.result


def test_an_unknown_tissue_of_origin_gives_no_suggestion():
    text = sdrf([("homo sapiens", "cell culture")], extra=[("characteristics[cell line]", ["X1"])])
    findings = check(text, OneLineDatabase("unknown"))
    assert levels(findings) == ["blocker"]
    assert findings[0].suggestion is None


# Review fixes: red and green seaweeds, and a cell line given by its Cellosaurus accession.
@pytest.mark.parametrize("lineage", [
    {1, 131567, 2759, 2763, 2806, 2769},   # Chondrus crispus (Florideophyceae)
    {1, 131567, 2759, 2763, 2797, 2798},   # Porphyra (Bangiophyceae)
    {1, 131567, 2759, 33090, 3041, 33103, 3118},  # Ulva lactuca (Ulvophyceae)
])
def test_seaweeds_are_multicellular(lineage):
    assert kind_from_lineage(lineage) == MULTICELLULAR


def test_chlamydomonas_stays_unicellular():
    assert kind_from_lineage({1, 131567, 2759, 33090, 3041, 3166, 3052, 3055}) == UNICELLULAR


def test_a_local_alias_with_an_accession_still_gets_the_tissue_of_origin(celllines):
    text = sdrf([("homo sapiens", "cell culture")], extra=[("characteristics[cell line]", ["NT=lab hela;AC=CVCL_0030"])])
    findings = check(text, celllines)
    assert levels(findings) == ["blocker"] and findings[0].suggestion == "uterine cervix"


def test_the_cell_line_name_is_a_blocker_when_the_line_is_given_by_accession(celllines):
    text = sdrf([("homo sapiens", "HeLa")], extra=[("characteristics[cell line]", ["CVCL_0030"])])
    assert levels(check(text, celllines)) == ["blocker"]


# --- cell-line rows: tissue of origin (bigbio/sdrf-skills#261) ------------------------------------

@pytest.mark.parametrize("value", ["epithelial cell", "thyroid cancer cell", "Cultured cells", "cell culture supernatant",
                                   "HeLa cell line"])
def test_a_cell_or_culture_term_on_a_cell_line_row_is_a_blocker(celllines, value):
    text = sdrf([("homo sapiens", value)], extra=[("characteristics[cell line]", ["HeLa"])])
    findings = check(text, celllines)
    assert levels(findings) == ["blocker"]
    assert findings[0].suggestion == "uterine cervix"
    assert "characteristics[cell type]" in findings[0].message


def test_a_cell_term_on_an_unknown_cell_line_is_a_blocker_without_suggestion(celllines):
    text = sdrf([("homo sapiens", "thyroid cancer cell")], extra=[("characteristics[cell line]", ["in-house TC-9"])])
    findings = check(text, celllines)
    assert levels(findings) == ["blocker"] and findings[0].suggestion is None


def test_a_cell_term_without_a_cell_line_is_left_to_other_checks(celllines):
    text = sdrf([("homo sapiens", "epithelial cell")], extra=[("characteristics[cell line]", ["not applicable"])])
    assert check(text, celllines) == []


def test_a_cell_layer_is_anatomy_not_a_cell_term():
    text = sdrf([("homo sapiens", "ganglion cell layer of retina")], extra=[("characteristics[cell line]", ["in-house R1"])])
    assert check(text) == []


def test_not_applicable_on_a_known_cell_line_suggests_its_tissue_of_origin(celllines):
    text = sdrf([("homo sapiens", "not applicable")], extra=[("characteristics[cell line]", ["HeLa"])])
    findings = check(text, celllines)
    assert levels(findings) == ["blocker"] and findings[0].suggestion == "uterine cervix"


def test_a_metastatic_line_takes_its_primary_tissue(celllines):
    text = sdrf([("homo sapiens", "breast")], extra=[("characteristics[cell line]", ["MCF7"])])
    assert check(text, celllines) == []


def test_the_metastatic_site_of_a_line_is_a_warning_pointing_to_sampling_site(celllines):
    text = sdrf([("homo sapiens", "pleural effusion")], extra=[("characteristics[cell line]", ["MCF7"])])
    findings = check(text, celllines)
    assert levels(findings) == ["warning"] and findings[0].suggestion == "breast"
    assert "characteristics[sampling site]" in findings[0].message


@pytest.mark.parametrize("origin,label", [("Haematopoietic and Lymphoid", "hemolymphoid system"),
                                          ("Soft Tissue", "connective tissue"), ("Skin", "skin of body")])
def test_table_values_that_are_not_uberon_labels_are_suggested_as_uberon_labels(origin, label):
    text = sdrf([("homo sapiens", "cell culture")], extra=[("characteristics[cell line]", ["X1"])])
    assert check(text, OneLineDatabase(origin))[0].suggestion == label


def test_a_label_inside_the_uberon_label_counts_as_the_same_place(celllines):
    text = sdrf([("homo sapiens", "cervix")], extra=[("characteristics[cell line]", ["HeLa"])])
    assert check(text, celllines) == []


@pytest.mark.parametrize("line,value", [
    ("HT-1080", "soft tissue"), ("FaDu", "head and neck"), ("SNU-245", "biliary tract"), ("CA46", "ascites"),
])
def test_the_table_value_itself_is_not_a_different_place(celllines, line, value):
    text = sdrf([("homo sapiens", value)], extra=[("characteristics[cell line]", [line])])
    assert check(text, celllines) == []
