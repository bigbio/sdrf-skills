# PXD009647: BLOCKED (sample group of the deposited runs unknown; raw files only inside one 80 GB archive)

Ugras et al., EBioMedicine 2018, doi:10.1016/j.ebiom.2018.05.007. Mouse midbrain and striatum after alpha-synuclein fibril injection, wild type (n=4) and Snca-/- (n=3), injected and non-injected sides, against a 13C6-Lys SILAM brain standard. No SDRF was built.

## Why blocked
- The MaxQuant summary.txt (search.tar.gz) names the runs 820A-D, 901A-D and 938A-F, with suffixes S/Si, Srp/Srpi and rp/i (12 or 24 fractions each; phospho searched on the 12-fraction sets). Nothing in the paper, its six supplements, parameters.txt or summary.txt says which of 820, 901 or 938 is wild type or Snca-/-, or injected or non-injected. Replicate counts suggest 938 is Snca-/-, but that is reconstruction, not evidence.
- The only raw deposit is HI820.tar.gz (80 GB). Its file listing was not read. Its name suggests it holds only the 820 runs, which was not verified.

## Sources read
PRIDE record and file list; paper full text; supplements mmc1-mmc6 (PMC open-access bucket; headers and first rows only for the spreadsheets); parameters.txt and summary.txt from search.tar.gz. Not read: evidence.txt, proteinGroups.txt, tables.pdf.

## What would unblock it
A submitter's map of 820, 901 and 938 (and A-F) to genotype and injection side, and the listing of HI820.tar.gz (or individual raw files).

## For a later annotation
MaxQuant 1.5.1.2: fixed carbamidomethyl (C); variable oxidation (M), protein N-term acetyl, and phospho (STY) on the enriched sets; Trypsin/P; heavy Lys6; 20 ppm FTMS, 0.5 Da ITMS.
