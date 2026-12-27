# PXD066569: BLOCKED (MCC950 vs METH+MCC950 files cannot be told apart from stated evidence)

Mouse hippocampus, methamphetamine (METH) and the NLRP3 inhibitor MCC950, label-free DDA, 24 Thermo .raw files. Neuro-related. No SDRF, evidence manifest or provenance record was written.

Paper: Smolarz et al. 2026, Cells 15(16):1443, doi:10.3390/cells15161443 (PMC13511100). Design: 2 sexes x 4 groups (Veh, METH, MCC950, METH/MCC950), 3 animals each in the proteomics.

## Why blocked

Run names are `20241024_<n>_<code>` with codes MI, MS, MM, FI, FS, FM. Six MI and six FI files each cover two of the four groups. No source states which file is MCC950 alone and which is METH/MCC950.

## Sources checked

- PRIDE record, file list, paper full text, supplementary PDF and Tables S4-S7.
- The only deposited non-raw file, `20241113_mateusz_tkanki_all_q.txt` (Proteome Discoverer protein table): columns are `F1` to `F24: Sample`, with no file names or groups.
- Thermo headers of files 49_MI, 55_MI and 115_FI (first 400 kB): method, path and instrument only, no sample names. 109_FI yielded no strings from the same read.
- Europe PMC supplementary zip was incomplete; the PMC open-access bucket copy was used.

## A reconstruction that is possible but was not used

The per-animal abundances in Supplementary Tables S4-S7 are numerically identical to columns of the deposited table, giving F-column to group: male F1-3 METH/MCC950, F4-6 MCC950, F13-15 Veh, F16-18 METH; female F7-9 METH/MCC950, F10-12 MCC950, F19-21 Veh, F22-24 METH.

If F1..F24 follow the file number order (49, 50, 51, 55, ... 142), then 49-51 and 109-111 are METH/MCC950, and 55-57 and 115-117 are MCC950. That order agrees with the sex letter of every block and with the S (Veh) and M (METH) codes. It is still an assumption: nothing deposited links an F number to a file name. The campaign brief treats a reconstructed map as no evidence, so it is recorded here only as a question for the authors. (The matching script is `work/match.py`.)

## What would unblock

Confirmation from the submitters of the group of files 49-57 (MI) and 109-117 (FI), or the Proteome Discoverer input-file list linking F1..F24 to raw names. A curator may also decide that the reconstruction above is acceptable.
