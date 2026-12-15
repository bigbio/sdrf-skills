---
id: iodotmt-labels
title: iodoTMT sixplex uses channels 126 to 131 and labels cysteine
triggers:
  modification: [iodoTMT]
  record_words: ['(?i)iodo-?TMT']
priority: 2
source: PXD012160
---
## Correct

Rows from PXD012160; the values belong to that dataset.

```tsv
source name	comment[label]	comment[data file]	comment[modification parameters]
PXD012160-Sample-1	TMT126	7May2018_Suping_iodoTMT_F1_180508091957.raw	NT=iodoTMT6plex;AC=UNIMOD:1342;TA=C;MT=Fixed
PXD012160-Sample-3	TMT128	7May2018_Suping_iodoTMT_F1_180508091957.raw	NT=iodoTMT6plex;AC=UNIMOD:1342;TA=C;MT=Fixed
PXD012160-Sample-5	TMT130	7May2018_Suping_iodoTMT_F1_180508091957.raw	NT=iodoTMT6plex;AC=UNIMOD:1342;TA=C;MT=Fixed
```

## Common mistake

```tsv
source name	comment[label]	comment[data file]	comment[modification parameters]
PXD012160-Sample-1	TMT126	7May2018_Suping_iodoTMT_F1_180508091957.raw	NT=TMT6plex;AC=UNIMOD:737;TA=K;MT=Fixed
PXD012160-Sample-3	TMT128N	7May2018_Suping_iodoTMT_F1_180508091957.raw	NT=TMT6plex;AC=UNIMOD:737;TA=K;MT=Fixed
PXD012160-Sample-5	TMT130N	7May2018_Suping_iodoTMT_F1_180508091957.raw	NT=TMT6plex;AC=UNIMOD:737;TA=K;MT=Fixed
```

## Why

iodoTMT is a cysteine-reactive sixplex: its channels are TMT126 to TMT131, with no N or C suffix (those belong to 10-plex and larger sets), and its modification is iodoTMT6plex (UNIMOD:1342) on C, not TMT6plex on K and the N-terminus. Redox designs often compare the same sample under two conditions: keep one source name for one sample.

## Where to find the values

The labelling reagent and plex in the methods, and the fixed modifications of the search.
