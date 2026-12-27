# PXD016636 - BLOCKED (no TMT channel-to-sample map)

SRPK2 overexpression / knockdown phosphoproteome of mouse primary cortical neurons (Mueller et al., Cell Reports 2022, doi:10.1016/j.celrep.2022.110696). Neuro-related. No SDRF written.

## What is established
- Two TMT10plex sets: (i) 5 U6-GFP control vs 5 SRPK2-GFP; (ii) 5 U6-GFP control vs 5 shSRPK2-GFP (STAR Methods).
- 40 raw files inside `SRPK2.zip` (20 OE) and `shSRPK2.zip` (20 knockdown); MaxQuant `summary.txt` assigns experiments `OE` and `sh` with fractions 1-20.
- Q Exactive Plus, TiSH phosphopeptide enrichment plus one non-phosphopeptide run per set, MaxQuant 1.5.8.3, 4.5 ppm / 20 ppm, fixed Carbamidomethyl; variable Deamidation NQ, Oxidation M, Acetyl protein N-term, Phospho STY.

## Why blocked
No source says which TMT reporter channel holds which sample. Checked: PRIDE record and file list, the three zips (no mqpar.xml or design file), MaxQuant `parameters.txt`, `summary.txt`, `proteinGroups.txt` header (reporters numbered 0-9 only), the article with STAR Methods (university repository copy, https://researchonline.jcu.edu.au/74535/1/74535.pdf), supplements mmc1-mmc4, the Zenodo code record 6350182 (density maps only).

Supplementary Table S1 (mmc2) lists intensities as `C_SRPK2_rep1..5`, `SRPK2_rep1..5`, `C_shSRPK2_rep1..5`, `shSRPK2_rep1..5` but no channels. Matching these numbers to reporter columns, or reading the order of the columns, would be reconstruction, which is not accepted as a channel map.

## Not read
- GitHub `awaardenberg/phosphoProcessR` (analysis package): the request was refused ("GitHub access to this repository is not enabled for this session", HTTP 403); no other route tried.
- Publisher and SDU portal article PDFs: HTTP 403 (the JCU copy was used instead).

## What would unblock
The authors' TMT labelling table (channel per sample for both 10plexes) or the `mqpar.xml` with experiment annotation.
