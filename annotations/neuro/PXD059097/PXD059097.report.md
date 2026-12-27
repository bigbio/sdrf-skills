# PXD059097 annotation report

Status: BLOCKED (no source for the TMT channel to sample map). No SDRF was built.

Neuro-related: copper deficiency in SH-SY5Y neuroblastoma cells (SLC31A1/CTR1 knockout), childhood neurodegeneration.

## What is known
- 389 raw files: vf_celltmt_b1-b4 (four TMT batches, high-pH fractions) and vf_sy5y_tmtimac_b1-b4 (one file per batch).
- The deposited PD tables list 13 channels (126-132C) for batches 1 and 2 and 17 channels (126-134C) for batches 3 and 4 in the whole-cell result.
- Paper (PMC11974963, Mol Biol Cell 2025): SH-SY5Y wild type and CTR1 KO clones (KO3, KO11, KO20), experiments called TMT1 and TMT2, with a GIS pool in the PRIDE protocol.

## Sources checked
- PRIDE record and file list.
- Deposited InputFiles.txt (files, dates, instrument only) and Proteins.txt column headers: every channel is labelled just "Sample".
- Paper full text; supplement s001.pdf (searched for channel terms), s002.xlsx (per-sample normalized values headed WT, CTR1_KO (KO11/KO3/KO20), no channel or batch labels), s003.xlsx (spatial transcriptomics).
- `sdrf-tools channel-evidence` failed (Europe PMC HTTP 500); files were read directly.

The column order in s002.xlsx is not a channel order, and matching its values to the reporter abundances would be an inferred map, which was not done. The paper's two named experiments also do not explain the four deposited batches.

## What would unblock it
A channel table per batch (b1-b4, whole-cell and IMAC): channel to genotype/clone/replicate or GIS, from the authors (Faundez lab, Emory) or the Proteome Discoverer study definition (.pdStudy or .msf with sample names).
