# PXD047282 - BLOCKED

Human brain homogenate and synaptoneurosome proteomics in progressive supranuclear palsy (PSP) and controls
(McGeachan et al., Nat Neurosci 2025, PMID 40670683, PMC12321572). Neuro: yes. No SDRF was built.

## Why

No source says which of the 42 runs (20231005_DRIX033_1 ... _42) is which donor, preparation
(total homogenate or synaptic fraction) or brain region.

Checked:

- PRIDE record and file list: file names carry only a run number.
- `report.pg_matrix.tsv` (deposited DIA-NN output): columns are the same run numbers.
- Raw-file headers (first 500 KB of all 42 files): no sample name; the sequence row has only an
  autosampler position (GB1 ... GE8, BA1 ... BB2).
- Article text and reporting summary: Extended Data Table 1 lists donors (diagnosis, brain bank number,
  age, sex, APOE) and which donors entered the frontal cortex and substantia nigra proteomics, but no run
  numbers. The other two downloaded tables list antibodies.
- Edinburgh DataShare 10283/8977 (the article's data deposit): limma results, GO/SynGO tables and figure
  statistics; a search of its text and spreadsheet files found no run or raw-file name.

A map reconstructed from the protein intensities or from plate order would be a guess.

## What would unblock

The submitters' sample sheet for DRIX033: run number to brain bank number, region and preparation.

## Problems in the PRIDE record, for whoever annotates it

- Instrument: PRIDE says Orbitrap Fusion Lumos, its sample protocol says SCIEX TripleTOF 6600; the raw
  headers and the article say Orbitrap Exploris 480.
- The data processing protocol describes a RUNX1-ETO haematopoietic stem cell study, not this one.
- Acquisition: DIA, 45 variable windows, 135 min method (headers and article).
