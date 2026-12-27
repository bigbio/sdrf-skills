# PXD025269 - status: BLOCKED (no SDRF built)

Study: postmortem dorsolateral prefrontal cortex (BA9) proteomics in substance use disorder (neuro-related; Tondo et al., Transl Psychiatry 2021, doi 10.1038/s41398-021-01367-x). Not found in sdrf-annotated-datasets; raw names checked by grep there, no hit.

## Why blocked
No source assigns the 58 raw files to donors or to case/control groups.

- The paper analyses 20 brains (8 cocaine use disorder, 12 controls); the deposit has 58 raw files (brain00..brain22 series and Brain_13..Brain_80 series, plus two mzML-only runs c7/d8). Which files are the 20 published brains is not stated.
- proteinGroups.txt columns are named Brain_N only (62 samples), no group.
- Supplementary files (four .docx: imaging methods, white-matter voxel table, GO terms, differential proteins) contain no sample table.
- PRIDE record and protocols describe the cohort only in general terms ("substance use disorder and controls").

Group must not be reconstructed from the published differential proteins.

## What would unblock
A per-file table from the authors (UTHealth Brain Collection, Walss-Bass / Grassi-Oliveira): raw file, donor ID, diagnosis, age, sex, PMI, replicate status.
