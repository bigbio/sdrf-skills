# PXD005240-bottomup annotation report

Status: REVIEW_PENDING_EXTERNAL (not independently reviewed; a draft until the external review passes).

- Rows: 8; columns: 34
- Templates: ms-proteomics@2.0.0, human@1.1.0
- Groups (factor value, rows): in vitro reaction Ubiq1B = 1; in vitro reaction Ubiq3A = 1; cells (in vivo), Gel3 = 1; cells (in vivo), inVivo3 = 2; SdeA with Rab33b = 3
- File mapping: 8 raw files, one row each
- Validation (PXD005240-bottomup.validation.txt): exit codes of validate / structure / convert-openms / reconcile / rules = 0 / 0 / 1 / 1 / 1
- Columns with reserved words in some rows: comment[dissociation method], comment[precursor mass tolerance], characteristics[organism part], characteristics[cell type], characteristics[disease], characteristics[age], characteristics[sex], comment[fragment mass tolerance], comment[modification parameters]

## Round-1 review repairs

- comment[dissociation method] lists every method of each file from its scan filters (HCD, ETD, CID). Built with work/build_bottomup.py, which lets the column repeat.
- FASP rows: precursor and fragment tolerance 10 ppm from the StavroX .zhrs; no searched modifications (not applicable); Legionella SdeA named in sample material.
- Instrument disagreement (PRIDE vs raw header) recorded as a conflict.
- parse_sdrf validate-sdrf passes. convert-openms fails because the gel-band rows have no deposited precursor tolerance (not available).

## Open items and limitations

- Only the abstract of the publication was retrievable; culture cell line, constructs and reaction conditions are not annotated.
- The four Xtract-deconvoluted files (*_XT_00001_MHp_*.raw) are derived spectra, not acquisitions, and are not listed.
- The sibling SDRF holds the other (top-down) runs.
- The meaning of the file labels ADPR, RibPhos, Ubiq1B, Ubiq3A and Gel3 beyond the file name is not documented.
- Organism part is not applicable for the in vitro reactions and not available for the in-cell samples (cell line not named in the deposit); sdrf-tools rules reports both as blockers, so manual curation is needed before contribution. sdrf-tools reconcile also reports Trypsin as unsupported for the bottom-up file although the protocol says the gel bands were trypsinated.
- MaxQuant parameters.txt gives no precursor tolerance (not available for the gel-band runs). Morpheus open-search settings are not deposited; the FASP values are those of the StavroX .zhrs files.
- characteristics[organism] is Homo sapiens (single-valued); the Legionella pneumophila SdeA component of the FASP sample is named in characteristics[sample material].
