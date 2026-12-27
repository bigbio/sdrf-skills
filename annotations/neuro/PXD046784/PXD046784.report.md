# PXD046784: BLOCKED (no channel-to-sample map)

Neuro-related: yes (5xFAD mouse prefrontal cortex). Not found in datasets/, sandbox/, open PRs or claims of others.

## What is known
- 20 raw files HFX6_FFRA22H000826-845; deposited Proteome Discoverer exports for two searches, run1 and run2.
- Each export has 11 TMTpro channels (126, 127N, 127C, 128N, 128C, 129N, 132N, 132C, 133N, 133C, 134N), labelled only "Control" (126) and "Sample" (all others).
- Paper (PMC11336928) and Data S3: WT denatured-ChABC, 5xFAD denatured-ChABC, 5xFAD ChABC, n = 5 each (15 samples); Methods: mice male and female, 5 months old.
- PeptideGroups show TMTpro and Carbamidomethyl; PRIDE's "TMT6plex" PTM field does not match.

## Why blocked
No source assigns a channel to a sample, names which raw files belong to run1 or run2, or explains how 15 samples map to 11 channels per search (or what the second search holds).
Matching the supplement's per-sample values against the exported channel values would be reconstruction, which is not accepted as evidence.

## Sources exhausted
- PRIDE record and file list.
- Full text (Europe PMC) and all five supplements (PMC open-access bucket: docx and four xlsx): sample names without channels.
- Deposited Match_result-*.rar (Proteins and PeptideGroups tables of run1/run2): no sample names. Extracted tables deleted after reading (disk).
- Raw headers not read (they carry no channel-to-sample map).

## What would unblock
The Novogene labelling sheet: sample per channel per TMT set, and the raw files of each set.
