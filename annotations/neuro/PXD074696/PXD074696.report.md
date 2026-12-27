# PXD074696 - BLOCKED (no file-to-condition assignment)

Human iPSC-derived cortical neurons, 5'tRF GluCTC mimic vs scrambled control, label-free DDA-PASEF (timsTOF Pro), 10 runs, 5 biological replicates per condition. Neuro-related. Not annotated before (annotated.sh, annotations/). No SDRF written.

## Why
Nothing states which of the files Eanna_001..010 is mimic and which is control.

## Sources checked
- PRIDE record and file list; paper (PMC13874467).
- MaxQuant combined.zip: summary.txt and parameters.txt use the raw file names as experiment names; proteinGroups.txt columns likewise.
- SampleInfo.xml of run 001: empty description; sample ID equals the file name.
- Europe PMC supplementary files: supplementary figure legends (docx) and figures; no sample table.

No assignment was inferred from protein abundance or run order.

## Unblocks
A table from the authors or PRIDE mapping Eanna_001..010 to mimic/scrambled (and neuronal differentiation batch).
