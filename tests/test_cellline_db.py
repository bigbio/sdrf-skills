"""Tests for tools.cellline_db — cell line metadata database."""

from __future__ import annotations

import csv
import tempfile
from pathlib import Path

import pytest

from tools.cellline_db import (
    CellLineDatabase,
    CellLineEntry,
    MatchResult,
    annotate_sdrf_celllines,
    estimate_developmental_stage,
    DEFAULT_DB_PATH,
    NO_TISSUE,
    UBERON_ORGANISM_PART,
    organism_part_line,
    uberon_organism_part,
)


# ---------------------------------------------------------------------------
# Inline fixture for tests that don't need the full database
# ---------------------------------------------------------------------------

MINI_DB_TSV = (
    "cell line\tcellosaurus name\tcellosaurus accession\tbto cell line\t"
    "organism\torganism part\tsampling site\tage\tdevelopmental stage\tsex\t"
    "ancestry category\tdisease\tcell type\tMaterial type\tsynonyms\tcurated\n"
    "HeLa\tHeLa\tCVCL_0030\tHeLa cell\tHomo sapiens\tCervix\tCervix\t31Y\t"
    "Adult\tFemale\tAfrican American\tCervical adenocarcinoma\tepithelial\tcell\t"
    "HELA;He La;HeLa-CCL2\tcurated\n"
    "MCF-7\tMCF-7\tCVCL_0031\tMCF-7 cell\tHomo sapiens\tBreast\tBreast\t69Y\t"
    "Adult\tFemale\tCaucasian\tBreast carcinoma\tnot available\tcell\t"
    "MCF7;BR_MCF7\tcurated\n"
    "HL-60\tHL-60\tCVCL_0002\tHL-60 cell\tHomo sapiens\tBlood\tPeripheral blood\t"
    "36Y\tAdult\tFemale\tCaucasian\tAcute myeloid leukemia\tnot available\tcell\t"
    "HL60;HL 60\tcurated\n"
    "A549\tA-549\tCVCL_0023\tA549 cell\tHomo sapiens\tLung\tLung\t58Y\t"
    "Adult\tMale\tCaucasian\tLung carcinoma\tepithelial\tcell\t"
    "A-549;LC_A549\tcurated\n"
)


@pytest.fixture
def mini_db_path(tmp_path: Path) -> Path:
    """Write the mini DB to a temp file and return its path."""
    p = tmp_path / "mini-cl-db.tsv"
    p.write_text(MINI_DB_TSV)
    return p


@pytest.fixture
def mini_db(mini_db_path: Path) -> CellLineDatabase:
    """Load the mini DB."""
    db = CellLineDatabase()
    db.load(mini_db_path, synonyms_path=None)
    return db


# ---------------------------------------------------------------------------
# Unit tests (no database needed)
# ---------------------------------------------------------------------------

class TestCellLineEntry:
    def test_from_row(self):
        row = {
            "cell line": "HeLa",
            "cellosaurus name": "HeLa",
            "cellosaurus accession": "CVCL_0030",
            "bto cell line": "HeLa cell",
            "organism": "Homo sapiens",
            "organism part": "Cervix",
            "sampling site": "Cervix",
            "age": "31Y",
            "developmental stage": "Adult",
            "sex": "Female",
            "ancestry category": "African American",
            "disease": "Cervical adenocarcinoma",
            "cell type": "epithelial",
            "Material type": "cell",
            "synonyms": "HELA; HeLa S3; HeLa-S3",
            "curated": "curated",
        }
        entry = CellLineEntry.from_row(row)
        assert entry.cell_line == "HeLa"
        assert entry.cellosaurus_accession == "CVCL_0030"
        assert entry.organism == "Homo sapiens"
        assert len(entry.synonyms) == 3
        assert "HELA" in entry.synonyms

    def test_all_names(self):
        entry = CellLineEntry(
            cell_line="MCF-7",
            cellosaurus_name="MCF-7",
            cellosaurus_accession="CVCL_0031",
            synonyms=["MCF7", "BR_MCF7"],
        )
        names = entry.all_names()
        assert "MCF-7" in names
        assert "CVCL_0031" in names
        assert "MCF7" in names

    def test_enrichment_dict(self):
        entry = CellLineEntry(
            cell_line="A549",
            organism="Homo sapiens",
            disease="Lung carcinoma",
        )
        d = entry.to_enrichment_dict()
        assert d["organism"] == "Homo sapiens"
        assert d["disease"] == "Lung carcinoma"
        assert "cell line" not in d  # not in enrichment


class TestDevelopmentalStage:
    def test_infant(self):
        assert estimate_developmental_stage("1Y") == "Infant"

    def test_children(self):
        assert estimate_developmental_stage("5Y") == "Children"

    def test_adult(self):
        assert estimate_developmental_stage("30Y") == "Adult"

    def test_elderly(self):
        assert estimate_developmental_stage("70Y") == "Elderly"

    def test_not_available(self):
        assert estimate_developmental_stage("not available") == "not available"


# ---------------------------------------------------------------------------
# Database tests (use mini fixture — always runs)
# ---------------------------------------------------------------------------

class TestCellLineDatabase:
    def test_load_size(self, mini_db: CellLineDatabase):
        assert mini_db.size == 4

    def test_exact_match_hela(self, mini_db: CellLineDatabase):
        result = mini_db.find("HeLa")
        assert result.entry is not None
        assert result.match_type == "exact"
        assert result.confidence == 1.0
        assert result.entry.organism == "Homo sapiens"

    def test_exact_match_case_insensitive(self, mini_db: CellLineDatabase):
        result = mini_db.find("hela")
        assert result.entry is not None
        assert result.match_type == "exact"
        assert result.entry.cell_line == "HeLa"

    def test_exact_match_mcf7(self, mini_db: CellLineDatabase):
        result = mini_db.find("MCF-7")
        assert result.entry is not None
        assert result.entry.disease == "Breast carcinoma"

    def test_exact_match_a549(self, mini_db: CellLineDatabase):
        result = mini_db.find("A549")
        assert result.entry is not None
        assert result.entry.organism_part == "Lung"

    def test_accession_match(self, mini_db: CellLineDatabase):
        result = mini_db.find("CVCL_0002")
        assert result.entry is not None
        assert result.match_type == "exact"
        assert result.entry.cell_line == "HL-60"

    def test_synonym_match(self, mini_db: CellLineDatabase):
        result = mini_db.find("HL60")
        assert result.entry is not None
        assert result.entry.cell_line == "HL-60"

    def test_number_continued_is_not_a_synonym(self, mini_db: CellLineDatabase):
        # HL-605 is not HL-60 (as Kasumi-10 is not Kasumi-1, SNU-17 not SNU-1)
        result = mini_db.find("HL-605")
        assert result.match_type not in ("exact", "synonym", "prefix")

    def test_shorter_query_is_not_a_synonym(self, mini_db: CellLineDatabase):
        # a query that is only the start of a name (BT54 vs BT-549) names another line or none
        result = mini_db.find("BR_MCF")
        assert result.match_type not in ("exact", "synonym", "prefix")

    def test_modified_line_is_a_prefix_match(self, mini_db: CellLineDatabase):
        result = mini_db.find("HeLa-GFP")
        assert result.entry is not None and result.entry.cell_line == "HeLa"
        assert result.match_type == "prefix"
        assert result.confidence < 0.9

    def test_not_found(self, mini_db: CellLineDatabase):
        result = mini_db.find("COMPLETELY_FAKE_CELLLINE_12345")
        assert result.entry is None
        assert result.match_type == "none"

    def test_not_available_skipped(self, mini_db: CellLineDatabase):
        result = mini_db.find("not available")
        assert result.entry is None
        assert result.match_type == "none"

    def test_find_all(self, mini_db: CellLineDatabase):
        results = mini_db.find_all(["HeLa", "MCF-7", "FAKE"])
        assert len(results) == 3
        assert results[0].entry is not None
        assert results[0].query == "HeLa"
        assert results[1].entry is not None
        assert results[1].query == "MCF-7"
        assert results[2].entry is None
        assert results[2].query == "FAKE"

    def test_find_all_preserves_query(self, mini_db: CellLineDatabase):
        """find_all should preserve the original query string for each result."""
        results = mini_db.find_all(["HeLa", "hela"])
        assert results[0].query == "HeLa"
        assert results[1].query == "hela"
        assert results[0].entry == results[1].entry


class TestAnnotateSdrfCelllines:
    def test_annotate_with_cell_line_column(self, mini_db_path: Path):
        content = (
            "source name\tcharacteristics[cell line]\tassay name\n"
            "s1\tHeLa\trun1\n"
            "s2\tMCF-7\trun2\n"
            "s3\tFAKELINE\trun3\n"
        )
        enriched, report = annotate_sdrf_celllines(content, db_path=mini_db_path,
                                                    synonyms_path=None)
        assert report.total_rows == 3
        assert report.matched >= 2
        assert report.unmatched <= 1
        assert "suggested[organism]" in enriched
        assert "match_type" in enriched

    def test_annotate_without_cell_line_column(self, mini_db_path: Path):
        content = (
            "source name\tcharacteristics[organism]\tassay name\n"
            "s1\tHomo sapiens\trun1\n"
        )
        _, report = annotate_sdrf_celllines(content, db_path=mini_db_path,
                                             synonyms_path=None)
        assert report.unmatched == report.total_rows

    def test_report_summary(self, mini_db_path: Path):
        content = (
            "source name\tcharacteristics[cell line]\tassay name\n"
            "s1\tHeLa\trun1\n"
        )
        _, report = annotate_sdrf_celllines(content, db_path=mini_db_path,
                                             synonyms_path=None)
        summary = report.summary()
        assert "Cell Line Annotation Report" in summary

    def test_report_summary_names_the_closest_line_of_a_misspelling(self, mini_db_path: Path):
        _, report = annotate_sdrf_celllines("source name\tcharacteristics[cell line]\tassay name\ns1\tHeLla\trun1\n",
                                            db_path=mini_db_path, synonyms_path=None)
        assert "HeLla (closest name: HeLa; most often another line)" in report.summary()


# ---------------------------------------------------------------------------
# Smoke test: bundled database exists
# ---------------------------------------------------------------------------

class TestBundledDatabase:
    @pytest.mark.skipif(not DEFAULT_DB_PATH.exists(),
                        reason="Bundled cell line database not present")
    def test_bundled_db_exists_and_loads(self):
        """Verify the bundled cl-annotations-db.tsv loads successfully."""
        db = CellLineDatabase()
        db.load()
        assert db.size > 100

    @pytest.mark.parametrize("accession, column, value", [
        ("CVCL_0006", "disease", "Childhood acute monocytic leukemia"),  # THP-1, was megakaryoblastic
        ("CVCL_0064", "disease", "Childhood acute monocytic leukemia"),  # MV4-11, was megakaryoblastic
        ("CVCL_0589", "disease", "Childhood acute myeloid leukemia with maturation"),  # Kasumi-1
        ("CVCL_3079", "disease", "Gallbladder carcinoma"),  # NOZ, was bladder
        ("CVCL_1992", "disease", "Melanoma"),  # COLO 699 is a CHL-1 derivative
        ("CVCL_2889", "disease", "Alk-negative anaplastic large cell lymphoma"),  # DL-40, was ALK-positive
        ("CVCL_0660", "disease", "Non-cancerous"),  # Hs 172.T, a fibroblast line, was bladder carcinoma
        ("CVCL_5540", "disease", "Non-cancerous"),  # IOSE-364, was ovarian carcinoma
        ("CVCL_3962", "disease", "Melanoma"),  # LN-464, was "Glioblastoma; Melanoma"
        # the disease the cells come from, not the patient's earlier disease or predisposition
        ("CVCL_2119", "disease", "Adult acute monocytic leukemia"),  # MOLM-13, was myelodysplastic syndrome
        ("CVCL_0098", "disease", "Adult acute myeloid leukemia"),  # SKM-1, was myelodysplastic syndrome
        ("CVCL_2037", "disease", "Acute erythroid leukemia"),  # F-36P, was myelodysplastic syndrome
        ("CVCL_7227", "disease", "Acute erythroid leukemia"),  # F-36E, was myelodysplastic syndrome
        ("CVCL_6735", "disease", "Astrocytoma"),  # TM-31, was neurofibromatosis type 1
        ("CVCL_1774", "disease", "Hereditary thyroid gland medullary carcinoma"),  # TT, was MEN 2
        ("CVCL_B079", "disease", "Ovarian serous adenocarcinoma"),  # UWB1.289, was the BRCA1 syndrome
        ("CVCL_6895", "disease", "Colorectal carcinoma"),  # DiFi, was "...; Gardner syndrome"
        ("CVCL_3088", "disease", "Colon carcinoma"),  # OUMS-23, was "...; Familial adenomatous polyposis"
        ("CVCL_0069", "age", "60Y"),  # SK-MEL-2, was 6Y
        ("CVCL_1463", "organism_part", "Cervix"),  # NCI-H1341, was lung
        # Ewing sarcomas outside the bone, were bone
        ("CVCL_0080", "organism_part", "Muscle"),  # A-673
        ("CVCL_6583", "organism_part", "Thorax"),  # CHLA-10, the primary tumour, as for CHLA-9 of the same patient
        ("CVCL_M150", "organism_part", "Thorax"),  # CHLA-9
        ("CVCL_0530", "organism_part", "Thorax"),  # SK-N-MC, an Askin tumor
        ("CVCL_0530", "age", "12Y"),  # was 14Y
        ("CVCL_1398", "organism_part", "Thorax"),  # SK-N-MC-IXC, a clone of SK-N-MC
        ("CVCL_1398", "age", "12Y"),
        # EoL-1: Cellosaurus adds "not otherwise specified", but the line carries the FIP1L1-PDGFRA fusion
        ("CVCL_0258", "disease", "Chronic eosinophilic leukemia"),
        ("CVCL_0027", "disease", "Hepatoblastoma"),  # Hep-G2, not hepatocellular carcinoma
        ("CVCL_1056", "sex", "Male"),  # A-498, was female
        ("CVCL_0360", "sex", "Male"),  # JAR comes from the male fetus, not from the mother
    ])
    def test_corrected_values_match_cellosaurus(self, accession, column, value):
        """Values that contradicted the Cellosaurus entry the row cites (checked against the live entries)."""
        db = CellLineDatabase()
        db.load()
        assert getattr(db.find(accession).entry, column) == value


    @pytest.mark.parametrize("name, accession", [
        ("PC-3", "CVCL_0035"),  # not the lung line JPC-3, which has PC-3 as a synonym
        ("pc-3 ", "CVCL_0035"),
        ("PC3", "CVCL_0035"),
        ("NT=PC 3", "CVCL_0035"),
        ("TT", "CVCL_1774"),  # not T-T (T.T)
        ("T-T", "CVCL_3174"),
        ("KM-H2", "CVCL_1330"),  # not KMH-2
        ("KMH-2", "CVCL_S641"),
        # with "cell", as BTO and most SDRFs write it
        ("KG-1 cell", "CVCL_0374"),  # not KG-1-C, which has KG-1 as a synonym
        ("KG-1 cells", "CVCL_0374"),
        ("TT cell", "CVCL_1774"),
        ("T-T cell", "CVCL_3174"),
        ("A3 cell", "CVCL_1061"),
        ("H4 neuroglioma cell", "CVCL_1239"),  # the BTO name
    ])
    def test_a_lines_own_name_beats_the_name_of_another_line(self, name, accession):
        db = CellLineDatabase()
        db.load()
        result = db.find(name)
        assert result.entry.cellosaurus_accession == accession and result.match_type == "exact"

    def test_find_all_keeps_lines_apart_that_differ_in_a_separator(self):
        db = CellLineDatabase()
        db.load()
        for queries in (["TT", "T-T"], ["T-T", "TT"]):
            found = [r.entry.cellosaurus_name for r in db.find_all(queries)]
            assert found == [{"TT": "TT", "T-T": "T.T"}[q] for q in queries]

    def test_a_prefix_prefers_a_lines_own_name_to_a_synonym(self):
        db = CellLineDatabase()
        db.load()
        result = db.find("KG-1 GFP")
        assert result.entry.cellosaurus_accession == "CVCL_0374" and result.match_type == "prefix"

    def test_every_line_is_found_under_its_own_name(self):
        db = CellLineDatabase()
        db.load()
        assert [k for k, entry in db.entries.items() if db.find(k).entry is not entry] == []


class TestSDRFEncodedQueries:
    """SDRF writes a cell line as NT=<name>;AC=<accession>; lookup must accept that form."""

    def db(self):
        from tools.cellline_db import CellLineDatabase
        d = CellLineDatabase()
        d.load()
        return d

    def test_nt_ac_pair_resolves(self):
        d = self.db()
        assert d.find("NT=HeLa;AC=CVCL_0030").entry.cell_line == "HeLa"

    def test_key_order_does_not_matter(self):
        d = self.db()
        assert d.find("AC=CVCL_0030;NT=HeLa").entry.cell_line == "HeLa"

    def test_accession_wins_over_name(self):
        """The accession identifies the line exactly; the name may be a local alias."""
        d = self.db()
        assert d.find("NT=some local alias;AC=CVCL_0030").entry.cell_line == "HeLa"

    def test_name_used_when_no_accession(self):
        d = self.db()
        assert d.find("NT=HeLa").entry.cell_line == "HeLa"

    def test_unknown_accession_is_a_miss_not_a_guess(self):
        """CVCL_7035 is not in the curated subset. Fuzzy-matching it returned an unrelated
        cell line at 0.88 confidence, which is worse than no answer."""
        d = self.db()
        result = d.find("CVCL_7035")
        assert result.entry is None
        assert result.match_type == "none"

    def test_unknown_accession_in_nt_ac_form_is_also_a_miss(self):
        d = self.db()
        assert d.find("NT=BLM;AC=CVCL_7035").entry is None

    @pytest.mark.parametrize("name, line", [("HEL 299", "HEL"), ("HeLa 229 cell", "HeLa"), ("LoVo-92", "LoVo")])
    def test_a_name_that_goes_on_with_a_number_is_another_line(self, name, line):
        result = self.db().find(name)
        assert result.entry is None and result.suggestion == line

    def test_a_cell_type_is_no_line(self):
        db = self.db()
        assert [q for q in ("T cell", "B cells", "NK cell", "ES cell", "stem cell") if db.find(q).entry] == []

    @pytest.mark.parametrize("name", ["HMC3", "C2C12", "MRC-5 cell"])
    def test_a_similar_name_is_a_suggestion_not_a_match(self, name):
        """A line the table does not hold must not come back as the line with the nearest spelling."""
        result = self.db().find(name)
        assert result.entry is None and result.match_type == "none" and result.suggestion
        assert self.db().find("NT=BLM;AC=CVCL_7035").suggestion == ""

    @pytest.mark.parametrize("name, accession", [
        # published with the data of HeLa, NCI-H460, K-562, MCF-7, ETK-1, SNB-75 and SK-ES-1 (PXD030304); KG-1 as KG-1-C
        ("HEL", "CVCL_0001"), ("H4", "CVCL_1239"), ("K5", "CVCL_1322"), ("RL", "CVCL_1660"), ("TK", "CVCL_3216"),
        ("NB7", "CVCL_8824"), ("ES1", "CVCL_1198"), ("KG-1", "CVCL_0374"), ("KG1", "CVCL_0374"), ("KG-1-C", "CVCL_2971"),
    ])
    def test_short_names_have_their_own_row(self, name, accession):
        assert self.db().find(name).entry.cellosaurus_accession == accession


# --- tissue of origin as an UBERON label (bigbio/sdrf-skills#261) ---------------------------------


class TestTissueOfOrigin:
    @pytest.mark.parametrize("value,term", [
        ("Cervix", ("uterine cervix", "UBERON:0000002")),
        ("Haematopoietic and Lymphoid", ("hemolymphoid system", "UBERON:0002193")),
        ("Soft Tissue", ("connective tissue", "UBERON:0002384")),
        ("mouth", ("mouth", "UBERON:0000165")),
        ("Kidney", ("kidney", "UBERON:0002113")),
        ("Muscle", ("muscle organ", "UBERON:0001630")),
        ("Thorax", ("thoracic segment of trunk", "UBERON:0000915")),
    ])
    def test_table_values_map_to_uberon(self, value, term):
        assert uberon_organism_part(value) == term

    @pytest.mark.parametrize("value", ["not available", "Unknown", "", "not applicable"])
    def test_placeholders_give_no_term(self, value):
        assert uberon_organism_part(value) is None

    def test_an_unmapped_value_comes_back_without_accession(self):
        assert uberon_organism_part("Gallbladder") == ("gallbladder", None)

    def test_every_value_of_the_bundled_table_is_mapped(self):
        with DEFAULT_DB_PATH.open(encoding="utf-8") as handle:
            values = {row["organism part"].strip().lower() for row in csv.DictReader(handle, delimiter="\t")}
        assert values - set(UBERON_ORGANISM_PART) - NO_TISSUE == set()

    def test_enrichment_uses_the_uberon_label(self):
        entry = CellLineEntry(cell_line="HeLa", organism_part="Cervix")
        assert entry.tissue_of_origin == "uterine cervix"
        assert entry.to_enrichment_dict()["organism part"] == "uterine cervix"

    def test_enrichment_of_an_unknown_tissue_is_not_available(self):
        assert CellLineEntry(cell_line="X", organism_part="Unknown").to_enrichment_dict()["organism part"] == "not available"

    def test_lookup_line_shows_label_accession_and_table_value(self):
        assert organism_part_line(CellLineEntry(cell_line="HeLa", organism_part="Cervix")) == \
            "uterine cervix (UBERON:0000002), table: Cervix"
        assert organism_part_line(CellLineEntry(cell_line="A", organism_part="lung")) == "lung (UBERON:0002048)"
        assert organism_part_line(CellLineEntry(cell_line="X", organism_part="Unknown")).startswith("not available")
