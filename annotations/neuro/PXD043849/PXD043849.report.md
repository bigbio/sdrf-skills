# PXD043849 - BLOCKED (no TMT channel-to-sample map)

Study: acute USP7 depletion in mouse primary cortical neurons (Usp7fl/fl; Trp53-/-, E15), TMTpro 16-plex,
12 fractions (JM5848-JM5859); Cell Reports, doi 10.1016/j.celrep.2025.115231 (PMC11922642). Neuro-related
(Hao-Fountain syndrome, primary neurons).

The design is known: catalytically dead Cre (CD) and wild-type Cre (WT), harvested at DIV6 and DIV8, four
replicates each. No source says which TMTpro tag holds which of the 16 samples.

Checked: PRIDE record and file list (12 raw, 12 mzIdentML); article full text including STAR Methods; supplement 1
(PDF text: no TMT tag names); supplement 2 workbook (sheet "In vitro TMT-MS" names samples CD_D6_1 to WT_D8_4 but
carries no tag column; no tag names in its strings); supplement 3 not downloaded (107 MB; size only listed);
start and end of one mzIdentML (no sample or label annotation seen; not read in full).
The column order of the supplement table is not evidence of tag order.

## What would unblock
The authors' tag table (126 ... 134N to CD/WT, DIV6/DIV8, replicate).

No duplicate hit for the raw names in the annotated-datasets clone.
