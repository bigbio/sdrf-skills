---
id: tmt-channel-map
title: One row per file and channel, each channel with its own sample
triggers:
  label: [TMT, iTRAQ]
check: [channel.one-channel, channel.same-sample]
priority: 1
source: PXD054559
---
## Correct

Rows from PXD054559; the values belong to that dataset.

```tsv
source name	characteristics[cell line]	characteristics[sample type]	comment[label]	comment[data file]
PXD054559-Sample-1	pooled	bridge	NT=TMT126;AC=PRIDE:0000516	xb10855.raw
PXD054559-Sample-2	HEK293T	study sample	NT=TMT127N;AC=PRIDE:0000519	xb10855.raw
PXD054559-Sample-10	HCT116	study sample	NT=TMT131N;AC=PRIDE:0000580	xb10855.raw
```

## Common mistake

```tsv
source name	characteristics[cell line]	characteristics[sample type]	comment[label]	comment[data file]
PXD054559-Sample-1	HEK293T	study sample	NT=TMT126;AC=PRIDE:0000516	xb10855.raw
PXD054559-Sample-2	HEK293T	study sample	NT=TMT126;AC=PRIDE:0000516	xb10856.raw
PXD054559-Sample-3	HEK293T	study sample	NT=TMT126;AC=PRIDE:0000516	xb10857.raw
```

## Why

A multiplexed file holds one sample per channel, so it needs one row per channel, each with that channel's sample. A pooled reference or bridge channel is a sample of its own (`characteristics[sample type]` bridge or reference, pooled). One channel on every row, or channels that nothing tells apart, loses the design.

## Where to find the values

The channel map in the paper's supplement or methods, the deposited sample table, or the reporter columns of the result files.
