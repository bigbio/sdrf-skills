# PXD079688 - BLOCKED (no mouse-to-genotype assignment)

Mouse RPE cells, megalin (Lrp2) knockout vs wild type, 7 + 7 female mice, DIA (Orbitrap Ascend, FAIMS), 14 runs. On topic as retina-layer tissue (borderline: RPE is not neurons). Not annotated before. No SDRF written.

## Why
Files are named by mouse number (Ditte_408 ... Ditte_997); nothing states which mice are KO.

## Sources checked
- PRIDE record and file list; paper (PMC13875400).
- Supplement: mmc1.pdf, and mmc2.csv (human iPSC-RPE ct/kd data only, not the mouse runs).
- Raw file headers of 13 of 14 files: sample name and vial position only, no genotype (Ditte_864 header not retrieved).
- Spectronaut .sne (first and last 30 MB) lists the run names; no readable condition setup found. It is a Spectronaut project file and may hold the condition assignment.

The mouse number ranges were not used to guess genotype.

## Unblocks
The Spectronaut condition setup (open the .sne, or export it) or an animal list with genotypes.
