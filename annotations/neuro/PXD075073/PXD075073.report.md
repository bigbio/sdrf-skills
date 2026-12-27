# PXD075073 - BLOCKED (no file-to-layer/replicate assignment)

E15.5 mouse cortex dissected into VZ/SVZ, IZ and CP, 4 replicate groups (12 brains), label-free DIA-PASEF (timsTOF HT), 12 runs. Neuro-related. Not annotated before. No SDRF written.

## Why
Files are Sample01..Sample12; nothing states which layer and replicate group each is.

## Sources checked
- PRIDE record and file list; paper (PMC13269823).
- Orbi5546_Proteins_Report.tsv: run labels are Orbi5546_Sample01..12 only, no condition columns.
- SampleInfo.xml / HyStarMetadata.xml of Sample08 (the only .zip; the other runs are .7z): no layer or description.
- Supplementary PDFs and Excel source data: per-layer values (Fig. 4) without a link to run names.

Matching source-data values to the report columns, or marker abundance, would be reconstruction and was not used.

## Also noted
PRIDE says Spectronaut/DIA; the paper says the samples were analysed with MaxQuant.

## Unblocks
A sample sheet mapping Sample01..12 to layer and replicate group.
