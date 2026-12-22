"""Fixer rules for forms written by SDRF 1.x tools (lesSDRF and others) that 2.0.0 rejects.

Spec references are to spec/sdrf-proteomics/README.adoc.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from tools.sdrf_fixer import fix_sdrf

HEADER = ("source name\tcharacteristics[organism]\tcharacteristics[sex]\tassay name\t"
          "comment[modification parameters]\tcomment[cleavage agent details]\n")


def _sdrf(sex="female", mod="NT=Carbamidomethyl;AC=UNIMOD:4;TA=C;MT=fixed",
          cleavage="NT=Trypsin;AC=MS:1001251"):
    return HEADER + f"s1\tHomo sapiens\t{sex}\trun1\t{mod}\t{cleavage}\n"


def _cell(fixed: str, column: str) -> str:
    header, row = fixed.strip().split("\n")[:2]
    return row.split("\t")[header.split("\t").index(column)]


@pytest.mark.parametrize("word,expected", [
    ("Not available", "not available"),
    ("Not Applicable", "not applicable"),
    ("NOT AVAILABLE", "not available"),
])
def test_reserved_word_lowercased(word, expected):
    # Reserved words MUST be all lowercase (Reserved words section)
    content = ("source name\tcharacteristics[organism]\tcharacteristics[disease]\tassay name\n"
               f"s1\tHomo sapiens\t{word}\trun1\n")
    fixed, report = fix_sdrf(content)
    assert _cell(fixed, "characteristics[disease]") == expected
    assert any(f.pattern == "reserved_word" for f in report.fixes)


def test_organism_reserved_word_not_capitalised():
    # the binomial rule (Genus species) must not turn 'not applicable' into 'Not applicable'
    content = ("source name\tcharacteristics[organism]\tassay name\n"
               "s1\tnot applicable\trun1\n")
    fixed, report = fix_sdrf(content)
    assert _cell(fixed, "characteristics[organism]") == "not applicable"
    assert report.total_fixes == 0


def test_pooled_and_anonymized_left_alone():
    # PR #250: these are ordinary values in some columns, not handled as reserved words here
    content = ("source name\tcharacteristics[organism]\tcharacteristics[disease]\tassay name\n"
               "s1\tHomo sapiens\tPooled\trun1\n")
    fixed, _ = fix_sdrf(content)
    assert _cell(fixed, "characteristics[disease]") == "Pooled"


@pytest.mark.parametrize("mod,expected", [
    ("AC=UNIMOD:4;NT=Carbamidomethyl;TA=C;MT=fixed", "NT=Carbamidomethyl;AC=UNIMOD:4;TA=C;MT=fixed"),
    ("TA=M;MT=variable;AC=UNIMOD:35;NT=Oxidation", "NT=Oxidation;AC=UNIMOD:35;TA=M;MT=variable"),
    ("MT=fixed;NT=Carbamidomethyl;TA=C", "NT=Carbamidomethyl;MT=fixed;TA=C"),
])
def test_kv_key_order_nt_then_ac(mod, expected):
    # Key order SHOULD be NT first, then AC, then other keys (Table Cell values)
    fixed, report = fix_sdrf(_sdrf(mod=mod))
    assert _cell(fixed, "comment[modification parameters]") == expected
    assert any(f.pattern == "kv_key_order" for f in report.fixes)


def test_kv_key_order_cleavage_agent():
    fixed, _ = fix_sdrf(_sdrf(cleavage="AC=MS:1001251;NT=Trypsin;CS=(?<=[KR])(?!P)"))
    assert _cell(fixed, "comment[cleavage agent details]") == "NT=Trypsin;AC=MS:1001251;CS=(?<=[KR])(?!P)"


def test_kv_key_order_leaves_cells_without_nt():
    content = ("source name\tcharacteristics[organism]\tcharacteristics[pooled sample]\tassay name\n"
               "s1\tHomo sapiens\tSN=b;SN=a\trun1\n")
    fixed, report = fix_sdrf(content)
    assert _cell(fixed, "characteristics[pooled sample]") == "SN=b;SN=a"
    assert not any(f.pattern == "kv_key_order" for f in report.fixes)


@pytest.mark.parametrize("ta,expected", [
    ("TA=['C']", "TA=C"),
    ("TA=[C]", "TA=C"),
    ("TA=['C','M']", "TA=C,M"),
    ('TA=["S", "T", "Y"]', "TA=S,T,Y"),
])
def test_ta_python_list(ta, expected):
    # Several residues of one modification are separated by commas: TA=S,T,Y (modification keys)
    fixed, _ = fix_sdrf(_sdrf(mod=f"NT=Phospho;AC=UNIMOD:21;{ta};MT=variable"))
    assert _cell(fixed, "comment[modification parameters]") == f"NT=Phospho;AC=UNIMOD:21;{expected};MT=variable"


@pytest.mark.parametrize("mod,cleavage", [
    ("NT=Phospho;AC=UNIMOD:21;TS=[ST]P;MT=variable", "NT=Trypsin;AC=MS:1001251"),
    ("NT=Phospho;AC=UNIMOD:21;TS=[KR];MT=variable", "NT=Trypsin;AC=MS:1001251"),
    ("NT=Phospho;AC=UNIMOD:21;TA=S;MT=variable", "NT=Lys-C;AC=MS:1001309;CS=[K](?!P)"),
    ("NT=Phospho;AC=UNIMOD:21;TA=S;MT=variable", "NT=Trypsin;AC=MS:1001251;CS=[KR]"),
])
def test_regex_bracket_classes_left_alone(mod, cleavage):
    # TS is a regular expression (modification keys: TS=N[^P][ST]); CS is a cleavage regex
    fixed, report = fix_sdrf(_sdrf(mod=mod, cleavage=cleavage))
    assert _cell(fixed, "comment[modification parameters]") == mod
    assert _cell(fixed, "comment[cleavage agent details]") == cleavage
    assert not any(f.pattern == "kv_python_artifact" for f in report.fixes)


@pytest.mark.parametrize("prefix", ["Unimod", "unimod", "UniMod"])
def test_unimod_prefix_capitals(prefix):
    # The AC prefix is written in capitals: UNIMOD:27 (Table Cell values)
    fixed, report = fix_sdrf(_sdrf(mod=f"NT=Carbamidomethyl;AC={prefix}:4;TA=C;MT=fixed"))
    assert _cell(fixed, "comment[modification parameters]") == "NT=Carbamidomethyl;AC=UNIMOD:4;TA=C;MT=fixed"
    assert any(f.pattern == "accession_prefix_case" for f in report.fixes)


def test_ms_prefix_capitals_and_other_prefixes_untouched():
    fixed, _ = fix_sdrf(_sdrf(cleavage="NT=Trypsin;AC=ms:1001251"))
    assert _cell(fixed, "comment[cleavage agent details]") == "NT=Trypsin;AC=MS:1001251"
    content = ("source name\tcharacteristics[organism]\tassay name\tcomment[instrument]\n"
               "s1\tHomo sapiens\trun1\tNT=Q Exactive;AC=NCBITaxon:9606\n")
    fixed, _ = fix_sdrf(content)
    assert _cell(fixed, "comment[instrument]") == "NT=Q Exactive;AC=NCBITaxon:9606"


@pytest.mark.parametrize("sex,expected", [("F", "female"), ("M", "male"), ("f", "female")])
def test_sex_abbreviation(sex, expected):
    # human/vertebrates templates list male, female (characteristics[sex] values validator)
    fixed, report = fix_sdrf(_sdrf(sex=sex))
    assert _cell(fixed, "characteristics[sex]") == expected
    assert any(f.pattern == "case" for f in report.fixes)


def test_header_lowercased():
    # Column names are case-sensitive and MUST be lowercase (Format rules)
    content = ("Source Name\tCharacteristics[organism]\tcharacteristics[MHC class]\tAssay Name\n"
               "s1\tHomo sapiens\tMHC class I\trun1\n")
    fixed, report = fix_sdrf(content)
    assert fixed.split("\n")[0].split("\t") == [
        "source name", "characteristics[organism]", "characteristics[mhc class]", "assay name"]
    assert sum(f.pattern == "header_case" for f in report.fixes) == 4


def test_legacy_version_declarations_reported_not_rewritten():
    # Migrating from 1.x: declare v2.0.0 and the core templates at 2.0.0; non-core
    # templates (human v1.1.0) keep their versions
    content = ("source name\tcharacteristics[organism]\tassay name\tcomment[sdrf version]\t"
               "comment[sdrf template]\tcomment[sdrf template]\n"
               "s1\tHomo sapiens\trun1\tv1.1.0\tNT=ms-proteomics;VV=v1.1.0\thuman v1.1.0\n")
    fixed, report = fix_sdrf(content)
    assert fixed.split("\n")[1].split("\t")[3:] == ["v1.1.0", "NT=ms-proteomics;VV=v1.1.0", "human v1.1.0"]
    assert report.total_fixes == 0
    assert any("v1.1.0" in s and "sdrf version" in s for s in report.skipped)
    assert any("ms-proteomics" in s for s in report.skipped)
    assert not any("human" in s for s in report.skipped)


def test_legacy_version_declarations_uppercase_v_reported():
    # structure's legacy-format reads 'V1.1.0' as 1.x too; both tools share one definition
    content = ("source name\tcharacteristics[organism]\tassay name\tcomment[sdrf version]\t"
               "comment[sdrf template]\n"
               "s1\tHomo sapiens\trun1\tV1.1.0\tNT=ms-proteomics;VV=V1.1.0\n")
    _fixed, report = fix_sdrf(content)
    assert any("V1.1.0" in s and "sdrf version" in s for s in report.skipped)
    assert any("ms-proteomics" in s for s in report.skipped)


def test_padded_values_fixed_in_one_pass():
    # Whitespace is trimmed after the recasing rules; padded values must still be final after pass 1
    content = ("source name\tcharacteristics[organism]\tcharacteristics[sex]\t"
               "characteristics[disease]\tassay name\n"
               "s1\t not applicable\tf \t Not available \trun1\n"
               "s2\tHomo sapiens\t Male \tNot available \trun2\n")
    fixed, _ = fix_sdrf(content)
    rows = [r.split("\t") for r in fixed.strip().split("\n")[1:]]
    assert rows[0][1:4] == ["not applicable", "female", "not available"]
    assert rows[1][1:4] == ["Homo sapiens", "male", "not available"]
    again, report2 = fix_sdrf(fixed)
    assert again == fixed
    assert report2.total_fixes == 0


def test_current_version_declarations_not_reported():
    content = ("source name\tcharacteristics[organism]\tassay name\tcomment[sdrf version]\t"
               "comment[sdrf template]\n"
               "s1\tHomo sapiens\trun1\tv2.0.0\tms-proteomics v2.0.0\n")
    _fixed, report = fix_sdrf(content)
    assert report.skipped == []


LEGACY = ("Source Name\tcharacteristics[organism]\tcharacteristics[sex]\tcharacteristics[disease]\t"
          "assay name\tcomment[modification parameters]\tcomment[cleavage agent details]\n"
          "s1\tHomo sapiens\tF\tNot available\trun1\tAC=Unimod:4;NT=Carbamidomethyl;TA=['C'];MT=fixed\t"
          "AC=MS:1001251;NT=Trypsin\n")


def test_legacy_file_fixed_in_one_pass_and_idempotent():
    fixed, report = fix_sdrf(LEGACY)
    assert report.total_fixes > 0
    row = fixed.strip().split("\n")[1].split("\t")
    assert row[2:4] == ["female", "not available"]
    assert row[5] == "NT=Carbamidomethyl;AC=UNIMOD:4;TA=C;MT=fixed"
    assert row[6] == "NT=Trypsin;AC=MS:1001251"
    again, report2 = fix_sdrf(again_input := fixed)
    assert again == again_input
    assert report2.total_fixes == 0


def test_synthetic_example_idempotent(synthetic_sdrf_path: Path):
    fixed, _ = fix_sdrf(synthetic_sdrf_path)
    again, report = fix_sdrf(fixed)
    assert again == fixed
    assert report.total_fixes == 0


@pytest.mark.parametrize("sex,expected", [("['F']", "female"), ("['M']", "male"), ('["f"]', "female")])
def test_wrapped_sex_abbreviation_in_one_pass(sex, expected):
    # The python-list wrapper is removed before the sex value is normalised
    fixed, _ = fix_sdrf(_sdrf(sex=sex))
    assert _cell(fixed, "characteristics[sex]") == expected
    again, report = fix_sdrf(fixed)
    assert again == fixed and report.total_fixes == 0


def test_legacy_declaration_in_a_repeated_or_capitalised_column_reported_in_one_pass():
    # fix_sdrf writes these headers as comment[sdrf template] / comment[sdrf version]; the
    # declaration is reported in the same run, not only on the next one
    content = ("source name\tcharacteristics[organism]\tassay name\tComment[SDRF version]\t"
               "comment[sdrf template]\tcomment[sdrf template].1\n"
               "s1\tHomo sapiens\trun1\tv1.1.0\thuman v1.1.0\tms-proteomics v1.1.0\n")
    fixed, report = fix_sdrf(content)
    assert fixed.split("\n")[0].split("\t")[3:] == [
        "comment[sdrf version]", "comment[sdrf template]", "comment[sdrf template]"]
    assert any("sdrf version" in s and "v1.1.0" in s for s in report.skipped)
    assert any("ms-proteomics v1.1.0" in s for s in report.skipped)
    assert not any("human" in s for s in report.skipped)


def test_key_value_rules_leave_literal_columns_alone():
    # A file name or source name that happens to look like key=value data is kept as written
    content = ("source name\tcharacteristics[organism]\tassay name\tcomment[data file]\t"
               "comment[instrument]\n"
               "AC=Unimod:1;NT=x\tHomo sapiens\trun1\tAC=ms:1;NT=run1.raw\tAC=MS:1001911;NT=Q Exactive\n")
    fixed, _ = fix_sdrf(content)
    assert _cell(fixed, "source name") == "AC=Unimod:1;NT=x"
    assert _cell(fixed, "comment[data file]") == "AC=ms:1;NT=run1.raw"
    assert _cell(fixed, "comment[instrument]") == "NT=Q Exactive;AC=MS:1001911"


def test_writer_artifact_rules_leave_literal_columns_alone():
    # A python list or an underscore accession inside a file name or URI is part of the name
    content = ("source name\tcharacteristics[organism]\tassay name\tcomment[data file]\t"
               "comment[file uri]\tcomment[modification parameters]\n"
               "s1\tHomo sapiens\trun1\tTA=['C'];x.raw\thttps://x/AC=MS_1001;NT=a.raw\t"
               "NT=Oxidation;AC=UNIMOD:35;TA=['M']\n")
    fixed, _ = fix_sdrf(content)
    assert _cell(fixed, "comment[data file]") == "TA=['C'];x.raw"
    assert _cell(fixed, "comment[file uri]") == "https://x/AC=MS_1001;NT=a.raw"
    assert _cell(fixed, "comment[modification parameters]") == "NT=Oxidation;AC=UNIMOD:35;TA=M"

