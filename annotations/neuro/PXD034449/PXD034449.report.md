# PXD034449 (Hong et al. 2022, Mol Cell Proteomics, doi:10.1016/j.mcpro.2022.100261) - BLOCKED

Neuro-related: yes (beagle brain, 6 regions, 3 stages). No SDRF was built.

## Why
The deposit holds no vendor RAW file. It has two archives:

- `MaxQuant1.6.3.4.rar`: the MaxQuant program.
- `2021-02-06-10plex_merge_Dog_brain.rar` (37.5 GB): a MaxQuant output folder. Its quick-open index lists 3960
  members, covering 37.53 of 37.55 GB of packed data, and none is a `.raw` file.

The RAW files (90, 6 plexes x 15 fractions) are in the companion deposit PXD033420, which already has a folder in
`datasets/` of bigbio/sdrf-annotated-datasets (main). Its files were not read.

## What would unblock it
RAW files added to PXD034449. Otherwise treat it as the search-output companion of PXD033420.

## For reference
- Channel map: supplement `mmc2.xlsx`, sheets `TMT labels` and `Sample info` (6 TMT10 groups, pool in one channel each).
- The deposited `mqpar.xml`/`summary.txt` call the two 3-month plexes `10M1`/`10M2`; the supplement and the
  PXD033420 file names call them `3M1`/`3M2`.
- Europe PMC's and BioStudies' supplement bundle for PMC9304787 returned files of other papers; the publisher
  CDN files (PII S1535947622000690) are the ones of this article.
