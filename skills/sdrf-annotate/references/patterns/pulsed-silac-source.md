---
id: pulsed-silac-source
title: In pulsed SILAC, the light and heavy rows of one file are one sample
triggers:
  record_words: ['(?i)\bpulsed?\b', '(?i)\bpSILAC\b', '(?i)dynamic SILAC']
check: channel.same-sample
priority: 2
source: PXD009801
---
## Correct

Rows from PXD009801; the values belong to that dataset.

```tsv
source name	characteristics[treatment]	assay name	comment[label]	comment[data file]
RPMI8226 proteomics heavy light 0 hr	dynamic SILAC heavy medium pulse, 0 h	Seq33331_E1O1-light	SILAC light	Seq33331_E1O1.RAW
RPMI8226 proteomics heavy light 0 hr	dynamic SILAC heavy medium pulse, 0 h	Seq33331_E1O1-heavy	SILAC heavy	Seq33331_E1O1.RAW
```

## Common mistake

```tsv
source name	characteristics[treatment]	assay name	comment[label]	comment[data file]
RPMI8226 0 hr light	dynamic SILAC heavy medium pulse, 0 h	Seq33331_E1O1-light	SILAC light	Seq33331_E1O1.RAW
RPMI8226 0 hr heavy	dynamic SILAC heavy medium pulse, 0 h	Seq33331_E1O1-heavy	SILAC heavy	Seq33331_E1O1.RAW
```

## Why

In a pulse, one culture is switched from light to heavy medium and harvested: its light and heavy signals come from the same cells. They share one source name, and the assay name carries the channel so rows stay unique. Separate source names are right only when the channels are different samples mixed together.

## Where to find the values

The labelling scheme in the methods (pulse length, medium switch) and the PRIDE record's description.
