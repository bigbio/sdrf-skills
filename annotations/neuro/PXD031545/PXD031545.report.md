# PXD031545: BLOCKED (no complete TMT channel-to-sample map)

No SDRF was written.

## Dataset

- PRIDE: "Whole proteome profiling of WT, N40K-Tg, 5xFAD, dTg mice (second batch)"; mouse brain; Q Exactive HF;
  80 RAW files `FAD_b3_f01..f80` plus 80 pepXML; one multiplexed set. Neuro-related (Alzheimer's disease models).
- The pepXML (`FAD_b3_f01.1.pepXML`, first 6 kB) shows a JUMP search with TMTpro (+304.20715 on K and N-term,
  fixed), carbamidomethyl C (fixed), Met oxidation (variable). PRIDE states "18 different TMT tags".
- PRIDE links no publication. Related papers: Chen et al. 2022, Nature Aging, doi 10.1038/s43587-022-00290-0
  (PMC9833817, lists PXD031545 under mouse brain); Nat Commun 2025, doi 10.1038/s41467-025-56853-3 (PMC11814087).

## Why blocked

- Nat Commun Supplementary Data 2 gives channels for only part of the samples, under batch B2: WT3 127N, WT4 127C,
  WT5 128N, BiG4 (dTg4) 130C, BiG5 (dTg5) 131N. No N40K-Tg or 5xFAD sample of this study is listed with a channel.
- The same table also assigns PXD031545 to a batch B4 of nine 12-month-old WT and 5xFAD mice on channels 127N-131N.
  Those overlap the B2 channels, so both cannot be in one plex, while the deposit holds only one set of 80 fractions.
  The table is therefore inconsistent for this accession.
- Nature Aging states 6-month-old mice, 5 per genotype (4 for 5xFAD), but gives no channel table in the text.
- The PRIDE deposit holds only RAW and pepXML files: no design or sample sheet.
- A channel map from reporter intensities would be an inference and was not attempted.

## Sources tried

- PRIDE record and file list (`evidence/pride.json`, `evidence/files.json`); PXD023395 (first batch) record and file list.
- Nat Commun full text and Supplementary Data (PMC open-access bucket; the 46 MB workbook was deleted after reading,
  sheets 1 and 2 are in `evidence/supp/ncomms_data1_2.tsv`).
- Nature Aging author manuscript text (`evidence/PMC9833817.txt`).
- Nature Aging Supplementary Tables 1-23: NOT read. PMC serves them behind a proof-of-work bot check (not bypassed),
  Europe PMC answers "not open access" (supplementaryFiles) and 403, nature.com and static-content.springer.com
  answered 503, the PMC bucket holds no supplements.
- Europe PMC preprint search: no preprint found.

## What would unblock it

The TMTpro channel-to-mouse table of the second batch (all channels, with genotype, sex and age), from
Supplementary Tables 1-23 of the Nature Aging paper (`NIHMS1854328-supplement-Supplementary_Tables_1-23.xlsx`,
if it holds channels) or from the submitters (Junmin Peng lab), together with a resolution of the B2/B4 entries.
