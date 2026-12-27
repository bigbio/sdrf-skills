# PXD041699 -- BLOCKED

ATM-knockout human (H9) cortical brain organoids, day 35: total proteome and phosphoproteome with TMTpro 16-plex and 2D LC-MS/MS (Lim et al.; bioRxiv 10.1101/2023.05.04.539457, published as PLoS Biology 2024, 10.1371/journal.pbio.3002760, PMC11398655).

## Why no SDRF was written
No source read says which TMTpro channel carried which organoid sample.
- PRIDE protocol and paper Methods: the samples were labelled with TMTpro 16-plex and mixed; no channel assignment.
- The supplementary tables give sample names (S4 table: WT_2, WT_4, WT_5, WT_6, KO2_1-4, KO3_1-3, KO14_1-3) but no channels. The order of columns in a results table is not a channel map.
- The deposit holds only raw and mzXML files: no design, parameter or result file.
- Sources also disagree on the sample number: PRIDE says 16 samples (4 WT, 12 ATM-KO); the published paper reports 14 (4 WT, 4 KO2, 3 KO3, 3 KO14). Which two channels would be unused or hold other samples is not stated.

## Sources read
PRIDE record and file list, the published full text, S1 Data (xlsx), S3 and S4 tables (xlsx), the text of the supplementary figure PDFs s002-s021 and s024-s029 (no mention of TMT channels), the header of one raw file (`Pengjgrp_100821_blim_F11.raw`: Orbitrap Fusion, method `TMT16_95min...`).

## What would unblock it
The authors' TMTpro channel-to-sample sheet (for both the proteome and the phosphoproteome sets), and which raw files with suffix `_2`, `ptmt_F1_2`, `ptmt_F5_8` etc. are reinjections or combined fractions.

## Known otherwise (for a later run)
Proteome files `Pengjgrp_100821_blim_F*.raw` (80 concatenated fractions, part of them analysed, some with `_2` variants), phosphopeptide files `..._ptmt_F*.raw` (20 fractions plus extra combined ones); LysC then trypsin; iodoacetamide; TMTpro (+304.207 Da, K and N-term) fixed; Oxidation (M) variable; Phospho (STY) variable for the phosphoproteome; 15 ppm fragment tolerance; Orbitrap Fusion, DDA, HCD 36.5 %.
