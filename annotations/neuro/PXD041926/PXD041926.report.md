# PXD041926 - status: BLOCKED

Neonatal mouse (male C57BL/6J, PND5) hippocampus, S. epidermidis vs saline, one TMT11 plex, 20 fractions (Lumos_201207_07-26.raw). On topic (nervous tissue). No SDRF built.

## Why
The channel-to-condition assignment has no source.

- Deposited pdResult, `AnalysisDefinition` table (read by HTTP range requests, saved as work/AnalysisDefinition_0_1.bin): the study definition maps channels to a numeric "[new factor]" of kind BiologicalReplicate only:
  126=ref, 127N=3, 127C=10, 128N=1, 128C=7, 129N=5, 129C=4, 130N=6, 130C=9, 131N=8, 131C=2.
  It holds no group/treatment factor; the quantification ratios are each channel over 126. File order gives fractions 1-20.
- Paper (PMC10366453, iScience 10.1016/j.isci.2023.107217): no channel or animal-number table. Figure 1 (PCA, heatmap) shows the two groups without sample labels. Supplements mmc2-mmc4 hold fold changes, correlations and infant data only; mmc1 and mmc5 text has no channel map.
- PRIDE record: no design file, only the raw files, the .msf and the .pdResult.

Numbers 1-5 = saline and 6-10 = infected would be a convention guess, and using Lcn2 abundance would be inference from the result direction. Neither is evidence.

## What would unblock
The authors' (or the Gothenburg Proteomics Core's, project 4113) list of which biological replicate numbers 1-10 received saline and which S. epidermidis.

## Other findings for a later annotation
- Reference channel 126 (pool of all samples); TMT11; MMTS (Methylthio, C) fixed, TMT6plex K and peptide N-term fixed, Oxidation M variable; 5 ppm / 0.6 Da; SPS-MS3, CID 35 MS2, HCD 65 MS3.
