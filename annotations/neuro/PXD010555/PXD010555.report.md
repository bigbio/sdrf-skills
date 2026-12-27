# PXD010555: arginine-rich (PR)n peptides, ALS model (ribosome interactome and chromatin/whole-cell proteomes)

Status: BLOCKED (no SDRF built)

Topic check: neuro-related (C9ORF72 ALS dipeptide repeats; cell-line experiments).

The deposit has three parts
- 24 label-free IP runs (Bruker .d.zip): mapped by the deposited MaxQuant summary.txt (IPtxt.zip) to RPS3 bait and control IPs, with and without PR20, 3 replicates x 2 injections. This part could be annotated (the cell line and the bait, RPS3 in the deposit versus RPS9 in the 2018 preprint, still need the published methods).
- 15 fractions 20180305_EZ_Van_PR20_E04_TMT11_F*: 11 reporter channels, no channel-to-sample map found.
- 15 files 20180706_EZ_Vanesa*: 8 reporter channels. "proteinGroups normalized.txt" names eight samples (C_1, C_2, RP20_10uM_1/2, RP20_20uM_1/2, protamine_30mM_1/2) but does not state which reporter channel each is; the preprint calls this experiment iTRAQ 8-plex.

Why blocked: the channel maps of both isobaric experiments are missing, and an SDRF covering only the IP runs would not describe the deposit. Column order or values were not used to assign channels.

Sources read: PRIDE record and file list; summary.txt and parameters.txt of IPtxt, PR20txt and PR20Chromtxt; proteinGroups tables of the two isobaric searches; bioRxiv preprint 10.1101/441808 v1; PubMed record of the paper (doi 10.15252/embj.2019103311).
Not read: published full text and supplement (PMC returns no full text; Europe PMC supplementary endpoint and Springer returned 5xx).

What would unblock: the published methods or supplement, or the authors' channel table, for the TMT11 and 8-plex experiments.
