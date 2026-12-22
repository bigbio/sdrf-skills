# examples

- `PXD_synthetic.sdrf.tsv` is a **deliberately flawed** test input for the tools
  (`sdrf-tools check`, `fix`, `score`) and the test suite: it carries Unimod
  swaps, case errors and SDRF 1.x declarations (`comment[sdrf version]` = `v1.1.0`,
  `NT=ms-proteomics;VV=v1.1.0`), and it has no
  `comment[proteomics data acquisition method]` or `comment[label]`, both required
  in SDRF 2.0.0. Do not use it as a template.
- `benchmark/` holds the benchmark scorer; `benchmark/results/` holds historical
  outputs produced before SDRF 2.0.0 (see `benchmark/results/README.md`).

For current SDRF 2.0.0 files, follow `spec/sdrf-proteomics/README.adoc` and the
reference annotations in `annotations/`, except PXD054445, PXD056327, PXD061065,
PXD061710, PXD069898, PXD070185 and PXD070201: those seven still declare `v1.1.0` and
`ms-proteomics v1.1.0` (four of them also carry `comment[dia method]`) and are pending
migration to 2.0.0 (`sdrf-tools structure` reports them as `legacy-format`).
