# PXD029940: BLOCKED (sample codes in the file names are not defined)

No SDRF was built. In scope: small extracellular vesicles from primary rat astrocytes, and rat brain SIM (SUMO) pull-downs.

## What is established
- 177 Thermo raw files and 52-53 per-lane PEAKS protein lists. No publication is linked in PRIDE; the matching paper is
  Fernandez et al., Brain Res 2023 (PMID 37972846, not open access). Its Research Square preprint (rs-3193222, read in
  full, with Supplementary Tables 1 and 2) and the bioRxiv record 10.1101/2020.09.15.298554 (abstract only) were read.
- Organism is rat (Sprague Dawley in the preprint; protein lists are *_RAT). PRIDE says Homo sapiens, "epithelial cell",
  which is wrong. Instrument LTQ Orbitrap Velos Pro, CID 35, Peaks Studio 8.0.
- The preprint's proteomics compares sEVs from GFP, SUMO-1, SUMO-2 transfections and from control, corticosterone,
  2-D08 treatments.

## What is missing
No source maps the file name codes to samples:
- Gel D lanes A to N (42 files), Gel E1 IE1-3 and PE1-3, Gel F PS1-3 and PC1-3: no definition anywhere.
- Gel E2 C_1-3 and Cort1-6: "C" and "Cort" suggest control and corticosterone, but nothing defines them, and where
  2-D08 is in this series is unknown.
- Ursula HIP/LI/RI a-d (72 files): rat hippocampus and left/right insula SIM pull-downs labelled "PD"; the preprint
  does not describe this experiment at all, so groups (and the meaning of animals 1-3 and 6-8) are unknown.
- Whether the suffixes _1 to _3 and a to d are gel slices or repeat injections is not stated (the paper says eight
  slices per lane).

## To unblock
A lane/sample sheet from the submitter (Wyneken lab): lane or code -> species, sample type, treatment, replicate, and the
meaning of the file suffixes, including the in vivo SIM pull-down experiment.
