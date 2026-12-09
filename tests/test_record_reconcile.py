"""Tests for tools.record_reconcile.

Every case here is a defect observed in a real annotated batch, where the written value was a
valid ontology term that passed `parse_sdrf` and a repository review gate while contradicting
the deposit it described. The accession in each docstring is the deposit the case came from.
"""

from __future__ import annotations

from tools.record_reconcile import (
    BLOCKER,
    MAJOR,
    MINOR,
    acquisition_from_run_name,
    check_acquisition,
    check_cleavage_agent,
    check_disease,
    check_instrument,
    check_labelled,
    check_organism,
    check_organism_part,
    proteases_in_record,
    reconcile,
    sentences,
    term_name,
)


def rec(**kw) -> dict:
    base = {"title": "", "projectDescription": "", "sampleProcessingProtocol": "",
            "dataProcessingProtocol": "", "quantificationMethods": []}
    base.update(kw)
    return base


class TestSentences:
    def test_does_not_split_on_decimals(self):
        assert len(sentences("Peptides were 1.5 ug. Next step.")) == 2

    def test_does_not_split_on_a_temperature(self):
        """A trailing '37 °C.' keeps the following clause in the same sentence.

        That merges two sentences, which is the safe direction: a merged sentence carrying
        both a digest cue and a role-exclusion word is rejected, so the check fails closed.
        """
        assert len(sentences("Digested at 37 °C. Peptides were desalted.")) == 1

    def test_does_not_split_on_abbreviations(self):
        assert len(sentences("Enzymes, e.g. trypsin, were used. Then LC-MS.")) == 2


class TestProteaseRole:
    """The matched word must be playing the part of a digest reagent."""

    def test_tryptic_is_trypsin(self):
        """PXD044170: '\\btrypsin' does not match 'tryptic', so the real enzyme was lost."""
        r = rec(sampleProcessingProtocol="Tryptic digestion was performed using the SP3 protocol.")
        assert proteases_in_record(r) == ["Trypsin"]

    def test_chymotrypsin_like_activity_is_not_a_digest(self):
        """PXD044170: 'chymotrypsin-like activity' is a proteasome assay readout."""
        r = rec(projectDescription="Investigation of the UPS showed a higher chymotrypsin-like "
                                   "activity after TAC.",
                sampleProcessingProtocol="Tryptic digestion was performed for 50 ug protein.")
        assert proteases_in_record(r) == ["Trypsin"]

    def test_trypsin_as_the_analyte_is_not_a_digest(self):
        """PXD026332: a plasma peptidomics study that digests nothing."""
        r = rec(projectDescription=(
            "We investigated in plasma of heart failure patients the presence of pancreatic "
            "trypsin, a major enzyme responsible for digestion. The plasma trypsin levels are "
            "elevated. The peptides exhibit cleavage sites by trypsin."))
        assert proteases_in_record(r) == []

    def test_sequential_digest_reports_both_enzymes(self):
        """PXD027772: the second enzyme sits far from the single 'digested with'."""
        r = rec(sampleProcessingProtocol=(
            "30 ug of protein was digested with Lys-C (FUJIFILM Wako) for 4 h and subsequently "
            "with modified porcine trypsin for 16 h at 37 °C."))
        assert set(proteases_in_record(r)) == {"Trypsin", "Lys-C"}

    def test_incubation_phrasing_is_a_digest(self):
        """PXD056970: an in-gel digest stated as a 37 C incubation of a stated duration.

        Every cue lived in a neighbouring sentence ("in-gel" two sentences earlier,
        "overnight at 37" never), so a correctly annotated Trypsin was reported as a
        BLOCKER -- a false positive that pushes a curator to delete a true value.
        """
        r = rec(sampleProcessingProtocol=(
            "The gel pieces were shrunk by using 100 % acetonitrile, followed by treatment "
            "with 2 \u00b5g of trypsin at 37\u00b0C for 16 hours."))
        assert proteases_in_record(r) == ["Trypsin"]

    def test_incubated_protease_inhibitor_is_still_not_a_digest(self):
        """The widened cue must not drag in a protease named in another role."""
        r = rec(sampleProcessingProtocol=(
            "Lysates were prepared by treatment with a trypsin inhibitor at 37 \u00b0C for 2 h."))
        assert proteases_in_record(r) == []

    def test_search_setting_still_counts(self):
        """The submitter stating the search enzyme is still stating the digest."""
        r = rec(dataProcessingProtocol="The enzyme specificity was trypsin.")
        assert proteases_in_record(r) == ["Trypsin"]


class TestTermName:
    """SDRF does not fix key order; both spellings occur in the community corpus."""

    def test_nt_first(self):
        assert term_name("NT=Trypsin;AC=MS:1001251") == "Trypsin"

    def test_ac_first(self):
        """The order bigbio/sdrf-annotated-datasets itself writes."""
        assert term_name("AC=MS:1001251;NT=Trypsin") == "Trypsin"

    def test_extra_keys_do_not_confuse_it(self):
        assert term_name("NT=Lys-C;AC=MS:1001309;CS=K") == "Lys-C"

    def test_bare_label_passes_through(self):
        assert term_name("Trypsin") == "Trypsin"


class TestCleavageAgent:
    def test_ac_first_spelling_is_not_a_contradiction(self):
        """A correct annotation must not be reported as contradicting the record."""
        r = rec(sampleProcessingProtocol="Tryptic digestion was performed for 50 ug protein.")
        assert check_cleavage_agent(r, ["AC=MS:1001251;NT=Trypsin"]) == []

    def test_fabricated_enzyme_is_a_blocker(self):
        r = rec(sampleProcessingProtocol="Tryptic digestion was performed for 50 ug protein.")
        f = check_cleavage_agent(r, ["NT=Chymotrypsin;AC=MS:1001306"])
        codes = {x.code for x in f}
        # Both halves of the real defect are reported: a fabricated enzyme, and the actual
        # enzyme missing.
        assert "cleavage_agent_contradicted" in codes
        assert "cleavage_agent_incomplete" in codes
        assert BLOCKER in {x.severity for x in f}

    def test_unsupported_enzyme_when_record_names_none(self):
        f = check_cleavage_agent(rec(), ["NT=Trypsin;AC=MS:1001251"])
        assert f and f[0].code == "cleavage_agent_unsupported"

    def test_co_digest_reduced_to_one_enzyme(self):
        r = rec(sampleProcessingProtocol=(
            "Protein was digested with Lys-C for 4 h and subsequently with trypsin overnight."))
        f = check_cleavage_agent(r, ["NT=Trypsin;AC=MS:1001251"])
        assert [x.code for x in f] == ["cleavage_agent_incomplete"]
        assert f[0].severity == MAJOR

    def test_reserved_word_in_a_repeated_column_is_not_an_enzyme(self):
        """Runs taken before a second digest carry 'not applicable' in the second cleavage column."""
        r = rec(sampleProcessingProtocol=(
            "Protein was digested with Lys-C for 4 h and subsequently with trypsin overnight."))
        declared = ["NT=Lys-C;AC=MS:1001309", "NT=Trypsin;AC=MS:1001251", "not applicable"]
        assert check_cleavage_agent(r, declared) == []

    def test_only_a_reserved_word_against_a_described_digest_is_incomplete(self):
        r = rec(sampleProcessingProtocol="Protein was digested with trypsin overnight.")
        f = check_cleavage_agent(r, ["not applicable"])
        assert [x.code for x in f] == ["cleavage_agent_incomplete"]
        assert "reserved word" in f[0].summary

    def test_complete_co_digest_is_clean(self):
        r = rec(sampleProcessingProtocol=(
            "Protein was digested with Lys-C for 4 h and subsequently with trypsin overnight."))
        assert check_cleavage_agent(
            r, ["NT=Trypsin;AC=MS:1001251", "NT=Lys-C;AC=MS:1001309"]) == []

    def test_repeated_column_joined_by_the_cli_is_clean(self):
        """cmd_reconcile joins repeated cleavage-agent columns with '|'."""
        r = rec(sampleProcessingProtocol=(
            "Protein was digested with Lys-C for 4 h and subsequently with trypsin overnight."))
        assert check_cleavage_agent(
            r, ["NT=Trypsin;AC=MS:1001251|NT=Lys-C;AC=MS:1001309"]) == []

    def test_lys_c_pre_digest_missing_from_the_record_is_minor(self):
        """#114, PXD017607: the record says 'tryptic digestion', the paper Lys-C then trypsin."""
        r = rec(sampleProcessingProtocol="Proteins were reduced, alkylated and subjected to "
                                         "tryptic digestion.")
        f = check_cleavage_agent(r, ["NT=Trypsin;AC=MS:1001251|NT=Lys-C;AC=MS:1001309"])
        assert [(x.code, x.severity) for x in f] == [("cleavage_agent_unsupported", MINOR)]

    def test_lys_c_alone_against_a_trypsin_record_stays_a_blocker(self):
        """#114: no declared enzyme matches the record, so this is still a contradiction."""
        r = rec(sampleProcessingProtocol="Proteins were digested with trypsin overnight.")
        f = check_cleavage_agent(r, ["NT=Lys-C;AC=MS:1001309"])
        assert ("cleavage_agent_contradicted", BLOCKER) in [(x.code, x.severity) for x in f]
        assert "cleavage_agent_incomplete" in {x.code for x in f}

    def test_extra_non_pre_digest_enzyme_stays_a_blocker(self):
        r = rec(sampleProcessingProtocol="Proteins were digested with trypsin overnight.")
        f = check_cleavage_agent(r, ["NT=Trypsin;AC=MS:1001251", "NT=Chymotrypsin;AC=MS:1001306"])
        assert [(x.code, x.severity) for x in f] == [("cleavage_agent_contradicted", BLOCKER)]

    def test_drug_treatment_is_not_a_digest(self):
        """#111, PXD068487: 'treated with' a drug made a silent record look like a digest."""
        r = rec(sampleProcessingProtocol="Cells were treated with 10 uM inhibitor for 6 h and "
                                         "lysed. Peptides were analysed by LC-MS/MS.")
        f = check_cleavage_agent(r, ["NT=Trypsin;AC=MS:1001251"])
        assert [(x.code, x.severity) for x in f] == [("cleavage_agent_unsupported", MINOR)]

    def test_digest_without_an_enzyme_is_minor(self):
        """#111, PXD032169: the record describes the digest but never names the enzyme."""
        r = rec(sampleProcessingProtocol="Proteins were digested overnight on S-Trap columns.")
        f = check_cleavage_agent(r, ["NT=Trypsin;AC=MS:1001251"])
        assert [(x.code, x.severity) for x in f] == [("cleavage_agent_unsupported", MINOR)]
        assert "without naming the enzyme" in f[0].summary

    def test_enzyme_named_only_as_an_inhibitor_stays_a_blocker(self):
        r = rec(sampleProcessingProtocol="Lysates were treated with a trypsin inhibitor. "
                                         "Proteins were digested overnight.")
        f = check_cleavage_agent(r, ["NT=Trypsin;AC=MS:1001251"])
        assert [(x.code, x.severity) for x in f] == [("cleavage_agent_unsupported", BLOCKER)]
        assert "another role" in f[0].summary


class TestOrganism:
    def test_declared_species_absent_from_the_record(self):
        """PXD041192: PRIDE registers Homo sapiens for a murine study."""
        r = rec(title="Therapeutic remodelling of murine heart",
                projectDescription="Mice were given a coronary artery occlusion.")
        f = check_organism(r, "Homo sapiens")
        assert f and f.severity == BLOCKER

    def test_passing_mention_is_not_a_contradiction(self):
        """A human search database or ortholog must not flag a mouse deposit."""
        r = rec(title="Mouse heart proteome",
                dataProcessingProtocol="Searched against the human UniProt database.")
        assert check_organism(r, "Mus musculus") is None

    def test_agreement_is_clean(self):
        assert check_organism(rec(title="Mouse heart"), "Mus musculus") is None

    def test_organism_outside_the_vocabulary_is_never_flagged(self):
        """A yeast deposit whose prose mentions humans must not be reported.

        The check can only reason about species it knows; absence of an unknown species
        from the text carries no information.
        """
        r = rec(title="Saccharomyces cerevisiae proteome",
                projectDescription="Orthologs of the human complex were compared.")
        assert check_organism(r, "Saccharomyces cerevisiae") is None

    def test_species_named_only_in_a_reagent_is_ignored(self):
        """'modified porcine trypsin' is a reagent, not the organism under study."""
        r = rec(title="Proteome analysis",
                sampleProcessingProtocol="Digested with modified porcine trypsin overnight.")
        assert check_organism(r, "Mus musculus") is None

    def test_antibody_host_is_a_reagent(self):
        """#111, PXD066447: 'Rabbit mAb' in a MOLM-14 (human) phosphoproteome."""
        r = rec(title="MOLM-14 phosphotyrosine proteome",
                sampleProcessingProtocol="pTyr peptides were enriched with P-Tyr-1000 Rabbit mAb "
                                         "beads; blots used goat anti-mouse HRP.")
        assert check_organism(r, "Homo sapiens") is None

    def test_primary_antibody_target_still_names_the_species(self):
        """'anti-human CD45' points at the sample, unlike a secondary 'anti-mouse IgG'."""
        r = rec(title="Immune cell proteome",
                sampleProcessingProtocol="Cells were sorted with anti-human CD45 beads.")
        assert check_organism(r, "Mus musculus") is not None

    def test_declared_cell_line_outweighs_a_species_from_another_experiment(self):
        """#111, PXD064455: HeLa SILAC; 'mice' appears only in an in-vivo experiment."""
        r = rec(title="SILAC proteomics of HeLa cells",
                projectDescription="In vivo experiments in mice confirmed the phenotype.")
        assert check_organism(r, "Homo sapiens") is not None
        assert check_organism(r, "Homo sapiens", "HeLa") is None

    def test_cell_line_of_another_species_does_not_excuse_it(self):
        """The line only vouches for its own species, and only when the record names it."""
        r = rec(title="SILAC proteomics", projectDescription="Mice were treated.")
        assert check_organism(r, "Homo sapiens", "HeLa") is not None


class TestOrganismPart:
    def test_title_names_adipose_not_heart(self):
        """PXD028158: PRIDE's dropdown said Heart; the title says epicardial adipose tissue."""
        r = rec(title="Proteomics of epicardial adipose tissue in heart failure patients")
        f = check_organism_part(r, "heart")
        assert any(x.code == "organism_part_contradicted" and x.severity == BLOCKER for x in f)

    def test_title_names_aortic_arches(self):
        """PXD020406: 'aortic arches' -- note plural, which a \\barch\\b pattern misses."""
        r = rec(title="Wild-type and O/E uPA in mouse aortic arches")
        assert any(x.code == "organism_part_contradicted" for x in check_organism_part(r, "heart"))

    def test_run_names_name_a_cell_line(self):
        """PXD045956: 22 of 66 runs are HCT116, annotated as mouse heart."""
        runs = ["20220608_HCT116_DDA_1", "20220608_HCT116_DDA_2", "mouse_heart_1"]
        f = check_organism_part(rec(), "heart", runs)
        assert any(x.code == "run_names_name_a_cell_line" for x in f)

    def test_run_names_name_another_organ(self):
        """PXD051406: 22 of 42 runs are named Aorta-*."""
        f = check_organism_part(rec(), "heart", ["Aorta-Ctr_01", "Aorta-Ctr_02", "heart_1"])
        assert any(x.code == "run_names_name_another_organ" for x in f)

    def test_cultured_material_has_no_anatomical_source(self):
        r = rec(title="Proteome of hiPSC-derived cardiomyocytes")
        assert any(x.code == "organism_part_from_cultured_material"
                   for x in check_organism_part(r, "heart"))

    def test_genuine_tissue_is_clean(self):
        r = rec(title="Left ventricular tissue from eight individuals")
        assert check_organism_part(r, "heart", ["LV_1", "LV_2"]) == []

    def test_sentinel_is_never_flagged(self):
        assert check_organism_part(rec(title="epicardial adipose"), "not available") == []


class TestInstrument:
    def test_vendor_cannot_write_the_format(self):
        """PXD076291: a Thermo Q Exactive HF declared for Bruker .d files."""
        f = check_instrument(rec(), "Q Exactive HF", ["a.d.zip", "b.d.zip"])
        assert any(x.code == "instrument_cannot_write_these_files" and x.severity == BLOCKER
                   for x in f)

    def test_bruker_cannot_write_thermo_raw(self):
        """PXD029649: timsTOF Pro declared over Thermo .raw files."""
        f = check_instrument(rec(), "timsTOF Pro", ["MD131PRM1_1.raw"])
        assert any(x.code == "instrument_cannot_write_these_files" for x in f)

    def test_neutral_formats_do_not_trigger(self):
        assert not [x for x in check_instrument(rec(), "Q Exactive HF", ["a.mzML"])
                    if x.code == "instrument_cannot_write_these_files"]

    def test_matching_vendor_is_clean(self):
        assert check_instrument(rec(), "Q Exactive HF", ["a.raw"]) == []

    def test_protocol_names_a_more_specific_model(self):
        r = rec(sampleProcessingProtocol="Data were recorded on a Q Exactive HF-X.")
        f = check_instrument(r, "Q Exactive", ["a.raw"])
        assert any(x.code == "instrument_contradicted" for x in f)


class TestDisease:
    def test_disease_on_control_named_runs(self):
        """PXD027772: 20 of 44 runs are SKM_WT_*, all asserting Duchenne muscular dystrophy."""
        runs = ["SKM_DMD_1", "SKM_DMD_2", "SKM_WT_3", "SKM_WT_4"]
        f = check_disease(rec(), "duchenne muscular dystrophy", runs)
        assert any(x.code == "disease_on_control_runs" and x.severity == BLOCKER for x in f)

    def test_control_arm_named_only_in_the_record(self):
        """PXD055505: runs use a bare C_ prefix, but the record says 'sham group'."""
        r = rec(projectDescription="Mice were divided into a sham group (n = 10) and an "
                                   "ischemic group (n = 10).")
        f = check_disease(r, "cerebrovascular disease", ["C_Brain_1", "I_Brain_1"])
        assert any(x.code == "disease_with_control_arm_in_record" for x in f)

    def test_value_that_is_not_a_disease_term(self):
        """PXD046496: 'inflammation' resolves only to a symptom/phenotype ontology."""
        f = check_disease(rec(), "inflammation", ["r1"])
        assert any(x.code == "not_a_disease_term" for x in f)

    def test_generic_registry_bucket(self):
        f = check_disease(rec(), "cardiovascular system disease", ["r1"])
        assert any(x.code == "generic_disease_bucket" for x in f)

    def test_sentinel_and_normal_are_clean(self):
        assert check_disease(rec(), "not available", ["ctrl_1"]) == []
        assert check_disease(rec(), "normal", ["ctrl_1"]) == []

    def test_specific_diagnosis_without_controls_is_clean(self):
        assert check_disease(rec(), "dilated cardiomyopathy", ["P1", "P2"]) == []


class TestAcquisition:
    def test_dda_library_runs_in_a_dia_deposit(self):
        """PXD050447: 200 of 799 runs are _DDALib_, all annotated DIA."""
        runs = ["s_DIA_1", "s_DIA_2", "pool_DDALib_F01"]
        declared = ["Data-independent acquisition"] * 3
        f = check_acquisition(declared, runs)
        assert f and f[0].severity == BLOCKER

    def test_sciex_ida_is_dda(self):
        assert acquisition_from_run_name("2018_pool_IDA_6") == "Data-dependent acquisition"

    def test_prm_with_a_trailing_digit(self):
        """PXD031424: 188 of 248 runs are *PRM1..N, annotated DDA."""
        assert acquisition_from_run_name("AMPK-Control-Try-PRM1") == "Parallel reaction monitoring"

    def test_parameter_spelling_is_understood(self):
        f = check_acquisition(["NT=Data-independent acquisition;AC=PRIDE:0000450"],
                              ["sample_DDA_1"])
        assert f and f[0].code == "acquisition_contradicted_by_run_name"

    def test_agreement_is_clean(self):
        assert check_acquisition(["Data-independent acquisition"] * 2, ["a_DIA_1", "b_SWATH_2"]) == []

    def test_uninformative_run_names_are_clean(self):
        assert check_acquisition(["Data-independent acquisition"] * 2, ["1.raw", "2.raw"]) == []


class TestLabelled:
    def test_quantification_method_field_is_decisive(self):
        """PXD016095: PRIDE registers 'MS1 based isotope labeling'."""
        r = rec(quantificationMethods=["MS1 based isotope labeling"])
        assert check_labelled(r, "NT=label free sample;AC=MS:1002038") is not None

    def test_reductive_demethylation_spelling(self):
        """PXD016095: the submitter wrote 'demethylation', not 'dimethylation'."""
        r = rec(sampleProcessingProtocol=(
            "Chemical labeling by reductive demethylation was performed, labeling 'light' for "
            "wt and 'heavy' for the knockout."))
        assert check_labelled(r, "NT=label free sample;AC=MS:1002038") is not None

    def test_tmt_plex(self):
        r = rec(sampleProcessingProtocol="Analysed with a TMT2-plex method.")
        assert check_labelled(r, "NT=label free sample;AC=MS:1002038") is not None

    def test_label_free_deposit_is_clean(self):
        r = rec(sampleProcessingProtocol="Label-free quantification was performed.")
        assert check_labelled(r, "NT=label free sample;AC=MS:1002038") is None

    def test_declared_labelled_channel_is_not_flagged(self):
        r = rec(quantificationMethods=["TMT"])
        assert check_labelled(r, "NT=TMT126;AC=MS:1002623") is None


class TestReconcileEntryPoint:
    def _rows(self, n=2, **over):
        base = {
            "source name": "PXD1-Sample-1",
            "characteristics[organism]": "Mus musculus",
            "characteristics[organism part]": "heart",
            "characteristics[disease]": "not available",
            "assay name": "run1",
            "comment[instrument]": "NT=Q Exactive HF;AC=MS:1002523",
            "comment[cleavage agent details]": "NT=Trypsin;AC=MS:1001251",
            "comment[proteomics data acquisition method]": "Data-dependent acquisition",
            "comment[label]": "NT=label free sample;AC=MS:1002038",
            "comment[data file]": "run1.raw",
        }
        base.update(over)
        return [dict(base, **{"assay name": f"run{i}", "comment[data file]": f"run{i}.raw"})
                for i in range(1, n + 1)]

    def test_clean_annotation_reports_nothing(self):
        r = rec(title="Mouse heart proteome",
                sampleProcessingProtocol="Samples were digested with trypsin overnight.")
        report = reconcile(r, self._rows(), "PXD000001")
        assert report.clean, report.render()
        assert "agrees with the deposit record" in report.render()

    def test_findings_are_ordered_and_rendered(self):
        r = rec(title="Proteomics of epicardial adipose tissue",
                sampleProcessingProtocol="Digested with trypsin.",
                quantificationMethods=["TMT"])
        report = reconcile(r, self._rows(), "PXD000002")
        assert not report.clean
        assert report.blockers
        assert report.render().splitlines()[0].startswith("PXD000002:")

    def test_empty_rows_are_safe(self):
        assert reconcile(rec(), [], "PXD000003").clean


def test_cli_reads_both_repeated_cleavage_columns(tmp_path, capsys):
    """PXD014175 / PXD033171: a Lys-C/trypsin co-digest in two cleavage-agent columns."""
    import argparse
    import json

    from tools.cli import cmd_reconcile

    record = tmp_path / "project.json"
    record.write_text(json.dumps({"sampleProcessingProtocol": (
        "Proteins were digested with Lys-C for 2 h and then with trypsin for 16 h.")}))
    sdrf = tmp_path / "x.sdrf.tsv"
    sdrf.write_text(
        "source name\tcomment[cleavage agent details]\tcomment[cleavage agent details]\n"
        "s1\tNT=Trypsin;AC=MS:1001251\tNT=Lys-C;AC=MS:1001309\n")
    args = argparse.Namespace(record=str(record), sdrf_file=str(sdrf), accession="PXD000000")
    assert cmd_reconcile(args) == 0
    out = capsys.readouterr().out
    assert "cleavage_agent_incomplete" not in out


class TestCellLineDeposits:
    """Cell-line SDRFs: the tissue of origin and the line's disease are properties of the line."""

    def test_tryptic_peptides_name_the_digest(self):
        """PXD061537: 'subjected to in-gel digestion' and 'Tryptic peptides were desalted' are
        two sentences; neither alone paired the enzyme with a digest cue."""
        r = rec(sampleProcessingProtocol=("The gel was stained and subjected to in-gel digestion. "
                                          "Tryptic peptides were desalted with C18 tips."))
        assert check_cleavage_agent(r, ["NT=Trypsin;AC=MS:1001251"]) == []

    def test_silent_record_is_minor_not_a_blocker(self):
        """PXD067012: the PRIDE protocol never describes the digest; the paper does."""
        r = rec(sampleProcessingProtocol="Samples were prepared with a click-chemistry protocol.")
        f = check_cleavage_agent(r, ["NT=Trypsin;AC=MS:1001251"])
        assert [x.code for x in f] == ["cleavage_agent_unsupported"] and f[0].severity == MINOR

    def test_undigested_study_stays_a_blocker(self):
        r = rec(sampleProcessingProtocol="Intact proteins were analysed by top-down MS.")
        f = check_cleavage_agent(r, ["NT=Trypsin;AC=MS:1001251"])
        assert f and f[0].severity == BLOCKER

    def test_repeated_cleavage_columns_are_both_read(self):
        """PXD014764: Trypsin and Lys-C in two columns, joined with '|' by the CLI."""
        r = rec(sampleProcessingProtocol=("Proteins were digested with Lys-C for 1 hour and then "
                                          "with trypsin overnight at 37 C."))
        rows = [{"comment[cleavage agent details]": "NT=Trypsin;AC=MS:1001251|NT=Lys-C;AC=MS:1001309",
                 "assay name": "run1", "comment[data file]": "run1.raw"}]
        assert not [f for f in reconcile(r, rows).findings if f.code.startswith("cleavage")]

    def test_tissue_of_origin_of_a_declared_cell_line(self):
        """PXD008132: 'castration resistant prostate cancer cell line, DU145' - the spec allows
        the tissue of origin in organism part (SAMPLE-GUIDELINES: cervix for HeLa)."""
        r = rec(projectDescription="We quantified proteins in the prostate cancer cell line DU145.")
        assert check_organism_part(r, "prostate gland", cell_line="DU 145") == []
        flagged = check_organism_part(r, "prostate gland")
        assert any(x.code == "organism_part_from_cultured_material" for x in flagged)

    def test_ipsc_derived_material_is_still_flagged_with_a_cell_line(self):
        r = rec(title="Proteome of hiPSC-derived cardiomyocytes")
        assert any(x.code == "organism_part_from_cultured_material"
                   for x in check_organism_part(r, "heart", cell_line="KOLF2.1J"))

    def test_cell_line_named_in_runs_of_a_cell_line_sdrf(self):
        runs = ["HepG2_ctrl_1", "HepG2_kd_1"]
        assert check_organism_part(rec(), "liver", runs, cell_line="HepG2") == []

    def test_control_arm_of_a_cell_line_keeps_the_line_disease(self):
        """PXD012927: HepG2 HULC-J6f1 vs J6f1-vector HepG2 'control sample'."""
        r = rec(sampleProcessingProtocol="The pull-down was mixed with the control sample.")
        runs = ["RChen_HULC1_1", "RChen_HULC1_2"]
        assert check_disease(r, "hepatoblastoma", runs, cell_line="HepG2") == []
        assert check_disease(r, "hepatoblastoma", ["ctrl_1", "kd_1"], cell_line="HepG2") == []
        assert any(x.code == "disease_with_control_arm_in_record"
                   for x in check_disease(r, "hepatoblastoma", runs))
