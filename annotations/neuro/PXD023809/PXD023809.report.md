# PXD023809: BLOCKED

Neuro-related (mouse hippocampal synaptosomes; mGluR5 knock-out and CTEP treatment). Not already annotated. No SDRF written.

## Why
The 12 knock-out-study files (20161101_mGluR5_01, _02, _3 to _12.wiff) have no sourced genotype.
- The paper states 6 WT and 6 KO mice and randomized blocks, so file order cannot be used.
- The deposited Spectronaut report (20190411_161930_20161101_Report_P2lib_KO.tsv) has R.Condition "mGluR5" for all 12 runs and R.Replicate 1-12.
- The .wiff sample metadata (read for _01 to _12) holds only the run name; no genotype.
- Supplement Data S1A has columns "Abundance WT1..WT6" and "Abundance KO1..KO6" with no file names. Matching them to runs by value would be reconstruction, which is not accepted as evidence.
- The supplementary figures PDF showed no run-to-genotype line in a text search.

## What is already resolved
The 24 CTEP files are self-describing (20190101_CTEPsyn_{C,2h,24h,48h}_1..6: vehicle, 2 h, 1 d, 2 d; 6 mice each; Data S2A uses Control/2h/1d/2d).

## Unblocks with
A table from the authors giving the genotype (and mouse) of each of the 12 files 20161101_mGluR5_*.
