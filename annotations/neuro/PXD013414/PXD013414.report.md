# PXD013414 - BLOCKED (no channel-to-sample map)

Neuro relevant: yes (ATR deletion in mouse forebrain neurons; hippocampus proteome). Paper: Kirtay et al. 2021, Nat Commun, PMC8249387.

Deposit: 16 high-pH fractions of one TMT10plex (180821_Murat_EKS_TMT10_16frHpH_fr1..16.raw). No accession or raw file name was found already annotated.

Why blocked: no source says which TMT channel is which mouse or genotype.
- PRIDE protocol says 5 WT and 5 KO samples (4 of 5 replicates used in analysis); the paper says 4 mice per genotype. The two also disagree on which replicates were used, and neither gives channels.
- Paper methods, supplementary information (MOESM1), reporting summary (MOESM7), MOESM8, peer review file (MOESM9) and the Source Data workbook (MOESM10, string search) give no channel map.
- The deposited PSM table only names the ratios "(127_N..131, Sample) / (126, Control)": every non-reference channel is the generic "Sample", so it assigns no genotype beyond the reference label.
- The Mascot .dat header read (F022459.dat, first 30 kB) holds the TMT10plex method but no sample names. The last 16 MB of the 5 GB .msf showed no study factor or sample names; the whole .msf was not read.
- Inferring WT/KO from reporter ratios is not allowed.

What would unblock: the authors' TMT channel-to-mouse table (genotype and mouse ID for 126-131), e.g. from the submitting lab.

Search settings seen (Mascot header): trypsin, carbamidomethyl (C) fixed, oxidation (M) and protein N-term acetyl variable, 10 ppm / 0.5 Da, TMT10plex quantitation.
