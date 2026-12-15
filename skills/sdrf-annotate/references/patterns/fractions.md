---
id: fractions
title: Fractions of one sample share its source name and technical replicate
triggers:
  file_words: ['(?i)(?:^|[_-])f(?:r|rac)?\d{1,2}(?:[_.-]|$)', '(?i)fraction']
  columns: ['comment[fraction identifier]']
priority: 1
source: PXD054559
---
## Correct

Rows from PXD054559; the values belong to that dataset.

```tsv
source name	comment[label]	comment[fraction identifier]	comment[technical replicate]	comment[data file]
PXD054559-Sample-2	NT=TMT127N;AC=PRIDE:0000519	1	1	xb10855.raw
PXD054559-Sample-2	NT=TMT127N;AC=PRIDE:0000519	2	1	xb10856.raw
PXD054559-Sample-2	NT=TMT127N;AC=PRIDE:0000519	3	1	xb10857.raw
```

## Common mistake

```tsv
source name	comment[label]	comment[fraction identifier]	comment[technical replicate]	comment[data file]
PXD054559-Sample-2	NT=TMT127N;AC=PRIDE:0000519	1	1	xb10855.raw
PXD054559-Sample-2	NT=TMT127N;AC=PRIDE:0000519	1	2	xb10856.raw
PXD054559-Sample-2	NT=TMT127N;AC=PRIDE:0000519	1	3	xb10857.raw
```

## Why

A fraction is a part of one sample, not a repeated measurement: the files of one fractionated sample keep its source name and technical replicate and number the fractions 1..n. Writing fractions as technical replicates makes a pipeline average them instead of combining them. File names such as `_f01`, `_fr3` or `frac12` usually mean fractions.

## Where to find the values

The fractionation step in the methods (high-pH reversed phase, SCX, gel slices, OFFGEL) and its number of fractions; the run file names.
