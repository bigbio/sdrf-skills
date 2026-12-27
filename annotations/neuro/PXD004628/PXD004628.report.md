# PXD004628: multiplexed ubiquitylome analysis (Rose et al. 2016, Cell Systems)

Status: BLOCKED (no SDRF written)

## Why
All experiments are TMT10-plex, and no source states which TMT channel carries which sample.

## Established: run to experiment (sample name in each raw file header)
| runs | experiment |
|---|---|
| d00265-267, d00269-271 | mitophagy, diGly IP fractions (HeLa Flp-In T-REx; d00269 is labelled "F5_wash_0p5uL_F3") |
| d00275-286 | mitophagy, total protein F1-F12 |
| f05068-073 | HCT116 bortezomib 16 h vs DMSO, 6 fractions |
| f06438-443 | mouse brain vs liver, diGly, 6 fractions |
| f06446-451 | HCT116 bortezomib time course, 6 fractions |
| f06916-927 | mouse brain vs liver 5x5, total protein F1-F12 |

## Missing: channel to sample
Supplementary tables mmc2-mmc6 name the ten samples of each plex in column order (for example Brain.1-5, Liver.1-5; DMSO 16h, BTZ 1h to 16h), but not the reporter channel. Reading the column order as 126 to 131 would be an assumption, so it was not made.

Checked: PRIDE record and files (only raw files and one tgz named d00271_ggTMT_Mito_F4.tgz, not opened), full text, Figures 1-4, supplementary figure PDF mmc1 (text search), headers of supplementary tables mmc2-mmc8, raw headers of all 48 files. Raw method blocks and scans were not read.

## What would unblock it
A channel table (TMT 126 to 131 per sample) for the five plex designs from the authors (Gygi/Harper labs), or confirmation that the supplementary column order is the channel order.

The dataset is neuro-relevant through the mouse brain arm (and PARKIN/PINK1 mitophagy).
