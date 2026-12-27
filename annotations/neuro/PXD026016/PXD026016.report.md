# PXD026016 - status: BLOCKED (no SDRF built)

Study: CSF proteomics of leptomeningeal disease in B/T-cell lymphoma and leukemia (neuro-related; Juanes-Velasco et al., Cancers 2022, doi 10.3390/cancers14020449, PMC8773653).
Not found in sdrf-annotated-datasets (main, open PRs, claims); three raw names checked by grep there, no hit.

## Why blocked
No source assigns any of the 60 raw files (0203_1..18, 0216_1..18, 0237_1..24) to a CSF sample, group (+LM / -LM / control) or preparation condition (depletion, TransFix).

Sources read:
- PRIDE record and file list: only raw, mgf, msf, mzid and a two-line PD conversion log per run.
- Paper full text: 12 CSF samples characterized by LC-MS/MS (7 +LM, 5 -LM), each gel lane cut into 3 fragments; also a pool of 20 CSF samples for method evaluation.
- Supplement (Table S1: LC-MS/MS internal lab IDs 1-12 with diagnosis and infiltration state; Table S4: protein lists per condition; supplementary figures PDF): no raw file or run prefix is named.
- Raw headers (0203_1_2, 0216_5B_1, 0237_1_1): sample ID is the file stem, comment is "CSF" or empty; no sample information. Other header requests failed (connection reset).

The 6 + 6 + 8 lane structure (files/3 = 20) does not match the 12 listed samples, so the prefixes and numbers cannot be tied to Table S1 without guessing.
The .msf / .mzid result files were not opened; they are per-run search results and would not carry the sample identity.

## What would unblock
A table from the authors (M. Fuentes, USAL) giving, per raw file: CSF sample ID or pool, gel fraction, depletion method, TransFix status.
