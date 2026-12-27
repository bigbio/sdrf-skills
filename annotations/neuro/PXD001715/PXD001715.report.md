# PXD001715: BLOCKED

Study: RdCVF signalling through basigin-1 and GLUT1 for cone survival (retinitis pigmentosa); chicken (Gallus gallus) material (Ait-Ali et al., Cell 2015, PMID 25957687). On topic (retina).
Deposit: 27 Bruker .d.zip files, one Mascot .dat/.mgf per file. No SDRF was built.

## Why blocked
No source states which biological sample each file is (bait or control, which lane or preparation).

Sources read:
- PRIDE record and file list.
- Cell supplement mmc2.pdf (extended results, supplemental methods, Table S1) and mmc1.pdf. The main text is not retrievable (cell.com 403; the Elsevier API returns metadata only; HAL hal-01194945 has no file).
- Mascot .dat headers of all 27 searches (file name, search settings; no sample names).
- SampleInfo.xml of all 27 .d archives: eight N022xx runs are commented "45-55 dilue 25x A-D" and "55-70 dilue 25x E-H"; nineteen X223xx runs "Najate 40-60 kDa_19" to "_37". These are gel regions and slice numbers, not samples or conditions.

The paper's supplement describes a far-western gel-slice experiment on an ion trap and an anti-basigin versus IgG co-immunoprecipitation from E18 retina membranes digested in solution and run on a maXis. It names both PXD001384 and PXD001715 without assigning them. The deposit says 1D SDS-PAGE with in-gel digestion on maXis and impact, which matches neither description fully. So the sample type, developmental stage and condition of these runs are not established.

## What would unblock
From the authors (T. Leveillard, Institut de la Vision; C. Schaeffer-Reiss or F. Delalande, LSMBO Strasbourg): for each X22355-X22373 and N02206-N02213 run, the sample (tissue or cells and stage), antibody or control, gel lane and slice.

## Notes for a later annotation
Mascot (all 27): trypsin; precursor 25 ppm, fragment 0.07 Da; variable Acetyl (protein N-term), Carbamidomethyl (C), Oxidation (M); no fixed modification; database GallusNCBi_DCpNC_FD.
