---
id: silac-label-mods
title: SILAC heavy and medium channels carry a Label modification
triggers:
  label: [SILAC]
  record_words: ['(?i)\bSILAC\b']
check: label.bare-silac
priority: 1
source: PXD025726
---
## Correct

Rows from PXD025726; the values belong to that dataset.

```tsv
source name	comment[data file]	comment[label]	comment[modification parameters]
PXD025726-Sample-1	SILAC1_Rad6_DTT.raw	SILAC light	NT=Label:13C(6)15N(2);AC=UNIMOD:259;TA=K;MT=Variable
PXD025726-Sample-2	SILAC1_Rad6_DTT.raw	SILAC heavy	NT=Label:13C(6)15N(2);AC=UNIMOD:259;TA=K;MT=Variable
```

## Common mistake

```tsv
source name	comment[data file]	comment[label]	comment[modification parameters]
PXD025726-Sample-1	SILAC1_Rad6_DTT.raw	SILAC light	NT=Oxidation;AC=UNIMOD:35;TA=M;MT=Variable
PXD025726-Sample-2	SILAC1_Rad6_DTT.raw	SILAC heavy	NT=Oxidation;AC=UNIMOD:35;TA=M;MT=Variable
```

## Why

`SILAC heavy` names the channel, not the isotopes. Without a `Label:` modification the conversion assumes Arg10 (heavy) and Arg6 (medium), so a Lys8-only experiment is searched wrongly. Declare each heavy or medium label as its own modification column (Lys8 = UNIMOD:259 on K, Arg10 = UNIMOD:267 on R), on every row of the file.

## Where to find the values

The labels of the search: `mqpar.xml` or `parameters.txt` (Lys8, Arg10), the PRIDE record's data processing protocol, or the methods.
