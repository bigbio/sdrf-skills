# PXD034341: BLOCKED (no TMT channel-to-sample map)

Human iPSC-derived neural precursors and neurons, IMP1 siRNA knockdown, TMT10plex, two sets (set01, set02) of 12 high-pH fractions each, Orbitrap Fusion Lumos. Neuro-related. No SDRF, evidence manifest or provenance record was written.

Paper: Klein et al. 2024, Nat. Commun. 15:4819, doi:10.1038/s41467-024-49139-7 (PMC11156911).

## Why blocked

No source says which TMT channel in either set holds which iPSC line, cell stage (NPC or neuron) or siRNA (control or IMP1), or which set is which experiment.

## Sources checked

- PRIDE record and protocols: reagent and search settings only.
- `*_set01.pdStudy` and `*_set02.pdStudy`: sample names are generic (`..._set01_ - [126]`), no factors.
- `*_Proteins.txt`, both sets: columns are `F1: 126, Sample` and so on.
- Paper full text: n = 3 iPSC lines for neurons and n = 2 for NPCs, control and knockdown. No channel table.
- Supplementary Information, peer review file, reporting summary and the source data workbook (all sheets listed; MS sheets inspected): per-group summaries (ratios, z-scores, ED5f per-replicate values without channel names).
- Not read: the .msf and .pdResult files (about 10 GB each). Their study information is expected to match the pdStudy files, which was not verified.

Matching the ED5f values to reporter columns would be a reconstruction, which the campaign does not accept, and it would not cover the knockdown arms.

## What would unblock

The TMT labelling layout for both sets from the authors or the proteomics facility (channel, iPSC line, NPC or neuron, siCTRL or siIMP1).
