# PXD039572 - SLC38A10 knockout mouse whole brain (label-free)

Status: BLOCKED (no sourced raw-file-to-genotype assignment)

Neuro relevance: yes (mouse brain).

## What is known
- Paper (PMC10138244, doi 10.3390/genes14040835): 7-week-old male C57BL/6J-background mice, 5 SLC38A10 KO and 5 WT, whole brain.
- Table S2 of the supplement names the samples KO1-KO5 and WT1-WT5 with protein concentration and number of identified proteins, but no file names.
- 10 raw files MS-16-043-1 .. -10.

## Sources exhausted
- PRIDE record and file list; paper full text; both supplementary PDFs.
- First 3 MB of every raw file: the sample row holds only path, instrument method, plate wells (files 1-5: D6-H6; files 6-10: A7-E7); no sample name or genotype.
- One deposited .msf (MS-16-043-1): per-file search, workflow name is the file name; no genotype or study factor.

## Why not inferred
Injection order alternates (1, 6, 2, 7, ...), which suggests files 1-5 and 6-10 are the two genotypes, but not which is which.
Matching per-file identification counts to Table S2 would be a reconstruction. Neither is evidence.

## What would unblock
A table from the authors (or PRIDE submitter) giving file MS-16-043-N to KO1..KO5 / WT1..WT5, or the deposited MaxQuant experimental design.

## Notes for a later run
- Raw headers say Q Exactive Plus (not LTQ Orbitrap Elite as in the PRIDE record); acquired 2016-10-29/30.
- msf search: trypsin, 2 missed cleavages, 10 ppm / 0.02 Da, carbamidomethyl C fixed, oxidation M and deamidation NQ variable.
