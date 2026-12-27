# PXD039514: BLOCKED

Neuro related (3xTg-AD mouse hippocampus and cortex, TBN treatment; Zhou et al., Front Pharmacol 2023, PMC10025301).

## Why
PRIDE holds no vendor raw files. The file list (API `projects/PXD039514/files/all`, checked 2026-12-27) has
only `C1-peptides_1_0_0.mzid`, `C1-peptides_1_1_0.mzid`, `H1-peptides_1_0_0.mzid`, `H1-peptides_1_1_0.mzid`
(labelled RAW by PRIDE) and two `.pep.xml` search files. `comment[data file]` may only name vendor raw files
(TripleTOF 5600, so `.wiff`), so no SDRF can be built.

## Other inconsistencies seen
- PRIDE software field says MaxQuant; the protocol says PEAKS 8.5.
- PRIDE experiment type says affinity purification; the paper describes TMT expression proteomics.
- The paper states that each group pools 6 mice; a TMT channel map was not searched further.

## To unblock
The submitter deposits the `.wiff` / `.wiff.scan` files and the TMT channel-to-group map per fraction and tissue.
