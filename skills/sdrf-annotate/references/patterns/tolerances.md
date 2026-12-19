---
id: tolerances
title: Precursor and fragment tolerances are the search settings, each in its own unit
triggers:
  record_words: ['(?i)\bppm\b', '(?i)mass tolerance']
priority: 3
source: PXD025726
---
## Correct

Rows from PXD025726; the values belong to that dataset.

```tsv
source name	comment[data file]	comment[precursor mass tolerance]	comment[fragment mass tolerance]
PXD025726-Sample-1	SILAC1_Rad6_DTT.raw	10 ppm	0.5 Da
PXD025726-Sample-3	SILAC1_Rad6_Urea.raw	10 ppm	0.5 Da
```

## Common mistake

```tsv
source name	comment[data file]	comment[precursor mass tolerance]	comment[fragment mass tolerance]
PXD025726-Sample-1	SILAC1_Rad6_DTT.raw	0.5 Da	10 ppm
PXD025726-Sample-3	SILAC1_Rad6_Urea.raw	0.5 Da	10 ppm
```

## Why

The precursor tolerance (MS1) is usually a few ppm; the fragment tolerance (MS2) is ppm or Da depending on the analyzer (about 0.5 Da in an ion trap, 0.02 Da or 20 ppm in an Orbitrap). Swapping them, or taking an isolation window or a first-search value, misleads every reanalysis. When the search files give no main-search value, write `not available`.

## Where to find the values

`parameters.txt` or `mqpar.xml` (MaxQuant), the search engine's parameter file, or the PRIDE record's data processing protocol.
