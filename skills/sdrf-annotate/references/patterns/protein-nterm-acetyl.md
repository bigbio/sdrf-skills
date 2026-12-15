---
id: protein-nterm-acetyl
title: Protein N-terminal acetylation is a position, written in PP
triggers:
  modification: [Acetyl]
check: [label.terminus-in-ta, label.terminus-both]
priority: 2
source: PXD025726
---
## Correct

Rows from PXD025726; the values belong to that dataset.

```tsv
source name	comment[data file]	comment[modification parameters]
PXD025726-Sample-1	SILAC1_Rad6_DTT.raw	NT=Acetyl;AC=UNIMOD:1;PP=Protein N-term;MT=Variable
PXD025726-Sample-3	SILAC1_Rad6_Urea.raw	NT=Acetyl;AC=UNIMOD:1;PP=Protein N-term;MT=Variable
```

## Common mistake

```tsv
source name	comment[data file]	comment[modification parameters]
PXD025726-Sample-1	SILAC1_Rad6_DTT.raw	NT=Acetyl;AC=UNIMOD:1;TA=Protein N-term;MT=Variable
PXD025726-Sample-3	SILAC1_Rad6_Urea.raw	NT=Acetyl;AC=UNIMOD:1;TA=Protein N-term;PP=Protein N-term;MT=Variable
```

## Why

TA holds residues (or the Unimod sites N-term and C-term); PP holds the position (Table Cell values). A position written in TA, alone or also in PP, converts to an unknown modification. Acetylation of any protein N-terminal residue needs no TA at all.

## Where to find the values

The variable modifications of the search: `Acetyl (Protein N-term)` in MaxQuant files, or the PRIDE record.
