---
id: factor-values
title: A factor value carries the compared groups, with the same values as its characteristic
triggers:
  columns: ['factor value[']
check: [design.hollow, design.id-factor]
priority: 1
source: PXD025726
---
## Correct

Rows from PXD025726; the values belong to that dataset.

```tsv
source name	characteristics[genotype]	characteristics[biological replicate]	comment[data file]	factor value[genotype]
PXD025726-Sample-1	RAD6 wild type	1	SILAC1_Rad6_DTT.raw	RAD6 wild type
PXD025726-Sample-2	RAD6 C88S	1	SILAC1_Rad6_DTT.raw	RAD6 C88S
```

## Common mistake

```tsv
source name	characteristics[genotype]	characteristics[biological replicate]	comment[data file]	factor value[genotype]
PXD025726-Sample-1	RAD6 wild type	1	SILAC1_Rad6_DTT.raw	not available
PXD025726-Sample-2	RAD6 C88S	1	SILAC1_Rad6_DTT.raw	not available
```

## Why

A factor names the variable the study compares, and each row's factor value is that row's group, the same value as the matching characteristic. A factor that is not available on every row, a plex or run tag (a batch), or a sample identifier carries no comparison. With no contrast in the study, leave the factor out.

## Where to find the values

The comparison in the paper's aims and figure legends; each run's group from the deposited sample table, the channel map or the file names.
