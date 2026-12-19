---
id: replicates-batches
title: Biological and technical replicates, and batches, are separate columns
triggers:
  file_words: ['(?i)(?:^|[_-])rep\d', '(?i)batch', '(?i)(?:^|[_-])r\d(?:[_.-]|$)']
priority: 2
source: PXD025726
---
## Correct

Rows from PXD025726; the values belong to that dataset.

```tsv
source name	characteristics[biological replicate]	comment[technical replicate]	comment[data file]
PXD025726-Sample-1	1	1	SILAC1_Rad6_DTT.raw
PXD025726-Sample-5	2	1	SILAC2_Rad6_DTT.raw
```

## Common mistake

```tsv
source name	characteristics[biological replicate]	comment[technical replicate]	comment[data file]
PXD025726-Sample-1	1	1	SILAC1_Rad6_DTT.raw
PXD025726-Sample-5	1	2	SILAC2_Rad6_DTT.raw
```

## Why

Independent cultures, animals or donors are biological replicates (different source names, numbered 1..n within a group); repeated injections of one sample are technical replicates (same source name). Giving every donor replicate 1, or calling separate cultures technical replicates, hides the design. Preparation and LC batches go in `comment[sample preparation batch]` and `comment[lc batch]`, not in a factor.

## Where to find the values

The methods (n per group, injections per sample) and the run file names (`rep2`, `_R3`, `batch1`).
