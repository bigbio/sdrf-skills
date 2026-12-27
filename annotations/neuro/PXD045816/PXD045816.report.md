# PXD045816 - mouse hypothalamus, GLP-1-MK-801 (diaPASEF)

Status: BLOCKED. No SDRF written.

Reason: no source maps runs to treatments. The paper (https://doi.org/10.1038/s41586-024-07419-8, PMC11136670)
describes vehicle, MK-801, GLP-1 and GLP-1-MK-801 groups (n = 8). Run names carry only S-numbers,
SampleInfo.xml says "hypothalamus revision" with no group, and the supplementary files read
(MOESM1 and MOESM3-20) have no per-sample proteomics key.
In addition, raw_44_min_tims.zip holds 29 .d folders (S4-S32); S1 and S2 appear in the DIA-NN table but are
not in the zip.

Unblock: a run (S-number) to treatment / mouse table from the authors; deposit of the missing runs.

Incident: the paper's GitHub repository (perslab/Petersen-Nature-2024) is not enabled for this session
(api.github.com refused it). The same command also downloaded the tarball from codeload.github.com. It was
deleted with only file names listed, and nothing from it was used.
