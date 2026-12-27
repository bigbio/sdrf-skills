# PXD026563: BLOCKED (no channel-to-sample map)

Neuro-related: yes (rat prefrontal cortex, prenatal stress). Not found in datasets/, sandbox/, open PRs or claims of others; raw names F1-F6/BSA/QC are generic and only match unrelated IPX datasets.

## What is known
- One TMT6plex set (MaxQuant 1.5.5.1 reporter channels 0-5, one experiment P20191001633), 6 fractions F1.raw-F6.raw (txt/summary.txt). BSA1/2 and QC1/2 are not study samples.
- 3 PS-S and 3 control male offspring, PFC (abstract, PRIDE protocol "n = 3").
- Fe-NTA phosphopeptide enrichment; Q Exactive (PRIDE; raw headers not read).
- Search (deposited parameters/summary, supplement Table S1): trypsin/P, 2 missed cleavages; fixed Carbamidomethyl (C), TMT6plex (K, N-term, from Table S1); variable Oxidation (M), Acetyl (Protein N-term), Phospho (STY); FTMS MS/MS 20 ppm.

## Why blocked
No source says which TMT channel carries which rat or group.

## Sources exhausted
- PRIDE record and file list.
- Publication: abstract only (Dev Neurosci, 10.1159/000525801; no open full text in Europe PMC).
- Karger supplement (figshare 10.6084/m9.figshare.20308359): Table S1 (search parameters), motif tables; no sample or channel table.
- Deposited txt.rar (summary.txt, parameters.txt, proteinGroups.txt headers): channels numbered 0-5 only.
- `sdrf-tools channel-evidence` bundle (paper abstract and record only). Its bundle holds no channel statement.

## What would unblock
The channel assignment (126-131 to PS-S/control animals) from the authors or the closed full text.
