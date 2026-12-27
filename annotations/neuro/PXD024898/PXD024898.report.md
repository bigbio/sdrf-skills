# PXD024898: LRRK2-dependent Rab10 Thr73 phosphorylation in neutrophils (PRM)

Status: BLOCKED (no SDRF built)

Topic check: neuro-related (Parkinson's disease, LRRK2 mutation carriers).

Why blocked
- The deposit has 429 files; the neutrophil raw files are named only by acquisition date, site and a running number (RN_<date>_Barcelona_NE_RAB10_PRM_<n>, ..._SAN_NE_...). There are also 24 HeLa standard-curve runs.
- Supplementary Table 2 of the paper (doi 10.1007/s00401-021-02325-z) gives per-donor group, mutation, sex, age and site for donor IDs 1-101, but nothing links a donor ID (or the inhibitor condition / technical replicate) to a raw file number.
- The two Skyline documents (Barcelona, SAN) name replicates after the raw files and carry no annotations.
- Inferring the link from file order or from the measured occupancies would be reconstruction, not evidence.

Sources read: PRIDE record and file list, full paper (PMC8357670), supplementary PDF MOESM1 (downloaded copy was truncated near the end; the donor table was readable), both neutrophil Skyline documents.
Not read: the deposited LOD Skyline document (HeLa standard curve) and the raw files.

What would unblock: the authors' run list mapping each raw file to donor ID, inhibitor treatment and replicate.
