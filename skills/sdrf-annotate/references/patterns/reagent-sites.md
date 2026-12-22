---
id: reagent-sites
title: A labelling reagent on lysine and on the peptide N-terminus takes two columns
triggers:
  label: [TMT, iTRAQ, dimethyl]
  modification: [TMT, iTRAQ, Dimethyl]
check: label.reagent-position
priority: 1
source: PXD054559
---
## Correct

Rows from PXD054559; the values belong to that dataset.

```tsv
source name	comment[label]	comment[modification parameters]	comment[modification parameters]
PXD054559-Sample-1	NT=TMT126;AC=PRIDE:0000516	NT=TMTpro;AC=UNIMOD:2016;TA=K;MT=Fixed	NT=TMTpro;AC=UNIMOD:2016;PP=Any N-term;MT=Fixed
PXD054559-Sample-2	NT=TMT127N;AC=PRIDE:0000519	NT=TMTpro;AC=UNIMOD:2016;TA=K;MT=Fixed	NT=TMTpro;AC=UNIMOD:2016;PP=Any N-term;MT=Fixed
```

## Common mistake

```tsv
source name	comment[label]	comment[modification parameters]
PXD054559-Sample-1	NT=TMT126;AC=PRIDE:0000516	NT=TMTpro;AC=UNIMOD:2016;TA=K;PP=Any N-term;MT=Fixed
PXD054559-Sample-2	NT=TMT127N;AC=PRIDE:0000519	NT=TMTpro;AC=UNIMOD:2016;TA=K;PP=Any N-term;MT=Fixed
```

## Why

TMT, iTRAQ and dimethyl label every lysine and every peptide N-terminus. `TA=K;PP=Any N-term` in one cell means a lysine only when it is at a peptide N-terminus, so internal lysines are not searched. The specification asks for two columns (Table Cell values: a modification at a residue and at a terminus takes two columns): one with TA=K, one with PP=Any N-term and no TA. Not iodoTMT: it labels cysteine only, so it takes one column (see iodotmt-labels).

## Where to find the values

The fixed modifications of the search (`mqpar.xml`, `parameters.txt`, the PRIDE record) and the reagent in the methods.
