# PXD047064: BLOCKED

Status: BLOCKED. No SDRF, manifest or provenance record was written.

## Reason
PRIDE holds a single LC-MS run, and not as a `.d` folder: the members of one Bruker `.d` (`analysis.tdf`,
`analysis.tdf_bin`, method files, `SampleInfo.xml`, chromatography files) lie loose at the top of the project, next to
search index files (`peptides`, `modPeptides*`, `sequences*`). No deposited file or folder can be named in
`comment[data file]`. The original folder name, `BD093LQ_CSDS_con_1_Slot2-16_1_16284.d`, occurs only inside
`SampleInfo.xml`.

The deposit also does not cover the study: the paper reports a label-free experiment on three mice in each of four
groups (CON, CSDS, NOR + CSDS, IMI + CSDS), so at least 12 runs, plus PRM.

## Read from the deposit
- `analysis.tdf` GlobalMetadata: timsTOF Pro (serial 1854399.127), acquired 2021-12-18T17:00:05+08:00, method `LQ.m`,
  sample `BD093LQ_CSDS_con_1`, PASEF MS/MS frames (no DIA window table), 90 min nanoElute gradient.

## Disagreements between sources (for whoever fixes the deposit)
- Instrument: raw header timsTOF Pro; paper Q Exactive; PRIDE field "autoflex".
- Quantification: the paper says label-free and the sample id carries `LQ`; PRIDE lists TMT labeling, affinity
  enrichment and a TMT6plex modification.

## Not read
Supplementary material and the search index files: they cannot supply the missing runs.

## What would unblock it
The submitters upload every run as a `.d` archive (all 12 label-free runs, and the PRM runs), with the group of each.
If a one-row SDRF for the single run is wanted, naming the folder from `SampleInfo.xml`, that is a curator decision.
