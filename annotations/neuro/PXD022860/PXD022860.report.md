# PXD022860: BLOCKED (no TMT channel-to-sample map)

Study: whole-brain proteome of Ndufs4-/- mice (untreated KO, doxycycline-treated DOX) and WT controls at P55
(Perry et al., Nat Metab 2021, PMID 33462515, doi 10.1038/s42255-020-00334-y). Neuro-related.
Not found in sdrf-annotated-datasets (datasets/, sandbox/, open PRs; raw names JM1611-JM1622 on origin/main).

## Deposit
12 Orbitrap Fusion Lumos RAW files, JM1611.raw to JM1622.raw, plus 12 mzIdentML. Raw headers of JM1611 and JM1622
name them mj_pp_liz_brain_f1 and f12, so this is one TMTpro set in 12 pooled basic-pH fractions.
11 samples per the paper: WT1-3, KO1-3, DOX1-5.

## Why blocked
No source states which TMTpro channel carries which of the 11 samples, or which of the 16 channels are unused.

Sources read:
- PRIDE record and file list.
- Paper full text (Europe PMC).
- Supplement NIHMS1654349 Supp_Tab1-8.xlsx (PMC open-access bucket). Table 5 has columns WT1-3, KO1-3, DOX1-5 in that
  order but no reporter channel names. Column order is not evidence of channel assignment.
- Text headers of two RAW files (run name, method, LC gradient; no sample-to-channel text).
- The first 300 kB of one mzIdentML (no channel or sample names found). The other mzIdentML files were not read.
- No code or data repository with a design file is linked (data availability names PRIDE and PubChem, a chemical screen).

## What would unblock it
The submitter's TMTpro channel assignment (126-134N) for WT1-3, KO1-3 and DOX1-5 (Puigserver / Gygi labs).

## Notes for a later annotation
- PRIDE lists disease "type 2 diabetes mellitus" and a TMT6plex modification; both contradict the paper
  (Ndufs4-/- Leigh syndrome model; TMTpro 16-plex).
- Deposited protocol: LysC then trypsin, iodoacetamide, TMTpro static on K and N-term, Met oxidation variable, 20 ppm.
