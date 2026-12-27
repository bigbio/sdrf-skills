# PXD009876: BLOCKED (no animal-to-condition map)

No SDRF was written.

## Dataset

- Rat dorsal hippocampal formation after conditioned lick suppression (neuro). Waters Synapt G2, HDMSE, label-free.
- 42 zipped Waters `.raw` folders: 14 animals x 3 injections, plus PLGS peptide/protein CSVs and MGF files.
- Publication: Gaiardo et al. 2023, Behavioral Neuroscience, doi 10.1037/bne0000563 (PMID 37410434).

## What is known

- The `_HEADER.TXT` of every raw archive (read by byte range, copies in `evidence/headers/`) gives
  `Sample Description: Renan_Suzete_Hipocampo_<code>_Run<n>`: codes 1.12-1.15 (files 112-115), 6.15-6.18
  (615-618), 8.11-8.16 (811-816). The file-to-animal and replicate map is therefore sourced.
- PRIDE: conditioning protocol of 8 or 46 days, retention test 2 or 40 days after conditioning, dHF taken 24 h later.
- Acquisition dates 21-26 Jan 2017; method `HDMSE_25-55_1p0_50-2000mz_105min` (the method name differs from the
  19-45 eV ramp in the PRIDE protocol).

## Defect in the deposit

`20170120_Renan_Hipocampo113_003.raw.zip` has the same size (5874157417) and PRIDE checksum
(`4d6384c3897de1d11c70046f937da288abfb2dd8`) as `..._114_001.raw.zip`, and its header reads
`Acquired Name: ..._114_001`, sample `1.14_Run1`. The raw data of the third injection of animal 1.13 are not in the
deposit (its MGF differs from that of 114_001).

## Why blocked

- No readable source states which group codes 1, 6 and 8 are (conditioned or control, recent or remote memory).
  Reading them from the code order or from results would be inference.
- The record speaks of six biological replicates per group; the deposit holds 4, 4 and 6 animals.
- An SDRF without the groups would hide the study's only comparison.

## Sources tried

- PRIDE record and file list; publication abstract only (Europe PMC: no open full text, unpaywall: no open copy;
  Europe PMC author search: no preprint of this study).
- Raw-folder headers of all 42 archives, one `_extern.inf`, the head of one protein CSV and one MGF: no group names.

## What would unblock it

The Methods of the paper (or the authors, S. M. Cerutti lab) stating what groups 1, 6 and 8 are and which animals
belong to them, and a corrected upload of `..._113_003.raw.zip`.
