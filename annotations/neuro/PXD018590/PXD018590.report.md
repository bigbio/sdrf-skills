# PXD018590: BLOCKED (no TMT channel to mouse map)

Study: Bai et al., Neuron 2020 (PMID 31926610, PMC7318843), Alzheimer's disease brain proteomics. This accession holds mouse (5xFAD) TMT runs: 158 raw files plus pepXML search output (`ad_wp_b01_*`, `ad_wp_b02_h_*`, `ad_wp_b02_w_*`, `ad_b1_whp_*`). The pepXML files sampled from each family were searched against a mouse database with TMT on K and peptide N-terminus, carbamidomethyl C fixed and oxidation M variable. No SDRF was built.

## Why blocked

Nothing gives which mouse (genotype, age, replicate) is in which TMT channel of which batch.

Sources checked:
- PRIDE record and file list: no design or parameter file, only RAW and pepXML. The sample protocol says "two mouse models (5xFAD and Tau P301S)" with 10 TMT tags; no channel table.
- Paper full text (PMC open-access text): mice are 5xFAD and littermate controls of 3, 6 and 12 months, both sexes; no channel assignment and no Tau P301S.
- Supplements Data S1-S7 and the PDF (BioStudies S-EPMC7318843): channel labels are given for the human pools and individual cases (Data S2A, S4A). The mouse tables (Data S1, S6) give per-sample intensity columns labelled by group and replicate number, with no TMT channel or batch.
- Data S files do not mention the raw file name families.

Open questions beyond the channel map: which biological experiment each file family is (`b01`/`b1`, `b02_h`, `b02_w`), and whether any of them holds Tau P301S mice.

## What would unblock it

The authors' channel table for each TMT batch (batch or file family, channel, mouse genotype, age, sex, replicate), or the JUMP quantification parameter file that names the channels.
