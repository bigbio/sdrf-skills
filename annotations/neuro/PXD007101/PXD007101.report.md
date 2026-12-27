# PXD007101 - diGly ubiquitinome method: HeLa, U2OS and mouse brain

Status: BLOCKED (no SDRF written)

Neuro relevance is partial: a methods study in which mouse brain is one application (6 of 86 raw files).

## Why
No source assigns most raw files to a cell line. The article (open copy, repub.eur.nl/pub/102864) says HeLa and U2OS cells were used, but file names (`1653_F_..._Bort_FW/Rev`, `1709_L`, `1716_L_..._BTZ`, `1735_L`, `1743_L`, `1799_L`) do not say which run is which.

## Sources checked
PRIDE record; article; supplement mmc1-mmc7 (mmc2-mmc6 workbooks: first rows and column names; FW/Rev/Unl experiments only; mmc3 names untreated HeLa runs `1863_...`, which are not deposited); the three deposited modificationSpecificPeptides tables; raw header strings of one file per name group (only a HeLa QC method name in the 1709 files, which does not identify the sample).

## What is sourced
- `1594_F_EdwinMientjes_diGly_[2e_]WT_pool_01-03` (6 files) are the mouse brain runs (Mouse_brain_modificationSpecificPeptides.txt).
- PRIDE lists only Homo sapiens, although mouse brain files are deposited.

## Unblock
A submitter table of run to cell line, treatment (Bortezomib / DMSO / none), SILAC label direction (FW/Rev, which of Lys4/Arg6 or Lys8/Arg10) and biological replicate.
