# PXD027561: BLOCKED

Study: TMT 6-plex proteomics of L1CAM-captured neuron-derived exosomes from serum (5 normal, 5 MCI, 5 AD; PMID 34512304, PMC8427802). On topic.
Deposit: 75 Thermo RAW files (Q Exactive): 5 sets (`exosome`, `EXOSOME2`..`EXOSOME5`) of 15 fractions. No SDRF was built.

## Why blocked
No source states which subject (or group) is in which TMT channel, nor which set holds which subjects.

Sources read:
- PRIDE record and file list.
- Paper full text: says only that samples from different groups were pooled after TMT 6-plex labelling.
- Supplement: Data_Sheet_1.CSV (protein values under columns Normal_1, MCI_1, AD_1 ... AD_5), Data_Sheet_2.CSV (15 subject IDs with demographics, no channel or set), Data_Sheet_3-5.CSV (clustering, statistics, ELISA cohort), Data_Sheet_1.pdf (figures).
- Deposited EXOSOME2-F.pep.xml (PD 2.1 parameters; reporter ion quantifier without channel names or sample assignment).
- Headers of exosome-F1.raw and EXOSOME2-F1.raw (method file names only).
- `sdrf-tools channel-evidence` gathered the paper, record and supplements; none of them holds a channel map.

The column order Normal_i/MCI_i/AD_i suggests three subjects per set but gives neither channel names nor a link between i, a raw-file set and a Data_Sheet_2 subject. Matching reporter intensities to Data_Sheet_1 would be reconstruction and was not done.

## What would unblock
From the authors (Jianjun Liu / Xifei Yang, Shenzhen CDC): for each of the 5 sets (raw-file prefix) the TMT channel of each subject ID in Data_Sheet_2.

## Notes for a later annotation
Search parameters in the pep.xml: trypsin; precursor 10 ppm, fragment 0.02 Da; fixed Carbamidomethyl (C); variable Oxidation (M), TMT6plex (K and peptide N-term), Acetyl (protein N-term); method HCD NCE 30. Sample material: neuron-derived (L1CAM-captured) serum extracellular vesicles.
