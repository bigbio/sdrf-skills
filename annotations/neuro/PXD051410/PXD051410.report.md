# PXD051410 - BLOCKED (no sourced TMTpro channel to sample map)

Study (on topic: neural retina): mouse oxygen-induced retinopathy, P17 retinas (Yagi et al., Angiogenesis 2024, PMID 39096357, doi:10.1007/s10456-024-09940-w, PMC11564381). Not found in sdrf-annotated-datasets.

## What the record supports
- 16 RAW files (F1-F12, F1B, F2B, F6B, F7B), Orbitrap Fusion Lumos, TMTpro, SPS-MS3.
- Supplementary methods: 18 samples in the TMT set; 12 are reported here (OIR vs room-air control, n=6 per group), 6 will be reported in a separate study.

## What is missing
Which TMTpro channel holds which OIR or control mouse, and which channels hold the 6 other samples.

## Sources checked
PRIDE record and file list; article text (PMC OA copy); supplementary DOCX (MOESM1); one mzid.gz result file (grep for sample, source-file and reporter terms: no channel names found); RAW headers of two files (no sample or channel information; method 180min_Orbiter_tmtpro2eachmouse). mzXML/mgf peak lists were not read. No code repository linked.

## Would unblock
A channel to sample table from the authors (PI: Zhongjie Fu / Lois Smith).
