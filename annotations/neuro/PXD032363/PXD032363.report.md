# PXD032363: BLOCKED

Neuro related (neuronal mitochondria immunocaptured from spinal cord of EAE and control mice; Tai et al.,
Nat Metab 2023, PMC10447243).

## Why
The condition of the 20 chronic-EAE runs is not documented anywhere that was read.

- Acute cohort (11 runs, `aEAE_raw.zip`): mapped. `aEAE_txt.zip/txt/experimentalDesignTemplate.txt` gives
  H_1..H_5 = CON_1..5 and E_1..E_6 = EAE_1..6 (file names with timestamp suffixes as listed there).
- Chronic cohort (20 runs, `cEAE_raw.zip`): run names are animal IDs 0710-2, 0710-3, 1100-5, 1100-6, 1209-4,
  2009-6, 2009-7, 2012-1, 2012-2, 2012-3, each with a second injection (`_2020050...` suffix). The MaxQuant
  design, mqpar.xml and summary.txt name only these IDs. The paper's supplementary chronic sheet has columns
  lfqctrl1..5 and lfqeae1..4 (9 samples against 10 IDs) with no ID. No supplementary workbook or the
  supplementary PDF mentions the IDs, and three chronic raw-file headers carry no condition.

Matching the supplement's LFQ values against `proteinGroups.txt` could recover the map, but that is a
reconstruction, which the campaign brief does not accept as evidence. It was not run.

## To unblock
From the authors: the group (CFA/healthy control or EAE) of each of the 10 chronic animal IDs, and which
animal was left out of the 5 + 4 analysis. Or a campaign decision that exact value matching against the authors'
table is acceptable.

## Ready once unblocked
Q Exactive HF (raw headers), HCD 26 NCE, MS1 120k / MS2 15k; LysC then trypsin; MaxQuant 1.6.3.3 (acute) and
1.6.10.43 (chronic): Carbamidomethyl C fixed, Oxidation M and protein N-term Acetyl variable, main search
precursor 4.5 ppm in mqpar.xml (paper says 7 ppm), fragment 20 ppm; label-free DDA; one fraction; sample
sub-fraction is immunocaptured neuronal mitochondria.
