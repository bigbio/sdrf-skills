# PXD008753: BLOCKED (no iTRAQ channel-to-donor map)

No SDRF was written.

## Dataset

- Human post-mortem sensory cortex, Alzheimer's disease vs control (title and PRIDE record; GRP3 in the file names).
  Neuro-related.
- QSTAR Elite, iTRAQ 8-plex, three 8-plex sets (file names GRP3 SET1, SET2, SET3, plus 17 SET1 re-injections
  `_REP`); 235 `.wiff` files with `.wiff.scan`, one ProteinPilot `.group` (24 GB) and one MGF.
- Publication: Xu et al. 2019, Commun Biol 2:43, doi 10.1038/s42003-018-0254-9 (PMC6361956).

## What is known

- Table 1: 18 donors (case 1-9 AD, 10-18 control) with age, sex, Braak stage, amyloid load, post-mortem delay.
- Methods: each 8-plex held two digests of a reference pool, three AD and three control samples; iTRAQ 8-plex;
  iodoacetamide; trypsin; ProteinPilot 4.0.
- Methods and Supplementary Figure 1: ratios are computed against channel 113, the "first reference sample".

## Why blocked

Neither the paper nor its supplements (Supplementary Information PDF, Supplementary Data 1-7) states which donor
went into which set or which channel. The second reference-pool channel is not stated either. Assigning donors to
sets or channels would be invention.

## Sources tried

- PRIDE record and file list; full text (`evidence/manuscript.txt`); all supplementary files (`evidence/supp/`).
- MGF first 64 kB (spectrum titles only).
- ProteinPilot `.group`: byte-range reads of the first 20 MB and the last 200 kB after nibble-swap decoding show
  workflow tables and ratios labelled IT113-IT121; no sample names or aliases were seen. The rest of the 24 GB
  file was not read.
- OSF 10.17605/OSF.IO/6BXJQ (initial search outputs): osf.io and api.osf.io answered HTTP 403.
- www.manchester.ac.uk/dementia-proteomes-project: redirects to a host that answered HTTP 403.

## What would unblock it

A table giving, for the sensory cortex, the donor (case 1-18) or reference pool in each channel 113-121 of
SET1, SET2 and SET3. Possible sources: the OSF project 10.17605/OSF.IO/6BXJQ (if it becomes readable and holds
the sample layout) or the submitter (R. D. Unwin, Manchester).
