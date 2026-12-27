# PXD045737: enzyme-free isolation of brain-derived extracellular vesicles

Status: BLOCKED (no SDRF written)

## Why
The 37 EV runs (220428_BS_MS_1 to 36, with number 16 twice) cannot be assigned to brain sample, gradient fraction (F1/F2) or collagenase treatment (with/without).

Established: runs 1-18 were searched as mouse and 19-36 as human (input file lists of 220509_BS_MS_EVs_Mouse.msf and _Human.msf). The other 26 runs are the two 13-fraction high-pH peptide libraries (220620_Human_*, 220620_Mouse_*).

Checked and without a map:
- PRIDE record and file list (no design file, pdStudy or pdResult).
- Full text and supplements s001, s002 (GO enrichment tables) and s003 (PDF).
- msf head and tail of both EV searches: the only study variable is Sample Type = Sample.
- Raw headers of the EV runs: only run numbers and autosampler positions.
- Human and Mouse HpH msf files were not opened (library fractions).

File names carry no condition, and the 18 runs per species do not match an obvious design (3 brains x F1/F2 x with/without would be 12), so no order-based assignment is made.

## What would unblock it
A run table from the authors (BS_MS number to species, brain, fraction, collagenase, and what the second run 16 is), or the Proteome Discoverer .pdStudy/.pdResult with study factors.
