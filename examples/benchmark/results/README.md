# Benchmark results (historical, pre-SDRF 2.0.0)

The files in this folder are the outputs of two benchmark runs made **before SDRF
2.0.0 was released**. They are kept unchanged so the scorecards, comparison tables
and figures next to them stay reproducible. They are **not** examples of current
SDRF and must not be used as templates: several of them carry SDRF 1.x or lesSDRF
forms that SDRF 2.0.0 replaced. For current files, follow the 2.0.0 specification
(`spec/sdrf-proteomics/README.adoc`) and the reference annotations in `annotations/`,
except PXD054445, PXD056327, PXD061065, PXD061710, PXD069898, PXD070185 and PXD070201:
those seven still declare `v1.1.0` and `ms-proteomics v1.1.0` (four of them also carry
`comment[dia method]`) and are pending migration to 2.0.0.

## Legacy forms, per file

References are to `spec/sdrf-proteomics/README.adoc` of the 2.0.0 specification.

| file | legacy forms | 2.0.0 form |
|---|---|---|
| `PXD037221_TMT/PXD037221_reference.sdrf.tsv` (curated with lesSDRF) | `comment[sdrf version]` = `v1.1.0`; `comment[sdrf template]` = `NT=ms-proteomics;VV=v1.1.0` | `v2.0.0` and `ms-proteomics v2.0.0`; 1.1.0 was a pre-release of 2.0.0 (lines 552-554) |
| | `comment[tool metadata]` = `lesSDRF v0.1.0` | `comment[sdrf annotation tool]` (line 623) |
| | `TA=['C']` (Python list) in `comment[modification parameters]` | `TA=C`; several residues are separated by commas (line 757) |
| | accessions without a prefix: `AC=4` (modification), `AC=1001251` (cleavage agent) | `AC=UNIMOD:4`, `AC=MS:1001251`; the accession prefix is written in capitals (line 358, and line 739 in §Table Cell values) |
| `PXD037221_TMT/PXD037221_with_skills.sdrf.tsv` | `comment[sdrf version]` = `v1.1.0`; `comment[sdrf template]` = `NT=ms-proteomics;VV=v1.1.0` | as above |
| | `comment[tool metadata]` = `sdrf-skills annotate v(this run)` | `comment[sdrf annotation tool]` with a real version (line 623) |
| | `CS=(?<=[KR])(?!P)` in `comment[cleavage agent details]` | `CS` is not a key the 2.0.0 specification defines; its examples are `NT=Trypsin;AC=MS:1001251` (line 493, `ms-proteomics` 2.0.0 template). Not stated to be invalid, but not a form to copy |
| `PXD058436_MHCquant2/PXD058436_with_skills.sdrf.tsv` | `comment[sdrf version]` = `v1.1.0`; `comment[sdrf template]` = `NT=ms-proteomics;VV=v1.1.0` | `v2.0.0` and `ms-proteomics v2.0.0` (lines 552-554); the `human v1.1.0` and `immunopeptidomics v1.0.0` declarations are current |
| `PXD037221_TMT/PXD037221_without_skills.sdrf.tsv`, `PXD058436_MHCquant2/PXD058436_without_skills.sdrf.tsv` | no `comment[sdrf version]` or `comment[sdrf template]` (the "without skills" arm) | declare both (line 538) |
