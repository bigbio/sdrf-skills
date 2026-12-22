"""SDRF 1.x / lesSDRF forms that 2.0.0 replaced, and reserved words written in the wrong case."""

from tools.sdrf_parser import parse_sdrf
from tools.structure import (
    check_factor_values_informative,
    check_legacy_format,
    check_reserved_word_case,
    check_reserved_words_allowed,
    check_structure,
)

DDA = "NT=Data-dependent acquisition;AC=PRIDE:0000627"
VERSION = "comment[sdrf version]"
TEMPLATE = "comment[sdrf template]"


def build(columns: list[str], rows: list[list[str]]) -> str:
    return "\n".join(["\t".join(columns)] + ["\t".join(r) for r in rows]) + "\n"


def two_rows(column: str, value: str) -> str:
    """Two samples carrying the same value, so per-row reporting would show up as a duplicate."""
    return build(["source name", column], [["sample 1", value], ["sample 2", value]])


def legacy(content: str) -> list:
    return [f for f in check_legacy_format(parse_sdrf(content)) if f.rule == "legacy-format"]


class TestSdrfVersion:
    def test_pre_release_versions_are_reported_once(self):
        for version in ("v1.1.0", "v1.2.0", "v1.0.0"):
            findings = legacy(two_rows(VERSION, version))
            assert len(findings) == 1, version
            assert version in findings[0].message and "v2.0.0" in findings[0].message
            assert findings[0].column == VERSION

    def test_2x_is_fine(self):
        assert legacy(two_rows(VERSION, "v2.0.0")) == []
        assert legacy(two_rows(VERSION, "v2.1.0")) == []


class TestCoreTemplateVersion:
    def test_core_templates_at_1x_are_reported(self):
        for value in ("ms-proteomics v1.1.0", "NT=ms-proteomics;VV=v1.1.0",
                      "base v1.1.0", "NT=sample-metadata;VV=v1.0.0"):
            findings = legacy(two_rows(TEMPLATE, value))
            assert len(findings) == 1, value
            assert "v2.0.0" in findings[0].message

    def test_non_core_template_at_1x_is_fine(self):
        """human, dia-acquisition and friends keep their own 1.x versions in 2.0.0."""
        for value in ("human v1.1.0", "NT=human;VV=v1.1.0", "NT=dia-acquisition;VV=v1.1.0"):
            assert legacy(two_rows(TEMPLATE, value)) == [], value

    def test_core_template_at_2x_is_fine(self):
        assert legacy(two_rows(TEMPLATE, "ms-proteomics v2.0.0")) == []


class TestLegacyColumns:
    def test_dia_method_names_the_acquisition_column(self):
        findings = legacy(two_rows("comment[dia method]", "NT=diaPASEF;AC=PRIDE:0000650"))
        assert len(findings) == 1
        assert "comment[proteomics data acquisition method]" in findings[0].message
        assert findings[0].column == "comment[dia method]"

    def test_tool_metadata_names_the_annotation_tool_column(self):
        findings = legacy(two_rows("comment[tool metadata]", "lesSDRF v0.1.0"))
        assert len(findings) == 1
        assert "comment[sdrf annotation tool]" in findings[0].message

    def test_old_immunopeptidomics_columns_in_any_case(self):
        expected = {
            "characteristics[MHC class]": "characteristics[mhc protein complex]",
            "characteristics[mhc class]": "characteristics[mhc protein complex]",
            "characteristics[MHC allele]": "characteristics[mhc typing]",
            "characteristics[HLA typing]": "characteristics[mhc typing]",
            "characteristics[HLA typing method]": "characteristics[mhc typing method]",
        }
        for column, replacement in expected.items():
            findings = legacy(two_rows(column, "not available"))
            assert len(findings) == 1, column
            assert replacement in findings[0].message, column

    def test_current_immunopeptidomics_columns_are_fine(self):
        for column in ("characteristics[mhc protein complex]", "characteristics[mhc typing]",
                       "characteristics[mhc typing method]"):
            assert legacy(two_rows(column, "not available")) == [], column


class TestRenamedColumns:
    def test_columns_renamed_in_2_0_0_name_their_new_column(self):
        # README.adoc "Renamed and moved columns" and "Migrating from 1.x to 2.0.0"
        expected = {
            "comment[MS2 analyzer type]": "comment[ms2 mass analyzer]",
            "comment[depletion]": "characteristics[depletion]",
            "characteristics[strain/breed]": "characteristics[strain or breed]",
            "characteristics[ecotype/cultivar]": "characteristics[strain or breed]",
            "characteristics[cultured cell]": "characteristics[cell line]",
        }
        for column, replacement in expected.items():
            findings = legacy(two_rows(column, "not available"))
            assert len(findings) == 1, column
            assert replacement in findings[0].message, column

    def test_current_names_are_fine(self):
        for column in ("comment[ms2 mass analyzer]", "characteristics[depletion]",
                       "characteristics[strain or breed]", "characteristics[cell line]"):
            assert legacy(two_rows(column, "not available")) == [], column


class TestPythonListValues:
    def test_python_list_is_reported_with_the_bare_form(self):
        value = "NT=Carbamidomethyl;AC=UNIMOD:4;TA=['C'];MT=fixed"
        findings = legacy(two_rows("comment[modification parameters]", value))
        assert len(findings) == 1
        assert "'NT=Carbamidomethyl;AC=UNIMOD:4;TA=C;MT=fixed'" in findings[0].message

    def test_several_residues_are_comma_separated(self):
        value = "NT=Phospho;AC=UNIMOD:21;TA=['S', 'T', 'Y'];MT=variable"
        findings = legacy(two_rows("comment[modification parameters]", value))
        assert "TA=S,T,Y;MT=variable" in findings[0].message

    def test_empty_list_drops_the_key(self):
        value = "NT=Acetyl;AC=UNIMOD:1;PP=Protein N-term;TA=[];MT=variable"
        findings = legacy(two_rows("comment[modification parameters]", value))
        assert len(findings) == 1
        assert "'NT=Acetyl;AC=UNIMOD:1;PP=Protein N-term;MT=variable'" in findings[0].message

    def test_bare_residues_are_fine(self):
        value = "NT=Carbamidomethyl;AC=UNIMOD:4;TA=C;MT=fixed"
        assert legacy(two_rows("comment[modification parameters]", value)) == []

    def test_regex_bracket_classes_are_not_python_lists(self):
        # TS is a regular expression (README.adoc, modification keys: TS=N[^P][ST]); CS is a
        # cleavage regex. Their bracket classes are not lesSDRF lists.
        for column, value in (
            ("comment[modification parameters]", "NT=x;AC=UNIMOD:1;TS=[ST]P"),
            ("comment[modification parameters]", "NT=x;AC=UNIMOD:1;TS=[KR]"),
            ("comment[modification parameters]", "NT=x;AC=UNIMOD:1;TS=[KR];MT=fixed"),
            ("comment[cleavage agent details]", "NT=Lys-C;AC=MS:1001309;CS=[K](?!P)"),
            ("comment[cleavage agent details]", "NT=Trypsin;AC=MS:1001251;CS=[KR]"),
        ):
            assert legacy(two_rows(column, value)) == [], value


class TestCurrentFileIsClean:
    def test_2_0_0_file_has_no_legacy_findings(self):
        columns = ["source name", "characteristics[organism]", "characteristics[disease]",
                   "assay name", "comment[proteomics data acquisition method]",
                   "comment[modification parameters]", "comment[data file]",
                   VERSION, TEMPLATE, TEMPLATE, "comment[sdrf annotation tool]"]
        rows = [[f"sample {i}", "homo sapiens", "not available", f"run {i}", DDA,
                 "NT=Carbamidomethyl;AC=UNIMOD:4;TA=C;MT=fixed", f"run{i}.raw", "v2.0.0",
                 "ms-proteomics v2.0.0", "human v1.1.0", "lesSDRF v0.1.0"] for i in (1, 2)]
        content = build(columns, rows)
        assert legacy(content) == []
        assert check_reserved_word_case(parse_sdrf(content)) == []
        rules = {f.rule for f in check_structure(content)}
        assert "legacy-format" not in rules and "reserved-word-case" not in rules


class TestReservedWordCase:
    def test_capitalised_reserved_word_is_reported_once_with_the_fix(self):
        findings = check_reserved_word_case(parse_sdrf(two_rows("characteristics[age]", "Not available")))
        assert [f.rule for f in findings] == ["reserved-word-case"]
        assert "'not available'" in findings[0].message
        assert findings[0].column == "characteristics[age]"

    def test_each_spelling_is_reported_whatever_the_column(self):
        content = build(["source name", "characteristics[cell line]", "comment[invented]"],
                        [["s1", "NOT APPLICABLE", "Not Available"],
                         ["s2", "Not applicable", "not available"]])
        findings = check_reserved_word_case(parse_sdrf(content))
        assert sorted((f.column, f.message.split("'")[1]) for f in findings) == [
            ("characteristics[cell line]", "NOT APPLICABLE"),
            ("characteristics[cell line]", "Not applicable"),
            ("comment[invented]", "Not Available"),
        ]

    def test_lowercase_reserved_words_are_fine(self):
        content = build(["source name", "characteristics[age]", "characteristics[disease]"],
                        [["s1", "not available", "not applicable"]])
        assert check_reserved_word_case(parse_sdrf(content)) == []

    def test_pooled_normal_anonymized_are_not_reserved_words_here(self):
        """PR #250: these are ordinary values in some columns, so their case is not policed."""
        content = build(["source name", "characteristics[disease]", "characteristics[individual]"],
                        [["s1", "Normal", "Pooled"], ["s2", "normal", "Anonymized"]])
        assert check_reserved_word_case(parse_sdrf(content)) == []

    def test_allowance_check_still_reads_case_insensitively(self, tmp_path):
        """The case finding is additional: 'Not applicable' where forbidden is still forbidden."""
        terms = tmp_path / "TERMS.tsv"
        terms.write_text("term\ttype\tvalues\tallow_not_available\tallow_not_applicable\n"
                         "age\tcharacteristics\tpattern\ttrue\tfalse\n", encoding="utf-8")
        ok = parse_sdrf(two_rows("characteristics[age]", "Not available"))
        assert check_reserved_words_allowed(ok, spec_path=str(terms)) == []
        bad = parse_sdrf(two_rows("characteristics[age]", "Not applicable"))
        assert [f.rule for f in check_reserved_words_allowed(bad, spec_path=str(terms))] == [
            "reserved-word-not-allowed"
        ]

    def test_reserved_only_factor_still_reported_in_any_case(self):
        content = build(["source name", "factor value[disease]"],
                        [["s1", "Not available"], ["s2", "not available"]])
        rules = [f.rule for f in check_factor_values_informative(parse_sdrf(content))]
        assert rules == ["reserved-only-factor-value"]


class TestLiteralColumns:
    def test_list_syntax_in_a_file_name_is_not_a_python_list(self):
        # comment[data file] holds the deposited file name as written; it is not key=value data
        for column in ("comment[data file]", "source name", "comment[data file].1"):
            assert legacy(two_rows(column, "TA=['C']")) == [], column

    def test_list_syntax_in_a_value_column_is_still_reported(self):
        assert len(legacy(two_rows("comment[modification parameters]", "NT=Oxidation;TA=['M']"))) == 1
