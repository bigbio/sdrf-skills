# PXD005240-topdown annotation report

Status: REVIEW_PENDING_EXTERNAL (not independently reviewed; a draft until the external review passes).

- Rows: 4; columns: 33
- Templates: ms-proteomics@2.0.0, human@1.1.0, top-down@1.0.0
- Groups (factor value, rows): in vitro reaction ADPR = 1; in vitro reaction RibPhos = 1; NAD without SdeA = 1; SdeA without NAD = 1
- File mapping: 4 raw files, one row each
- Validation (PXD005240-topdown.validation.txt): exit codes of validate / structure / convert-openms / reconcile / rules = 0 / 0 / 0 / 0 / 1
- Columns with reserved words in some rows: characteristics[organism part], characteristics[cell type], characteristics[disease], characteristics[age], characteristics[sex], comment[cleavage agent details]

## Round-1 review repairs

- Modification parameters ADP-Ribosyl and phosphoRibosyl (R) on the ADPR and RibPhos runs; not applicable on the two controls.
- Reaction values no longer name a single reaction type for the ADPR and RibPhos runs.
- MS:1003351 accession, ms1/ms2 resolution from the raw trailers, size-exclusion depletion as fractionation method.
- Instrument disagreement (PRIDE vs raw header) recorded as a conflict.

## Open items and limitations

- Only the abstract of the publication was retrievable; culture cell line, constructs and reaction conditions are not annotated.
- The four Xtract-deconvoluted files (*_XT_00001_MHp_*.raw) are derived spectra, not acquisitions, and are not listed.
- The sibling SDRF holds the other (bottom-up) runs.
- The meaning of the file labels ADPR, RibPhos, Ubiq1B, Ubiq3A and Gel3 beyond the file name is not documented.
- Organism part is not applicable for the in vitro reactions and not available for the in-cell samples (cell line not named in the deposit); sdrf-tools rules reports both as blockers, so manual curation is needed before contribution. sdrf-tools reconcile also reports Trypsin as unsupported for the bottom-up file although the protocol says the gel bands were trypsinated.
- Top-down spectra were analysed manually: no tolerance settings exist; modification parameters list the forms in TopDown_Identifications.txt.
- Each top-down file also holds ion-trap ETD scans; comment[ms2 resolution] is that of the Orbitrap MS2 scans.
