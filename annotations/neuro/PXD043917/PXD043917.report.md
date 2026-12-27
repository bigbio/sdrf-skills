# PXD043917 - BLOCKED (no sourced file-to-sample assignment)

Study: neddylation in Schwann cell myelination (Ayuso-Garcia et al., Sci Adv 2024, 10.1126/sciadv.adm7600, PMC11014456). Neuro-related: yes (peripheral nerve). No SDRF was written.

## What is missing
The deposit has 19 Bruker runs, `191205A_AW_1` to `AW_19` (`.d.rar`), with no genotype, age or experiment in any name. No source assigns a run to control or Nae1 cKO.

## Sources exhausted
- PRIDE record and file list: no sample table; only `.d.rar`, `.mgf` and `peptides_1_1_0.mzid.gz`.
- Full text (Europe PMC): proteomics methods and Fig. 7 legend give group size only.
- Supplementary PDF (PMC cloud `sciadv.adm7600_sm.pdf`): no run list, no proteomics sample table. The only other supplement file is a movie.
- Deposited mzIdentML (PEAKS Studio 10.6): lists the 19 mgf files and the search settings, no sample groups.
- No code or data repository with a design file is named (GEO series hold RNA-seq only).
- Not read: the Bruker metadata inside the 3.5 GB RAR archives.

## Further inconsistencies to resolve with the authors
- Fig. 7 legend: P7 sciatic nerves, n = 5 per genotype. Methods and PRIDE: 15-day-old mice. 5 + 5 does not account for 19 runs.
- PRIDE lists organism as Rattus norvegicus; the paper's proteomics is on mouse sciatic nerves (rat Schwann cells are used elsewhere in the study).

## To unblock
A run list from the authors (AW_1 to AW_19 with organism, genotype or treatment, age, and animal or culture ID).

## Search settings seen (mzIdentML), for later use
PEAKS Studio 10.6; 3 missed cleavages; fixed Carbamidomethyl (C); variable Oxidation (M).
