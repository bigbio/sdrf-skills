# PXD028089: BLOCKED (no iTRAQ channel-to-sample map)

No SDRF was built. In scope: Alzheimer's disease post-mortem brain phosphoproteome, plus HMGB1-treated U2OS nuclear extract.

## What is established
- 86 run files (SCIEX TripleTOF 5600 .wiff and .wiff.scan): human temporal pole and occipital pole sets
  (several: h2, h2-2, set1, set3) and U2OS runs. Paper: Tanaka et al., Commun Biol 2021, PMC8505418.
- Five AD and five non-neurological control brains per region.
- The deposited ProteinPilot group file Frac1-6-Human-set3.group (first and last 8 MB read, nibble-swapped XML)
  shows iTRAQ 8plex (peptide labelled), MMTS cysteine alkylation, trypsin, phosphorylation emphasis. PRIDE's
  protocol text does not say this.

## What is missing
No source says which iTRAQ channel (113 to 121) in which set is which patient or control, or which group.
Read: PRIDE record and file list, paper full text, supplement PDFs MOESM1, 2, 3, 5, the data workbook MOESM4, and
the parts of one .group file above (no sample names there). The U2OS channel assignment is not stated either.
The five other .group files (6.8 to 28 GB) were not read.

## To unblock
From the authors: for each set and region, the iTRAQ channel -> sample (diagnosis, case ID) table, and the same for
the U2OS experiment.
