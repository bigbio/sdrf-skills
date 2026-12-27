# PXD055579 annotation report

Status: BLOCKED (no source for the TMT channel to sample map). No SDRF was built.

Neuro-related: mouse dorsal raphe nuclei proteomics (TPH2-KO, SERT-KO, C57Bl/6N wild type).

## What is known
- 24 raw files: one TMT11 plex, high-pH fractions 1-24 (Q Exactive HF-X, per PRIDE).
- 9 samples (3 mice per genotype, dorsal raphe punches pooled per mouse); channel 11 (131C) is a bulk pool; channel 9 (130C) is empty.
- PRIDE protocol: samples were labelled using "randomly assigned TMT11 channels".

## Sources exhausted
- PRIDE record and file list (only results_proteome.xlsx and the FASTA besides the raw files).
- results_proteome.xlsx: one sheet; columns are sample names (Carrier, sert1-3, tph1-3, wt1-3), no channel numbers. The column order is not a channel order.
- Publication (PMC11655531, Commun Biol 2024): describes only TPH2-KO and WT, no channel table.
- Supplementary files (3 PDFs, searched for channel/TMT terms; 1 xlsx with source data of figures): no channel map.
- `sdrf-tools channel-evidence` failed (Europe PMC HTTP 500); the sources above were read directly.
- Raw headers were not read: they do not record which animal went on which TMT channel.

## What would unblock it
The TMT channel to sample table (which of 126-131N carries sert1-3, tph1-3, wt1-3), from the authors (Alenina / Mertins labs) or a deposited design file, for example the MaxQuant parameter or annotation file with channel names.
