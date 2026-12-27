# PXD005215: BLOCKED (no iTRAQ channel-to-animal map)

iTRAQ Analysis of DJ-1 Knockout Rodent Brains (Hauser et al. 2017, Mol Neurodegener 12:70, PMC5622528). No SDRF was built.

## What is known

- Six 2D-LC-MS/MS iTRAQ 8-plex experiments, 73 raw files (`.raw.gz`): rat cytosol runs 3 and 4, rat mitochondria-enriched runs 1 and 2, mouse cytosol runs 1 and 2.
- Channel 113 is the pooled standard of the respective fraction (paper, Methods).
- Rats: 7 wild type and 7 DJ-1 knockout, 6-month-old male Long Evans. Mice: 9 wild type and 5 DJ-1 knockout, 14-15 months (PRIDE sample protocol; paper).
- Search settings (paper Methods and mzTab): Mascot, 20 ppm / 0.3 Da, iTRAQ8plex N-term and K fixed, Methylthio (C), Oxidation (M), iTRAQ8plex (Y) variable.
- Instrument: the raw headers read name an Orbitrap Elite.

## What is missing

Which animal, or at least which genotype, sits in channels 114-119 and 121 of each of the six experiments.

## Sources checked

- PRIDE record and file list.
- Paper full text (Europe PMC XML), Figure 1.
- Supplementary tables MOESM1 (protein log2 KO/WT ratios only), MOESM5 (metabolites), MOESM7 (RNA-seq).
- mzid `AnalysisSampleCollection` of all six experiments: samples are named only `113` to `121`.
- mzTab metadata of five experiments (the sixth download returned an HTML page instead of the file): no assay or sample description.
- The first megabytes of three raw files: method and instrument strings, no sample table.
- GEO GSE71968 (RNA-seq of the rat brains): genotype per GEO sample, no iTRAQ channel.
- `sdrf-tools channel-evidence` failed (Europe PMC HTTP 500).
- Not read: supplementary TIFF figures MOESM2, 3, 4 and 6 (their legends describe blots and immunostaining), the MGF files beyond their start.

Genotypes were not derived from reporter ratios (for example DJ-1 depletion): that would be reconstruction from the direction of results, not evidence.

## What would unblock

A table from the authors (or in a future PRIDE update) giving, for each of the six experiments, the animal or genotype loaded in each iTRAQ channel.
