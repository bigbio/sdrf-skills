# PXD025830: BLOCKED (no TMT channel-to-mouse map)

No SDRF was built. In scope: whole mouse brain proteome (C57BL/6J, DBA/2J and reciprocal F1 hybrids).

## What is established
- 43 raw files (t01a, t01b, t02 to t42), fractions of one TMT set; paper: Erickson et al., BMC Genomics 2021, PMC8642946.
- Eight samples: B6_1, B6_2, D2_1, D2_2, B6D2F1_1, B6D2F1_2, D2B6F1_1, D2B6F1_2 (two biological replicates per strain).
- The record and paper say 11-plex TMT.

## What is missing
No source states which TMT channel holds which of the eight samples, or what the other three channels held.
Read: PRIDE record and file list, paper full text, Figure 1, supplement MOESM1 (all six sheets; columns are named
by sample only, not by channel) and MOESM2 (supplementary figures), the start of one deposited pepXML.
No parameter or design file is deposited. The column order of Table S1 is not evidence for a channel order.

Also unresolved: the paper speaks of 40 fractions, PRIDE of 42; sex of each mouse is not given per sample.

## To unblock
A channel table (TMT126 to TMT131C -> mouse) from the authors (corresponding author of the BMC Genomics paper).
