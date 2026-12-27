# PXD035902: BLOCKED

O-GlcNAc networking (NOTISE), Nat Chem Biol, doi 10.1038/s41589-025-02108-7 (PMC13423809). Neuro-related in part: mouse
brain interactome and O-GlcNAcome, plus primary neurons in non-MS follow-up. No SDRF was built.

## Why
No source assigns the TMT channels of the BAP1 knockout experiments to WT or knockout samples.
22 of the 46 raw files are multiplexed: `Glycomics_{1,2,3}_10Jan20_*` (5 files, "six tags" of TMT10plex) and
`John_22Nov19_Fraction*` (17 files, TMTsixplex total proteome).

Read and found silent: Methods (only "n = 3 for WT and n = 3 for BAP1 knockout"), Supplementary Information and
Reporting Summary text, Supplementary Table workbook sheet heads, the Byonic/PD processing and consensus workflows
(no sample or group definitions), the BAP1KO PSM exports (only the first lines: glycomics has `Abundance 127N`,
`129C`, `130N` and no group labels; the proteome export has no abundance columns).
The deposited analysis notebook takes ratios 130N/127N (trials 1 and 3) and 129C/127N (trial 2). It does not name which
channel is WT, so using it would infer the map from ratio direction. It also uses only three of the six channels.

## What is known for the other 24 files (usable once the map exists)
- HEK293T OGT interactome (SILAC): heavy K8/R6 = Dox-induced OGT-FLAG-HA, light = vehicle control (Methods).
- Brain and liver interactome (dimethyl): CH2O light = WT mice, CD2O heavy = OGT-FH mice (Methods).
- 293T, brain and liver glycomics (ETD/EThcD): unlabelled.

## What would unblock it
The submitters' channel table for both TMT sets: TMT tag to WT/BAP1-KO biological replicate, for the glycomics set and
for the total-proteome set, and which raw files belong to which replicate.
