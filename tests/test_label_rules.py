"""Tests for tools.label_rules (moved with the code from sdrf-agentic-annotator bin/sdrf_label.py)."""

import pytest
import json

from tools import label_rules as sdrf_label

HEAD = "source name\tcomment[label]\tcomment[modification parameters]\tcomment[data file]\n"
LF = "NT=label free sample;AC=MS:1002038"
TMT = "NT=TMT126;AC=MS:1002616"
TMT_MOD = "NT=TMT6plex;AC=UNIMOD:737;TA=K;MT=Fixed"
CARB = "NT=Carbamidomethyl;AC=UNIMOD:4;TA=C;MT=Fixed"


def sdrf(tmp_path, rows):
    p = tmp_path / "PXD1.sdrf.tsv"
    p.write_text(HEAD + "".join("\t".join(r) + "\n" for r in rows))
    return p


def record(tmp_path, **fields):
    p = tmp_path / "pride.json"
    p.write_text(json.dumps(fields))
    return p


def test_label_free_with_a_tmt_modification_is_a_problem(tmp_path):
    kinds = [k for k, _ in sdrf_label.problems(sdrf(tmp_path, [("s1", LF, TMT_MOD, "a.raw")]))]
    assert kinds == ["modification"]


def test_label_free_with_ordinary_modifications_is_clean(tmp_path):
    assert sdrf_label.problems(sdrf(tmp_path, [("s1", LF, CARB, "a.raw")])) == []


def test_dimethylation_is_a_ptm_not_a_label(tmp_path):
    p = sdrf(tmp_path, [("s1", LF, "NT=Dimethyl;AC=UNIMOD:36;TA=K;MT=Variable", "a.raw")])
    assert sdrf_label.problems(p) == []


def test_matching_label_and_modification_is_clean(tmp_path):
    assert sdrf_label.problems(sdrf(tmp_path, [("s1", TMT, TMT_MOD, "a.raw")])) == []


def test_generic_isotope_labelling_is_not_label_free(tmp_path):
    p = sdrf(tmp_path, [("s1", "NT=isotope labeling;AC=PRIDE:0000310", TMT_MOD, "a.raw")])
    assert sdrf_label.problems(p) == []


def test_label_free_against_a_tmt_record_is_a_problem(tmp_path):
    rec = record(tmp_path, quantificationMethods=[{"name": "TMT"}])
    found = sdrf_label.problems(sdrf(tmp_path, [("s1", LF, CARB, "a.raw")]), rec)
    assert [k for k, _ in found] == ["record"] and "TMT" in found[0][1]


def test_record_without_a_labelling_class_is_clean(tmp_path):
    rec = record(tmp_path, quantificationMethods=[{"name": "Spectral counting"}])
    assert sdrf_label.problems(sdrf(tmp_path, [("s1", LF, CARB, "a.raw")]), rec) == []


def test_record_classes_come_from_the_structured_fields_only(tmp_path):
    rec = record(tmp_path, sampleProcessingProtocol="TMT was not used", quantificationMethods=[])
    assert sdrf_label.problems(sdrf(tmp_path, [("s1", LF, CARB, "a.raw")]), rec) == []


def test_unreadable_record_is_ignored(tmp_path):
    bad = tmp_path / "pride.json"
    bad.write_text("{not json")
    assert sdrf_label.problems(sdrf(tmp_path, [("s1", LF, CARB, "a.raw")]), bad) == []


def test_search_parameter_file_with_isobaric_labels_is_a_problem(tmp_path):
    xml = ("<MaxQuantParams><parameterGroups><parameterGroup><multiplicity>1</multiplicity>"
           "<isobaricLabels><string>TMT6plex-Lys126</string></isobaricLabels></parameterGroup>"
           "</parameterGroups></MaxQuantParams>")
    assert sdrf_label.mqpar_classes(xml.encode()) == {"tmt"}
    p = sdrf(tmp_path, [("s1", LF, CARB, "a.raw")])
    assert [k for k, _ in sdrf_label.problems(p, params={"tmt"})] == ["params"]


def test_search_parameter_file_without_labels_gives_no_class():
    xml = ("<MaxQuantParams><parameterGroups><parameterGroup><multiplicity>1</multiplicity>"
           "<isobaricLabels/></parameterGroup></parameterGroups></MaxQuantParams>")
    assert sdrf_label.mqpar_classes(xml.encode()) == set()


def test_silac_multiplicity_gives_the_silac_class():
    xml = ("<MaxQuantParams><parameterGroups><parameterGroup><multiplicity>2</multiplicity>"
           "<labels><string></string><string>Arg10;Lys8</string></labels></parameterGroup>"
           "</parameterGroups></MaxQuantParams>")
    assert sdrf_label.mqpar_classes(xml.encode()) == {"silac"}


def test_a_file_without_a_label_column_is_not_checked(tmp_path):
    p = tmp_path / "PXD1.sdrf.tsv"
    p.write_text("source name\tcomment[data file]\ns1\ta.raw\n")
    assert sdrf_label.problems(p) == []


def test_params_are_read_from_the_urls_of_the_files_listing(tmp_path):
    listing = tmp_path / "files.json"
    listing.write_text(json.dumps({"urls": {"x/mqpar.xml": "ftp://h/x/mqpar.xml", "x/other.txt": "ftp://h/other.txt"}}))
    xml = (b"<MaxQuantParams><parameterGroups><parameterGroup><multiplicity>1</multiplicity>"
           b"<isobaricLabels><string>iTRAQ4plex-Lys114</string></isobaricLabels></parameterGroup></parameterGroups></MaxQuantParams>")
    seen = []
    assert sdrf_label.params_classes(listing, fetch=lambda url: seen.append(url) or xml) == {"itraq"}
    assert seen == ["ftp://h/x/mqpar.xml"]


def test_an_unreachable_parameter_file_states_nothing(tmp_path):
    listing = tmp_path / "files.json"
    listing.write_text(json.dumps({"urls": {"mqpar.xml": "ftp://h/mqpar.xml"}}))

    def boom(url):
        raise OSError("no route")
    assert sdrf_label.params_classes(listing, fetch=boom) == set()


def test_a_parameter_file_over_the_size_limit_is_not_parsed(tmp_path):
    listing = tmp_path / "files.json"
    listing.write_text(json.dumps({"urls": {"mqpar.xml": "ftp://h/mqpar.xml"}}))
    assert sdrf_label.params_classes(listing, fetch=lambda url: b"x" * (sdrf_label.MAX_PARAM_BYTES + 1)) == set()


def test_missing_files_listing_gives_no_classes(tmp_path):
    assert sdrf_label.params_classes(tmp_path / "none.json") == set()


def test_dimethyl_quantification_method_in_the_record_is_a_problem(tmp_path):
    rec = record(tmp_path, quantificationMethods=[{"name": "Dimethyl labeling"}])
    found = sdrf_label.problems(sdrf(tmp_path, [("s1", LF, CARB, "a.raw")]), rec)
    assert [k for k, _ in found] == ["record"] and "dimethyl" in found[0][1]


def test_dimethyl_as_an_identified_ptm_is_not_a_label(tmp_path):
    rec = record(tmp_path, identifiedPTMStrings=["Dimethyl"], quantificationMethods=[])
    assert sdrf_label.problems(sdrf(tmp_path, [("s1", LF, CARB, "a.raw")]), rec) == []


def test_maxquant_dimethyl_labels_give_the_dimethyl_class():
    xml = ("<MaxQuantParams><parameterGroups><parameterGroup><multiplicity>2</multiplicity>"
           "<labels><string>DimethLys0;DimethNter0</string><string>DimethLys4;DimethNter4</string></labels>"
           "</parameterGroup></parameterGroups></MaxQuantParams>")
    assert sdrf_label.mqpar_classes(xml.encode()) == {"dimethyl"}


TMT_NTERM = "NT=TMT6plex;AC=UNIMOD:737;PP=Protein N-term;MT=Fixed"


def test_dimethyl_on_the_protein_n_terminus_of_a_dimethyl_study_is_a_problem(tmp_path):
    p = sdrf(tmp_path, [("s1", "NT=DIMETHYL4;AC=PRIDE:0000850", "NT=Dimethyl:2H(4);AC=UNIMOD:199;PP=Protein N-term;MT=Fixed", "a.raw")])
    assert len(sdrf_label.position_problems(p)) == 1


def test_dimethyl_ptm_on_the_protein_n_terminus_of_a_label_free_study_is_fine(tmp_path):
    p = sdrf(tmp_path, [("s1", LF, "NT=Dimethyl;AC=UNIMOD:36;PP=Protein N-term;MT=Variable", "a.raw")])
    assert sdrf_label.position_problems(p) == []


def test_a_terminus_written_as_a_target_amino_acid_is_a_problem(tmp_path):
    p = sdrf(tmp_path, [("s1", TMT, "NT=TMT6plex;AC=UNIMOD:737;TA=K,Protein N-term;MT=Fixed", "a.raw")])
    found = sdrf_label.position_problems(p)
    assert len(found) == 1 and "TA=" in found[0] and "PP=" in found[0]


def test_a_channel_term_written_as_a_modification_is_a_problem(tmp_path):
    p = sdrf(tmp_path, [("s1", "NT=DIMETHYL0;AC=PRIDE:0000848", "NT=DIMETHYL0;AC=PRIDE:0000848", "a.raw")])
    found = sdrf_label.position_problems(p)
    assert len(found) == 1 and "comment[label]" in found[0]


@pytest.mark.parametrize("cell", [
    "NT=iTRAQ8plex;AC=UNIMOD:730;TA=K,N-term;MT=Fixed",          # converter reads N-term as the peptide N-terminus
    "NT=Acetyl;AC=UNIMOD:1;TA=N-term;PP=Protein N-term;MT=Variable",
    "NT=Acetyl;AC=UNIMOD:1;PP=Protein N-term;MT=Variable",       # read as Acetyl (Protein N-term) by OpenMS and MaxQuant
])


def test_terminus_forms_the_converter_reads_correctly_are_fine(tmp_path, cell):
    assert sdrf_label.position_problems(sdrf(tmp_path, [("s1", TMT, cell, "a.raw")])) == []


def test_a_protein_terminus_in_both_ta_and_pp_is_a_problem(tmp_path):
    p = sdrf(tmp_path, [("s1", LF, "NT=Acetyl;AC=UNIMOD:1;TA=Protein N-term;PP=Protein N-term;MT=Variable", "a.raw")])
    assert len(sdrf_label.position_problems(p)) == 1


LYS8 = "NT=Label:13C(6)15N(2);AC=UNIMOD:259;TA=K;MT=Variable"


def test_a_silac_medium_channel_without_a_label_modification_is_a_problem(tmp_path):
    p = sdrf(tmp_path, [("s1", "SILAC light", CARB, "a.raw"), ("s2", "SILAC medium", CARB, "a.raw")])
    assert len(sdrf_label.position_problems(p)) == 1


def test_a_silac_heavy_channel_with_its_label_modification_is_fine(tmp_path):
    p = sdrf(tmp_path, [("s1", "SILAC light", LYS8, "a.raw"), ("s2", "SILAC heavy", LYS8, "a.raw")])
    assert sdrf_label.position_problems(p) == []


def test_a_silac_channel_that_names_its_isotopes_is_fine(tmp_path):
    p = sdrf(tmp_path, [("s1", "SILAC light", CARB, "a.raw"), ("s2", "NT=SILAC heavy K:13C(6)15N(2);AC=PRIDE:0000617", CARB, "a.raw")])
    assert sdrf_label.position_problems(p) == []


def test_a_light_only_silac_file_is_fine(tmp_path):
    p = sdrf(tmp_path, [("s1", "SILAC light", CARB, "a.raw")])
    assert sdrf_label.position_problems(p) == []


@pytest.mark.parametrize("cell, position", [
    ("NT=Acetyl;AC=UNIMOD:1;TA=Protein N-term;MT=Variable", "PP=Protein N-term"),
    ("NT=Acetyl;AC=UNIMOD:1;TA=Any N-term;MT=Variable", "PP=Any N-term"),
    ("NT=Amidated;AC=UNIMOD:2;TA=protein C-term;MT=Variable", "PP=Protein C-term"),
])


def test_a_position_written_in_ta_is_a_problem(tmp_path, cell, position):
    # the specification puts residues (or the Unimod site N-term/C-term) in TA= and the position in PP=
    found = sdrf_label.position_problems(sdrf(tmp_path, [("s1", LF, cell, "a.raw")]))
    assert len(found) == 1 and position in found[0] and "specification" in found[0]


def test_the_unimod_site_with_a_protein_position_is_fine(tmp_path):
    p = sdrf(tmp_path, [("s1", LF, "NT=Acetyl;AC=UNIMOD:1;TA=N-term;PP=Protein N-term;MT=Variable", "a.raw")])
    assert sdrf_label.position_problems(p) == []


# --- the SDRF's own characteristics columns -------------------------------------------------------

ISO_HEAD = "source name\tcharacteristics[stable isotope labeling]\tcomment[label]\tcomment[data file]\n"


def iso_sdrf(tmp_path, value, header=ISO_HEAD):
    p = tmp_path / "PXD2.sdrf.tsv"
    p.write_text(header + f"s1\t{value}\t{LF}\ta.raw\n")
    return p


def test_label_free_with_a_silac_characteristics_column_is_a_problem(tmp_path):
    """PXD002591: characteristics[stable isotope labeling] says SILAC heavy, comment[label] says label free."""
    p = iso_sdrf(tmp_path, "SILAC heavy lysine and arginine labeling")
    assert [k for k, _ in sdrf_label.problems(p)] == ["characteristics"]


def test_a_sentinel_in_the_labelling_characteristics_column_is_clean(tmp_path):
    assert sdrf_label.problems(iso_sdrf(tmp_path, "not applicable")) == []


def test_only_labelling_characteristics_columns_are_read(tmp_path):
    header = "source name\tcharacteristics[treatment]\tcomment[label]\tcomment[data file]\n"
    assert sdrf_label.problems(iso_sdrf(tmp_path, "SILAC heavy", header)) == []


# --- findings ------------------------------------------------------------------------------------------

def test_label_findings_report_a_contradicted_label_free_sdrf_as_one_blocker(tmp_path):
    findings = sdrf_label.label_findings(sdrf(tmp_path, [("s1", LF, TMT_MOD, "a.raw")]))
    assert [(f.rule, f.level) for f in findings] == [("label", "blocker")]
    assert "TMT" in findings[0].message


def test_label_findings_report_a_misread_modification_as_a_warning(tmp_path):
    cell = "NT=TMT6plex;AC=UNIMOD:737;PP=Protein N-term;MT=Fixed"
    findings = sdrf_label.label_findings(sdrf(tmp_path, [("s1", TMT, cell, "a.raw")]))
    assert [(f.rule, f.level) for f in findings] == [("label", "warning")]


def test_label_findings_are_empty_for_a_consistent_sdrf(tmp_path):
    assert sdrf_label.label_findings(sdrf(tmp_path, [("s1", LF, CARB, "a.raw")])) == []




DIMETHYL_CH = "NT=DIMETHYL0;AC=PRIDE:0000327"


@pytest.mark.parametrize("cell,label", [
    ("NT=Dimethyl;AC=UNIMOD:36;TA=K;PP=Any N-term;MT=Fixed", DIMETHYL_CH),
    ("NT=TMT6plex;AC=UNIMOD:737;TA=K;PP=Any N-term;MT=Fixed", TMT),
    ("NT=iTRAQ4plex;AC=UNIMOD:214;TA=K,Y;PP=Any N-term;MT=Fixed", TMT),
])
def test_a_reagent_on_lysine_only_at_the_peptide_n_terminus_is_a_problem(tmp_path, cell, label):
    found = sdrf_label.position_problems(sdrf(tmp_path, [("s1", label, cell, "a.raw")]))
    assert len(found) == 1
    assert "every K" in found[0] and "PP=Any N-term" in found[0] and "TA=K" in found[0]


@pytest.mark.parametrize("cell", [
    "NT=iTRAQ8plex;AC=UNIMOD:730;TA=K,N-term;MT=Fixed",
    "NT=TMT6plex;AC=UNIMOD:737;PP=Any N-term;MT=Fixed",
    "NT=Gln->pyro-Glu;AC=UNIMOD:28;TA=Q;PP=Any N-term;MT=Variable",
])
def test_reagent_sites_listed_apart_and_pyro_glu_are_fine(tmp_path, cell):
    assert sdrf_label.position_problems(sdrf(tmp_path, [("s1", TMT, cell, "a.raw")])) == []


def test_dimethyl_on_lysine_at_the_n_terminus_of_a_label_free_study_is_not_a_reagent(tmp_path):
    cell = "NT=Dimethyl;AC=UNIMOD:36;TA=K;PP=Any N-term;MT=Variable"
    assert sdrf_label.position_problems(sdrf(tmp_path, [("s1", LF, cell, "a.raw")])) == []


def test_dimethyl_on_lysine_at_the_n_terminus_of_a_tmt_study_is_a_ptm(tmp_path):
    cell = "NT=Dimethyl;AC=UNIMOD:36;TA=K;PP=Any N-term;MT=Variable"
    assert sdrf_label.position_problems(sdrf(tmp_path, [("s1", TMT, cell, "a.raw")])) == []


def test_the_suggested_split_names_every_declared_residue(tmp_path):
    cell = "NT=iTRAQ4plex;AC=UNIMOD:214;TA=K,Y;PP=Any N-term;MT=Fixed"
    found = sdrf_label.position_problems(sdrf(tmp_path, [("s1", TMT, cell, "a.raw")]))
    assert "TA=K,Y in one column" in found[0] and "TA=K,Y,N-term" in found[0]


def test_position_findings_name_the_check_of_each_finding(tmp_path):
    # the check ids let a caller name the pattern card that explains a finding
    p = sdrf(tmp_path, [("s1", TMT, "NT=TMT6plex;AC=UNIMOD:737;TA=K;PP=Any N-term;MT=Fixed", "a.raw"),
                        ("s2", TMT, "NT=TMT6plex;AC=UNIMOD:737;PP=Protein N-term;MT=Fixed", "a.raw")])
    ids = sorted(cid for cid, _ in sdrf_label.position_findings(p))
    assert ids == ["label.reagent-position", "label.reagent-protein-nterm"]
    assert set(ids) <= sdrf_label.CHECK_IDS


# Review fixes: the MaxQuant forms deposited parameter files use, iProX string methods, unreadable encodings,
# and a dimethyl PTM in a TMT study.
TMTPRO_MQPAR = ("<MaxQuantParams><parameterGroups><parameterGroup><multiplicity>1</multiplicity>"
                "<labelMods><string></string></labelMods><isobaricLabels>"
                "<IsobaricLabelInfo><internalLabel>TMTpro16plex-Lys126C</internalLabel>"
                "<terminalLabel>TMTpro16plex-Nter126C</terminalLabel></IsobaricLabelInfo>"
                "</isobaricLabels></parameterGroup></parameterGroups></MaxQuantParams>")


def test_maxquant_isobaric_label_info_gives_the_tmt_class():
    # the form MaxQuant 1.6+ writes, e.g. the deposited mqpar.xml of PXD063466
    assert sdrf_label.mqpar_classes(TMTPRO_MQPAR.encode()) == {"tmt"}


def test_maxquant_silac_states_in_label_mods_give_the_silac_class():
    xml = ("<MaxQuantParams><parameterGroups><parameterGroup><multiplicity>2</multiplicity>"
           "<labelMods><string></string><string>Arg10;Lys8</string></labelMods></parameterGroup>"
           "</parameterGroups></MaxQuantParams>")
    assert sdrf_label.mqpar_classes(xml.encode()) == {"silac"}


def test_maxquant_dimethyl_states_in_label_mods_give_the_dimethyl_class():
    xml = ("<MaxQuantParams><parameterGroups><parameterGroup><multiplicity>2</multiplicity>"
           "<labelMods><string>DimethLys0;DimethNter0</string><string>DimethLys4;DimethNter4</string></labelMods>"
           "</parameterGroup></parameterGroups></MaxQuantParams>")
    assert sdrf_label.mqpar_classes(xml.encode()) == {"dimethyl"}


def test_a_light_only_label_mods_entry_gives_no_class():
    xml = ("<MaxQuantParams><parameterGroups><parameterGroup><multiplicity>1</multiplicity>"
           "<labelMods><string></string></labelMods><isobaricLabels></isobaricLabels></parameterGroup>"
           "</parameterGroups></MaxQuantParams>")
    assert sdrf_label.mqpar_classes(xml.encode()) == set()


def test_an_unknown_xml_encoding_states_nothing():
    assert sdrf_label.mqpar_classes(b'<?xml version="1.0" encoding="bogus"?><MaxQuantParams/>') == set()


def test_quantification_methods_written_as_strings_are_read():
    # the iProX record builder writes quantificationMethods as plain strings
    assert sdrf_label.record_classes({"quantificationMethods": ["TMT-labeled proteomics"]}) == {"tmt"}


def test_dimethyl_ptm_on_the_protein_n_terminus_of_a_tmt_study_is_fine(tmp_path):
    cell = "NT=Dimethyl;AC=UNIMOD:36;PP=Protein N-term;MT=Variable"
    assert sdrf_label.position_problems(sdrf(tmp_path, [("s1", TMT, cell, "a.raw")])) == []
