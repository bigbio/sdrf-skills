# PXD019379 / IPX0002217000 — mouse-liver method-benchmark SDRF report

## Scope

This artifact covers only the mouse-liver subproject (IPX0002217001) of PXD019379:
the PulseDIA / GPF / DIA method benchmark. The mouse/E. coli mixture and CCA tumour
subprojects are not part of this SDRF.

## Output

`PXD019379-liver.sdrf.tsv` — 66 rows × 32 columns.

- DIA at 30, 60, 90, 120 and 150 min, two injections each (repA/repB)
- GPF at 30 min with 2-, 3-, 4- and 5-part acquisition schemes, repA/repB
- PulseDIA at 30 min with 2-, 3-, 4- and 5-part acquisition schemes, repA/repB
- one pooled mouse-liver digest; biological replicate 1 throughout
- Q Exactive HF, data-independent acquisition, label free

## Templates

`ms-proteomics@v1.1.0`, `vertebrates@v1.1.0`, `dia-acquisition@v1.1.0`.

## Technical values

- trypsin + Lys-C (record)
- carbamidomethyl C fixed; oxidation M variable (deposited Spectronaut library
  mass shifts +57 and +16)
- Q Exactive HF (iProX subproject XML)
- scan/isolation windows: not stated, recorded as `not available`

## Validation

`parse_sdrf validate-sdrf` exit 0 (warnings only), `sdrf-tools structure` OK,
`check --offline` CLEAN, `reconcile` clean, `convert-openms` SUCCESS.

## Independent review

PASS, sha256 `2b4b3a416bfdbb1e7466f2b4a9cfda808168930d2ff9f3ae27e8dcbf0178867c`.

## Open items

- The `_N_` token in GPF/PulseDIA run names is the number of part injections,
  not a fraction; fraction identifier is 1 for every run.
- Scan-window and isolation-window values are not stated in the record.
