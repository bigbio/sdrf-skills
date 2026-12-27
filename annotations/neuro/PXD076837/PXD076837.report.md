# PXD076837: BLOCKED

Study: tau phosphorylation in hippocampal engram cells (human 2N4R tau wild type, tau T205A or eGFP expressed by AAV in Tau-/- mice, anti-HA immunoprecipitation, TiO2 enrichment). Neuro-related. Paper: PMC13376520 (doi:10.1038/s41467-026-73207-9).

Not already annotated (annotated.sh printed nothing; no raw file name found in sdrf-annotated-datasets origin/main).

## Why blocked

The deposit has 10 Orbitrap Exploris 480 RAW files (AP310125_AI_1, 2, 4, 5, 6, 7, 12, 13, 14, 15) for 4 tauWT, 4 tauT205A and 2 eGFP mice. No source says which file is which mouse or group.

Sources checked:
- PRIDE record and file list: file names carry only a running number.
- Paper full text (PMC13376520).
- Supplementary files 1-11 (PMC open-access bucket). Supplementary Data 2a/2b list phosphopeptides per "Animal ID" within tauWT and tauT205A, without any file name.
- Deposited Mascot result files F015667-F015695 (headers of those that were read): they name the RAW file only, no sample or group.
- RAW file headers (first 60 kB of all 10): sample vial positions B:A1-A7 and B:B3-B6, no sample ID or group.

The only route seen is to match peptide rows of Supplementary Data 2 to spectra in the Mascot files. That is reconstruction from results, which the campaign rules do not accept, and it would leave the two eGFP files to assignment by elimination. It was not attempted.

## What would unblock it

A file-to-animal (group) table from the submitters, for example the MS facility sample submission sheet for job AP310125.

## Notes for a later annotation

PRIDE lists the instrument as 4800 Plus MALDI TOF/TOF; the RAW headers and the paper say Orbitrap Exploris 480 (FAIMS). Acquired 2025-02-14 to 2025-02-16. Related dataset of the same paper: PXD076789.
