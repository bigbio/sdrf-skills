# PXD015880: PARK2-mutated skin fibroblasts, total and mitochondrial proteome

Status: BLOCKED (no source maps the file sample codes to subjects or groups). No SDRF was written.

## What is known

- 48 Waters Synapt G2-Si HDMSe archives (`.raw.zip`), acquisition dates from the raw `_HEADER.TXT` files.
- 30 `LP_TOT_S{1,3,4,5,6,7,8,9,10,11}roma_181218_{A,B,C}`: 10 sample codes x 3 (December 2018).
- 18 `IC_FibroParkS{1,4,5,7,8,10}_...`: 6 sample codes x 3 (October/November 2017). The deposited Progenesis search of these files is named `LP_MitoPark2`, so they are the mitochondrial runs.
- Paper (Zilocchi et al. 2020, PMC7300190): five PARK2 patients P1-P5 and five controls C1-C5, with age at biopsy and mutations per subject (main Table 1).

## What is missing

- No source links the codes S1-S11 to P1-P5 or C1-C5, or even to patient versus control.
- The paper says five plus five for both fractions, but the deposit holds mitochondrial files for only six codes. Which subjects these are is not stated.

## Sources checked

PRIDE record and file list; full paper text and its JATS XML; Data_Sheet_1.PDF and supplementary tables 1-7 (ratios and lists only); deposited mitochondrial mzIdentML (no sample groups); the header of both PRIDE mzTab exports (identification only, no study variables); Waters `_HEADER.TXT` of 46 of the 48 archives (sample description empty or a dilution note; no subject or group). The header of `IC_FibroParkS4_30102017_A` and `IC_FibroParkS5_30102017_E` could not be read from the zip listing. The total-fraction mzIdentML was not scanned.

## What would unblock it

A table from the authors (Alberio group) giving, for each code S1-S11, the subject (P1-P5, C1-C5), and saying which subjects the six mitochondrial codes are.
