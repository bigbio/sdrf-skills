# PXD010230 annotation report

Status: BLOCKED. No SDRF, manifest or provenance record was written.

Neuro: CSF from Alzheimer disease, Lewy body dementia and subjective cognitive impairment patients (Exp Cell Res 2018, doi:10.1016/j.yexcr.2018.08.007).

## Blockers
1. `sdrf-tools build` cannot express the design. Each run is one patient's CSF (16O) mixed 1:1 with a pooled 18O standard, so each file needs an `18O light` (PRIDE:0000889) row and an `18O heavy` (PRIDE:0000888) row. `build` accepts two rows per file only for TMT, iTRAQ and SILAC labels and answered: `build refused: samples.tsv: file 'sample1.yep' is claimed by both 'CSF_sample1' and 'CSF_pool_standard'`.
2. `sample2.yep` and `sample3.yep` in PRIDE are byte-identical (MD5 215e03b787fb922030f97c9ff54ef01c, 55,313,431 bytes). PRIDE gives sample2 as memory impairment and sample3 as Alzheimer disease, and their peak lists come from different acquisitions (2017AUG03 and 2017MAY23). One raw file is therefore missing, and which one cannot be told.

## What is established
- Sample to disease, from each `sampleN.pride.mztab.gz`: 1, 4, 7 Lewy body dementia; 3, 6, 9 Alzheimer disease; 2, 5, 8 memory impairment (SCI in the paper).
- File to sample: `sampleN.yep` and `sampleN.mzid` share the name; the mzid points to the peak list of "Homira N".
- Search (mzIdentML): trypsin, 1 missed cleavage, 1.2 Da / 0.4 Da, Label:18O(1) and Label:18O(2) variable at the peptide C-term, no fixed modification.
- Instrument Agilent 6330 Ion Trap (peak list headers and PRIDE).

## Prepared, ready to build
`work/samples.tsv` and `work/technical.tsv` (from `work/make.py`). Samples 2 and 3 have disease `not available` because of blocker 2.

## Would unblock
- `tools/build.py` `CHANNEL_RE` accepting `18O light` and `18O heavy` (not changed here: outside this dataset's directory).
- The correct sample2 or sample3 `.yep` from the submitter. Without it, the two rows stay `not available` for disease, or the pair is left out.

## Not available
Age, sex and developmental stage: the paper is closed access (Unpaywall `closed`, Europe PMC abstract only, no PMCID).
