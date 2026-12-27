# PXD050100 - BLOCKED (no sourced run to genotype map)

Study (on topic): Dyrk1a-I48K knock-in mice, autism-related phenotypes, whole brain phosphoproteomics (Roh et al., Mol Psychiatry 2025, PMID 39633007, doi:10.1038/s41380-024-02865-2, PMC12092274). Not found in sdrf-annotated-datasets.

## What the record supports
- 12 RAW files, Q Exactive; method 120min_top10_CE25_Service (Cell Signaling Technology service).
- Supplementary Methods, part iii: PTMScan Multi-Pathway on 3 homozygous Dyrk1a-KI (1 male, 2 female) and 3 age- and sex-matched WT brains, 2-3 months. The PRIDE text mentions "WT and heterozygous", which conflicts with this.
- RAW header sample field: C1, C1, C2, C2, C3, C3, D1, D1, D2, D2, D3, D3 for runs 26649-26660, so six samples run in duplicate.

## What is missing
Which of C1-C3 and D1-D3 is knock-in and which is wild type, and the sex of each. Assigning C/D to genotype would be a guess; it was not inferred from Dyrk1a abundance or fold-change direction.

## Sources checked
PRIDE record and file list; RAW headers of all 12 files; article full text; supplementary PDF (MOESM1) and Excel files MOESM2-8 (sheet names, headers and first rows: group-level results only, no run or sample list seen). The pepXML files were not read (they are search output per run). No code repository linked in the record.

## Would unblock
The submitters' (or Cell Signaling's) sample sheet linking C1-D3 to genotype and sex.
