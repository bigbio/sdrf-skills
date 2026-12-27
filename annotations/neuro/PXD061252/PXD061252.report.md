# PXD061252: Shank2-KO mouse total proteome, Slc6a20a ASO (TMT16)

Status: BLOCKED (no SDRF written)

## Why
No source gives the TMTpro 16-plex channel-to-mouse map (genotype, treatment, animal) for the 24 fractions (BRI_E-02..._TMT16_S1-FN1 to FN24).

Checked:
- PRIDE record and file list: only 24 raw files, a FASTA and combined.prot.xml.
- combined.prot.xml: only its first 60 kB (header: source pep.xml list of Set1); no channel names there. The other 195 MB were not read.
- Paper (Roh et al. 2026, PMC13392139) and supplementary information PDF (MOESM1): no channel table. Supplement MOESM3 (statistics) and MOESM4-10 (differential results; spot-checked) show no channel columns; MOESM2, 11 and 12 (PDF) and 13 (figure source data) were not read in full.
- File listings of the sibling accessions PXD061254, 061255, 061258 and 061261 (other datasets of the study; their files were not opened and their community SDRFs are not evidence).

Also for a future annotator: the PRIDE protocol says whole brain, the paper says frontal cortex; the paper's n per group (4) does not by itself fix which groups fill the 16 channels.

## What would unblock it
The channel-to-sample table of this plex from the authors (TMT channel, genotype, ASO or vehicle, animal ID), or a deposited quantification file with sample-named reporter columns for this dataset.
