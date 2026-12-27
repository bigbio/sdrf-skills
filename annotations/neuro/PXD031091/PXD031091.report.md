# PXD031091 - BLOCKED

NGLY1-deficient and control iPSC-derived human cortical neurons (Manole et al., Cell Rep 2023, PMID 38039131, PMC10826878). Neuro-related. No SDRF was written.

## Why
40 raw files are deposited.
- 18 runs carry a condition in the file name, confirmed by the search folder paths in the RGAM-02..22 mzid files (`Pellet_WT` / `Pellet_Mutant`): `20180906_RGAM_{ctrl,mutant}_{1,2}` and `20181018_RGAM_{WT1,WT2,Mut1-1,Mut1-2,Mut2-1,Mut2-2,Mut3}-pellet_{1,2}`.
- 22 runs, `20190930_RGAM_{32..42}_{1,2}`, have no sourced sample identity. Their mzid search folders read `RGAM_NN_deglyco` with no line or condition. The raw headers (32, 33, 35, 38, 40, 42 checked) give only the file name, an EvoSep slot and a generic method. The article (STAR Methods) and its supplementary PDF hold no run-to-sample table.
- The protocol text also does not describe a deglycosylation step, so it is not even established whether these 22 runs are the laser-capture neurite samples.

## Sources read
PRIDE record and file list; Europe PMC full text; PMC supplementary PDF (PMC OA S3 copy); source paths of the small mzid files and of the pellet mzid files (20 of 21 listed IDs read; 21 failed with connection resets); raw headers.

## What would unblock
A table from the authors (or the submitter) that maps RGAM_32 to RGAM_42 to iPSC line (Mut1-3, WT1-3), sample type (LCM neurite or other) and treatment (deglycosylation).
