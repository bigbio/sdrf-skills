# PXD041153: BLOCKED (no TMT channel-to-sample map)

Neuro-related: yes (GluA1 photo-proximity labeling in rat primary neurons). Not found in datasets/, sandbox/, open PRs or claims of others; raw names not in origin/main.

## What is known
- One TMTpro set, 6 reporter channels, experiment AMPAR_PPL: 3 GluA1 antibody and 3 isotype control samples (Figure 1b legend; supplementary tables name AMPAR1-3, CONTROL1-3).
- 8 high-pH fractions (F10, F12, F15, F17, F20, F22, F25, F50 = fractions 1-8), 3 "Split" injections each (txt/summary.txt). 23 RAW files deposited; F25_Split_1 is in summary.txt but not in the deposit.
- Sample is a streptavidin-enriched proximity-labeled fraction; E18 Sprague-Dawley hippocampal neurons (Methods; Results also says cortical, a conflict to record).
- Search (summary.txt, parameters.txt, MaxQuant 1.6.7.0): trypsin/P, 2 missed cleavages; fixed Carbamidomethyl (C); variable Oxidation (M), Acetyl (Protein N-term); FTMS MS/MS 20 ppm. TMTpro (16plex reagent, cat. A52045) per Methods.
- Exploris 480, DDA, FAIMS, HCD NCE 34 (Methods; raw headers not read).

## Why blocked
Neither which TMTpro channels were used nor which channel holds which sample is stated anywhere.
Matching the supplement's row z-scores to MaxQuant "Reporter intensity corrected 1-6" would be reconstruction, which is not accepted as evidence.

## Sources exhausted
- PRIDE record and file list.
- Full text (PMC12710785) and supplements mmc1.pdf, mmc2.xlsx, mmc3.xlsx (publisher CDN; Europe PMC says the article is not open access).
- txt.zip: summary.txt, parameters.txt, proteinGroups.txt header, mzTab metadata (channels numbered only). andromeda.zip listed only. mqpar.xml is not deposited.
- Crossref lists no preprint relation; a Europe PMC preprint search returned nothing.

## What would unblock
The authors' TMTpro labelling table (channel per sample), or the mqpar.xml with named channels.
