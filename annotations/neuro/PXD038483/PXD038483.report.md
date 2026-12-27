# PXD038483: BLOCKED

Study: SS-31 vs saline in brain cortical microvessels of aged male C57BL/6J mice (Seman et al., GeroScience 2023, doi 10.1007/s11357-023-00845-y, PMC10643806). On topic (brain vasculature in ageing and dementia).

## Why no SDRF was written
One TMT10plex set (10 mice, 5 + 5) in 18 high-pH fractions (Rutkai_110921_SF01..SF18.raw). No source states which mouse or group is in which TMT channel.

## Sources read
- PRIDE record and file list: 18 raw files only; no search output, MaxQuant parameters or design file.
- Article full text; Figure 1 (cerebral blood flow, animal labels CI_/CII_) and Figure 4 (heatmap, columns SS31_r1-r5 and vehicle_r2-r5; vehicle_r1 excluded from statistics). Neither names a channel.
- The PMC open-access package of the article has no supplementary tables.
- Raw headers were not read for a channel map (the instrument method does not normally carry one).

## What would unblock it
The channel-to-mouse sheet of the TMT10 labelling (UAMS proteomics core) or the MaxQuant experimental design / proteinGroups output with sample-named reporter columns, from the authors.

## Partial facts for a later run (from the PRIDE protocols, not verified against raw headers)
Mus musculus, male, 18 months or older, C57BL/6J, brain cortical microvessels; trypsin; Orbitrap Eclipse, SPS-MS3; MaxQuant 2.0.3.0, 3 ppm / 0.5 Da, carbamidomethyl C fixed, oxidation M and protein N-term acetyl variable.
