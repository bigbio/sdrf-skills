# PXD044093 - BLOCKED (no TMT channel-to-sample map)

SORL1 regulates APOE and CLU levels in human neurons (Lee et al., Cell Rep 2023, PMID 37611586, PMC10568487). Neuro-related. No SDRF built.

Established facts:
- 480 RAW files `typ_b{1,2,3,4,6}_{01..96}.raw`: 5 TMTpro 16-plex batches x 96 high-pH fractions = 80 channels.
  Orbitrap Eclipse, FAIMS (paper methods and the deposited `*_InputFiles.txt`).
- Nothing gives the biological sample in any (batch, channel).

Sources read:
- PRIDE record and file list.
- Article full text and supplements 1-8 (PMC open-access bucket). Supplemental Table S1-D lists sample columns HLp61-HLp74 (WT / SORL1 KO
  across iN, iA, iMGL) without batch or channel. S5 holds only correlation coefficients.
- Zenodo 10.5281/zenodo.8183364 (R helper package): file list only; it holds code and documentation, no sample sheet by file name.
- Deposited `typ_5batch_12346_multiconcensus_PeptideGroups.txt` header: abundance columns are `F1..F5: <channel>, Sample` only (no study factors).
  `InputFiles.txt` lists run files only. The 72 GB `.pdResult` was not opened. `Proteins.txt` header could not be fetched.

Not used, by design: matching deposited abundances to the supplementary matrices or donor genotypes would be reconstruction, not evidence.
The AMP-AD Knowledge Portal cited by the paper is outside the "PRIDE and publication only" scope (and needs registration).

Would unblock: the authors' TMT sample sheet (batch, TMTpro channel, cell line or donor, cell type, genotype, differentiation round, pool
channels), from the lead contact (T. Young-Pearse) or the AMP-AD/Synapse proteomics metadata.
