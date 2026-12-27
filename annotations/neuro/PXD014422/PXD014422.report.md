# PXD014422 (PC12 cells treated with clozapine, haloperidol, risperidone; iTRAQ 8-plex)

Status: BLOCKED (no SDRF written)

## Why
- Supplement Table S1 (PMC8254727, MOESM1 docx) gives channel-to-sample contents of four sets labelled "IEF Strip 1" to "IEF Strip 4".
- The raw files are in four groups, P3, P4, P5 and P6 (method and data paths in the raw headers: iTRAQ_Ula_pasek3 to pasek6; "pasek" is Polish for strip).
- No source states which of P3-P6 is Strip 1-4. Assigning them in order would be an assumption.
- Table S1 also lists CON24b more than once (channel 119 of two sets and channel 114 of a third), and CLO24b and CLO24c twice, so some cells may be wrong.

## Sources read
PRIDE record and file list (262 raw files only, no search output), article full text, MOESM1 docx (Table S1), MOESM2 xlsx, raw headers of one file per group.

## What would unblock it
The authors (U. Jankowska) stating which P group is which IEF strip, and confirming the duplicated entries of Table S1; or a deposited Mascot or Proteome Discoverer result file with per-set sample names.

## Other facts for a later run
16-34 IEF fractions per set with two technical replicates each (the "a" files); Q Exactive; Mascot: iTRAQ8plex K and N-term and carbamidomethyl C fixed, Oxidation M and Deamidated NQ variable, 10 ppm and 20 mmu.
