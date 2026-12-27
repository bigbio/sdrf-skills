# PXD051485 - BLOCKED (no TMTpro channel-to-sample map)

Neuro-related: yes (mouse EGFRvIII;Cdkn2a-/- astrocytes with PTEN mutants, gliomagenesis). Jun et al. 2024, iScience (PMC11629276).
Not found in sdrf-annotated-datasets (main, open PRs, claims; raw names grepped in origin/main).

## What is known
- TMTpro, IMAC phosphopeptide enrichment and basic-pH reversed-phase fractionation; mouse database search (Comet).
- `KeyFor_ProteinAndPhos_ABC.xlsx` (evidence/supp/) gives set (A, B, C), protein or phos, and fraction or shot for the `xb*` RAW files. It has no channel or sample column. It lists xb11484 and xb11485 (set C fractions 11, 12) as phos although their search files are named `_pro`.
- The 50 `ea*` RAW files are not in the key; only their mzIdentML names suggest phospho (`_Al_Pho`) or protein (`_Al_mou_pro_fin`).

## What is missing
Which TMTpro channel carries which genotype, treatment (AdCre, +DOX, untreated) and replicate, for every set.

## Sources checked
- PRIDE record and file list; the key spreadsheet (one sheet, four columns).
- Paper full text; Figures 4 and 6 images (volcano and kinase plots, no channel labels); supplement mmc1.pdf as extracted text (its figures were not inspected visually).
- The first 20 kB of one mzIdentML per file group (no sample information there; the rest of the files was not read).
- No code or data repository beyond PRIDE was found in the paper's resource table.

## What would unblock
The authors' TMTpro channel table for sets A, B, C and for the `ea*` experiment (and the set of each `ea*` file).
