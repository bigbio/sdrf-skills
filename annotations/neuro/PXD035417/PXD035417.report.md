# PXD035417 - BLOCKED (channel map incomplete and contradicted)

IMP-2373 DUB activity-probe chemoproteomics, Conole et al. 2023, Angew Chem (DOI 10.1002/anie.202311190). Kept as neuro-related only because U87-MG glioblastoma is one of four cell lines (PRIDE lists brain cancer).
Not found in sdrf-annotated-datasets (main, open PRs, claims; 147 raw names grepped in origin/main).

## What the deposit gives
The deposited sheet `230905_Metadata_summary.xlsx` (evidence/supp/) lists, for seven experiments, cell line, probe, concentration, TMT channel and raw-file stem. It is a real source, but it fails in the places below.

## Blockers
1. **Experiments 4 and 5 (48 files, P493-6, `FC-AP*` and `FC_WP*`): two channels per set have no description.** The sheet lists channels 126-129 (four conditions). The deposited MaxQuant proteinGroups of both experiments have six reporter channels, and channels 5 and 6 carry signal comparable to the others (whole proteome, summed corrected intensity, set 1: 3.4, 3.1, 3.5, 1.2, 2.9, 3.0 x 10^9). Two samples per set are therefore unknown. The sheet's concentration column also reads 0, 0, 25, 25 for DMSO, probe, DMSO, probe, while the paper states 25 uM probe against DMSO.
2. **Experiment 2, U2OS (8 files, `DC-DUB13-U2OS-*`): the sheet lists seven channels, the deposited search has eight**, and the second reporter is nearly empty. This suggests the channel positions differ from the sheet for this arm. It was not used to re-map anything.
3. **Experiment 1 (32 files): which of `DC_DUB4_*` and `DC-DUB5-*` is U2OS and which U87-MG is contradicted.** The sheet says DC_DUB4 = U2OS and DC-DUB5 = U87-MG. The search outputs are named `..._DUB4_U87MG_...` (with experiments DUB4-01-11/12-22) and `..._DUB5_U2OS_...` (DUB5-01-11/12-22). A search for Y-chromosome-only peptides (U-87MG ATCC is male, U2OS female) found none, so it does not settle this.
4. Smaller: the experiment 1 sheet gives 128N twice per set where 129N is missing (an apparent typo).

## Verified from raw headers (for whoever completes this)
- DUB4 and the enantiomer runs (`DC_DUB4_*`, `2021_10_*`): Q Exactive HF, Top20, NCE 37, isolation 0.7 m/z. All other runs: Q Exactive, Top10, NCE 31, isolation 1.6 m/z. (One file, DC_DUB4_12_22_F7, could not be read.)
- Acquisition dates run from 2019-08 to 2022-04.
- `DC-DUB3-*` files were recorded as `DC-DUB4-*` on the instrument PC.

## Not obtained
Supporting Information of the article (Wiley 403; bioRxiv 2022.09.28.509970 429). The main text (Imperial Spiral open-access PDF) was read; it names the three screening cell lines and P493-6 but no file or channel map.

## What would unblock
The authors' (or SI) statement of: the samples in TMT 130 and 131 of the FC_AP and FC_WP sets; the channel layout of the DUB13 U2OS set; and which of DUB4 and DUB5 is U87-MG.
