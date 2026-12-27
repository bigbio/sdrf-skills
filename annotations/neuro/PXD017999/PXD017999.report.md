# PXD017999 - E6AP / UBE3A cross-linking with activators and HPV16 E6

Status: BLOCKED (no SDRF written). Neuro relevance: Angelman syndrome variants of UBE3A.

## What is established
- 336 Orbitrap Fusion runs. The raw header of each run carries a sample name, E6AP_<Wt|F583S|E584Q>_..<letter><replicate>_<SEC wells>; see `work/run_sample_names.tsv` (334 runs parse; two headers hold free-text notes instead: F1909 run 265 and F1910 run 063).
- Protein variant: Wt = letters A-D, F583S = E-H, E584Q = I-L. Replicates 1-3, four SEC fractions, injected twice.
- Letters D, H and L are the samples with HPV16 E6: their run numbers are the ones listed in the deposited tables S9, S10 and S11.

## What is missing
Which of the other three letters per variant (A/B/C, E/F/G, I/J/K) is the untreated (DMSO) sample, OF232 and alloxazine. The deposited quantitative tables (S1-S6, S12-S14) name no runs, the raw headers name no compound, and the paper (Cell Chem Biol 2020, doi 10.1016/j.chembiol.2020.08.017) is not open access to automated download (Unpaywall points to the publisher PDF, which returned HTTP 403; no other route was tried). The PRIDE record cites a different, later paper (10.1039/D6CB00256K).

## What would unblock it
One line from the submitters (F. Stengel group): the treatment for letters A, B, C (and E-G, I-K). Access to the paper's methods or supplement might also resolve it. The SDRF can then be generated from `work/run_sample_names.tsv`.
