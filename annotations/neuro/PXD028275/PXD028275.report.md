# PXD028275: BLOCKED (no TMT channel-to-sample map)

Neuro-related: yes (infant rhesus iron deficiency; CSF and serum, synaptogenesis). Not found in datasets/, sandbox/, open PRs or claims of others; raw names not in origin/main.

## What is known
- TMT10 (acquisition method name "TMT_10plex_MS2" in the 2018 raw header). Six run series: 17125/17126/17127 (TMT1-3, December 2018) and 17561/17562/17563 (TMT1-3, December 2019), high-pH concatenated fractions. 98 entries in the files listed as RAW.
- Proteomics on 6 ID and 6 matched IS infants, CSF and serum, at 4 and 6 months (paper); 19 infants overall, hematology table gives sex per infant ID.
- Orbitrap Fusion, DDA, HCD 35 (paper); Mascot/Scaffold search against UniProt Macaca mulatta plus cRAP.

## Why blocked
No source assigns TMT channels to infants, ages or fluids, nor states which run series is CSF and which serum.

## Sources exhausted
- PRIDE record and file list.
- Publication (PMC9054343, read from the PMC web page).
- Zenodo 10.5281/zenodo.6334874 supplement: supplemental methods, hematology table, four omics tables (group fold changes only), IPA reports.
- One Scaffold mzIdentML (17125 set; partial read): its sample entry is the run name only.
- Raw headers (three files): method names and paths, no sample identifiers.
Not read: the other five mzid files and the MGF files (same export, no expected sample map).

## What would unblock
The core facility's labelling sheet (channel, infant, age, fluid for each of the six sets).
