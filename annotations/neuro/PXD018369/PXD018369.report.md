# PXD018369 - BLOCKED (no SDRF built)

Dataset: pooled commercial human CSF, MARS depleted, TMT6plex, 24 OFFGEL fractions, timsTOF Pro (PRIDE record; Macron et al. 2020, doi:10.1016/j.dib.2020.105704, PMC7251648).

## Why
The deposit holds no vendor raw signal. Its "RAW" entries are 24 `<uuid>_1.mcf` files of 223 bytes each and their 24 `.mcf_idx` indexes (26 kB). The one `.mcf` inspected contains only a small DataAnalysis header block (no spectra); there is no `analysis.tdf` / `analysis.tdf_bin` or `.d` archive in the file list or the PRIDE FTP directory. The only spectra are peak lists (MGF) and mzIdentML/mzTab, which may not be used in `comment[data file]`. The UUID names also carry no fraction number (the PRIDE README.txt gives no mapping).

## Sources read
PRIDE record and file list, article full text, FTP directory listing and README.txt, one .mcf and one .mcf_idx, the start of the deposited mzid. The large mzid/MGF/mzTab files were not downloaded in full. Article supplementary tables were not read: they are described as protein/peptide and GO lists, and cannot supply raw data.

## To unblock
Submitter deposits the 24 timsTOF `.d` folders (with analysis.tdf and analysis.tdf_bin) and states which is which OFFGEL fraction.
