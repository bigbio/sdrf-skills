# PXD058150: BLOCKED (no TMTpro channel-to-sample map)

No SDRF was written.

## What the deposit holds
32 Thermo RAW files (Rosencrans et al., Sci Adv 2025, PMC12383277; PINK1/Parkin mitophagy activators, HeLa YFP-Parkin/mt-Keima, relevant to Parkinson's disease):
- 18 `Logan_20231221_*` label-free: DMSO, MTK, MTKOA, OA, pa231, pa231OA, three each.
- 6 `Will_20250205_*` label-free: DMSO and MTK, three each.
- 8 `Will_20250211_*_TMTpro_01..08`: one TMTpro set in eight high-pH fractions (thermal proteome profiling).

## Blocker
The supplement (sciadv.ady0240_sm.pdf, "One-pot TPP experiment") says the TPP had 12 samples: 3 with MTK, 3 with FB231 and 6 with DMSO, labelled with TMTpro. It does not say which TMTpro channel carries which sample.
No search result, design file or channel table for the TMT runs is deposited.
The label-free files alone would not cover the dataset.

## Sources read
PRIDE record and file list; full text (Europe PMC); supplement PDF; Tables S5 and S6 (all sheet names, first rows); code S1 (no TMT or channel text); the three deposited .xlsx files (input-file sheet of the ID file, header rows of the two protein tables).
`sdrf-tools channel-evidence` failed with a read timeout on www.ebi.ac.uk, so its automated ladder was not run.
Raw files were not opened; a raw header does not hold the sample of a channel.

## What would unblock it
The authors' channel table for the TMTpro set (channel to MTK / FB231 / DMSO replicate), or the Proteome Discoverer study definition (.pdStudy or .msf) of the TMT search.

## Other points for a later annotation
- Instrument conflicts: the paper's Methods name a QExactive HF; PRIDE, the deposited ID workbook (input files of the Logan runs) and the supplement (TMT runs) name an Orbitrap Eclipse.
- MTK458 concentration differs by source: 5 uM (Methods, with O/A), 20 uM (Fig. 4 legend); Table S5 has both. TPP MTK458 is 100 uM in the supplement Methods and 50 uM in the Fig. S8 legend.
- The TMT search used a mouse proteome according to the supplement, although the cells are HeLa.
