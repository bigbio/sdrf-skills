# PXD005785 - status: BLOCKED

Study: APP/PS1 and wild-type mouse hippocampus after repeated LPS or PBS injections (neuro-related).
Publication: PMID 30459560, doi 10.3389/fncel.2018.00397 (PMC6232379). 245 raw files.

## Why blocked
The hippocampus experiment is three iTRAQ 8-plex sets holding 24 individual mice (4 groups, n = 6).
No source says which mouse or group sits in which reporter channel of which set.

## Sources read
- PRIDE record and file list.
- Full text (Europe PMC): design and labelling only.
- Supplement: Data_Sheet_1.docx (methods), Supplementary Tables 1-4 (Table 3 gives group-level fold
  changes only; Table 4 channel headers belong to the CD11b+ 4-plex, not the hippocampus), Supplementary
  Figure 1 (workflow, no channel layout).
- First and last 20 MB of unmod_highpH_1.msf: the reporter method lists tags only (113 ...), no sample or
  group names. It does record the raw files of that search (LUM_* names). The other msf files (about
  4 GB each) were not read.
- No code or data repository is linked in the paper (searched for GitHub, Dryad, supplementary file links).

## What would unblock it
A table from the authors (Larsen/Finsen groups) giving, per iTRAQ set, channel to mouse (genotype,
treatment), and the set of each raw file series (the latter is also recoverable from the msf files).
