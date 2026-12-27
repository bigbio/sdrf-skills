# PXD003173 - BLOCKED (no SDRF built)

Study: cynomolgus monkey t-MCAO stroke model, cerebral cortex, chronic phase (Law et al., J Proteome Res 2017, 10.1021/acs.jproteome.6b00651). Neuro-related. Not found in sdrf-annotated-datasets.

## Why blocked
The 19 iTRAQ runs (I01-I19) cannot be assigned to one of the two iTRAQ 8-plex sets, so their channels cannot be mapped to samples.

- The channel map per set is known: SI Table S-1. Set 1 (113..121) = monkeys 1-4, set 2 = monkeys 5-8, contralateral/ipsilateral in pairs (113, 115, 117, 119 contralateral; 114, 116, 118, 121 ipsilateral). Groups and infarct volumes: Table S-2.
- No source read says which run belongs to set 1 or set 2. Checked: PRIDE record and file names (I01_3h_A1 ... I19_6h_D1); all SI files (Tables S-1 to S-11, peptide and protein lists); headers of the .wiff files inside 18 of the 19 iTRAQ archives (data folder, method and sample names such as Sample001, F007 or N/A; the "SET1" field also appears in a phosphopeptide run, so it is not the iTRAQ set); the head of I01's ProteinPilot exports.
- The digit in the file names (A1/A2/A3, B1/B2, ...) is not a documented set code. Ratios or identifications must not be used to infer the set.

## What would unblock it
A run list from the authors (I01..I19 to iTRAQ1 or iTRAQ2), or the main-paper text if it states this (closed access, not read: Europe PMC has the abstract only, Unpaywall reports no open copy).

## Not read
Main article text; I08 .wiff header; the .group files (about 1 GB each); FDR workbooks and full peptide summaries.

## Known for a later run
Trypsin; iodoacetamide; iTRAQ8plex; TripleTOF 5600, DDA; ProteinPilot 4.5 (SI Table S-5); N01-N04 are unlabelled profiling runs and P01-P05 TiO2 phosphopeptide runs, whose source composition also needs confirming (pooling).
