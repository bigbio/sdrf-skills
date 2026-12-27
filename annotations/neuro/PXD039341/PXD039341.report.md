# PXD039341 -- BLOCKED

GALC knockdown (CRISPRi) in human i3N iPSC-derived neurons, plasma membrane profiling (surface biotin capture), TMTpro, 12 high-pH fractions (McKie et al., PNAS 2023, PMC10083573).

## Why no SDRF was written
The channel-to-sample map of the i3N experiment is not stated in any source read.
- SI appendix: nine samples (SCRM, GALC KO1, GALC KO2, biological triplicates), "All sample preparation for PMP-MS was done as described above".
- The only channel order given ("in ascending order of reporter molecular mass") is for the two MO3.13 experiments (GALC-KO: WT, Cas9, KO G1, KO G2, rescue; UGT8-KO: Cas9, KO G1, KO G2). Carrying it over to SCRM/KO1/KO2 would be an inference, and it would not say which channels were used.
- The text does not say which TMT reagent set was used for i3N. The deposited mzid search has a fixed modification of 304.207 Da on K and N-terminus (TMTpro), which fixes the reagent but not the channels.

## Sources read
PRIDE record and file list of PXD039341 (protocols only refer to PXD036727), PRIDE record of PXD036727 (same protocol, MO3.13 only), paper full text, SI appendix PDF (including Figs. S15, S16), Dataset S01 (lipidomics only), the deposited `peptides_1_1_0.mzid.gz` (modifications, software, file names). The Cambridge repository (10.17863/CAM.93310) is described in the paper as holding AF2 models only and was not opened.

## What would unblock it
The authors' channel table for the i3N TMTpro set (file name prefix `JD-Alex_PMP_TMT12`): which TMTpro channel carried each of the SCRM, KO1 and KO2 replicates.

## Known otherwise (for a later run)
12 raw files `JD-Alex_PMP_TMT12_F01-F12.raw` (the F suffix matching the 12 fractions); Homo sapiens, WTC11 CRISPRi-i3N neurons (day 14); enrichment of surface biotinylated glycoproteins; trypsin; search: Carbamidomethyl (C) and TMTpro (K, N-term) fixed, Oxidation (M), Deamidation (NQ), Acetyl (protein N-term) variable; 10 ppm / 0.6 Da (SI Fig. S16, shown for the Figure 1 data); Orbitrap Fusion (paper; not checked against raw headers).
