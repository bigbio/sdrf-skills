# PXD061300 annotation report

Status: BLOCKED. No SDRF, evidence manifest or provenance record was written.

## Blocker: no source links the raw files to the 16 samples
- The raw files sit inside tar.gz archives (DIA_Rawdata_1-4, DDA_Rawdata_1-3) and are named by sequencing-facility ID (seen: 21P19340001.raw in DIA_1, 21P19340009.raw in DIA_3; DIA_4 holds 21P19340013.raw).
- The deposited protein summary names samples C57_1-4, CM-Ta_5-8, RCM_9-12, RCM-Ta_13-16, with no file names.
- The paper, its SI appendix, the PRIDE record and the raw headers read (files 0001 and 0009: vial positions and sequence row numbers only, no sample name) give no run table.
- The raw ID suffix 0001-0016 may follow the sample number 1-16. That is a naming guess and no source states it, so it was not used.
- The archives were not fully listed (streaming about 57 GB was too slow and was stopped), so the number of raw files per archive and the DDA file names are not verified.

## What would unblock
Confirmation from the submitters (or a search output listing raw file names per sample) that 21P193400NN is sample NN, plus what the DDA runs contain.

## Established for the next attempt
- Mouse P18 neural retina, n = 4 per group: C57BL/6J; tamoxifen Cx3cr1CreER/+;Tak1fl/+; vehicle rd10;Cx3cr1CreER/+;Tak1fl/+; tamoxifen rd10;Cx3cr1CreER/+;Tak1fl/+. Tamoxifen 75 mg/kg from P11 for 5 days; vehicle corn oil.
- Label-free DIA, 50 windows over 400-1250 m/z, MS1 120k, MS2 30k, 120 min gradient, trypsin; Orbitrap Exploris 480 (also in the raw headers).
- PNAS 2025, doi:10.1073/pnas.2423134122 (PMC12067235). It reports MaxQuant 2.0.1.0 for DIA data, which is unusual.
