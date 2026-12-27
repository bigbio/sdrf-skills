# PXD026260 - BLOCKED (no sample-to-channel map)

"Brain tissus of Oryzias melastigma under hypoxia, rep2". No SDRF was built.

## Relevance
Nervous tissue (PRIDE organism part Brain): on topic.

## What blocks it
The data are iTRAQ 8-plex (Mascot quantitation method `iTRAQ 8plex` in the deposited `F17FTSHMHT0045_rep2.dat` header), 19 fraction runs (.wiff). Nothing states which reporter channel holds which sample.

## Sources read
- PRIDE record and file list. No publication is linked. The record text describes testis dissection and reproductive effects (text of Wang et al. 2016, Nat Commun), which contradicts the title and organism part "Brain".
- Mascot .dat header (first 20 kB): search parameters only, no sample names.
- Lai et al. 2021, Front Mar Sci, doi:10.3389/fmars.2021.618489 (brain iTRAQ of O. melastigma, hypoxia; 3 pooled biological replicates): no channel assignment. It cites PXD022579.
- Its supplementary tables 1-5 (figshare): no channel or sample columns. Table 1 is named for a different sequencing-centre job (F19FTSHMHT1141) than this deposit (F17FTSHMHT0045).
- PRIDE PXD022579 ("rep3" of the same series): same record text, no design file.
- `sdrf-tools channel-evidence`: only the PRIDE record available.

It is also not established that this replicate set is the one analysed in the 2021 paper.

## Search settings seen (for a later attempt)
Trypsin; fixed Carbamidomethyl (C), iTRAQ8plex (N-term, K); variable Oxidation (M), iTRAQ8plex (Y); precursor 0.05 Da; fragment 0.1 Da; TripleTOF 5600 (record).

## To unblock
The submitter's channel-to-sample table (113-121, with generation and normoxia/hypoxia) for replicate 2, and confirmation that the samples are brain.
