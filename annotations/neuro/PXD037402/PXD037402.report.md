# PXD037402: BLOCKED

Status: BLOCKED. No SDRF, manifest or provenance record was written.

## Reason
PRIDE holds no vendor raw file. The four `*_raw.zip` archives contain only converted `.mzML` files (their central
directories were read), and `comment[data file]` must not point to a peak list or converted file.

| archive | content |
|---|---|
| `SH-SY5Y_dia_enrichment_raw.zip` | 8 `.mzML` (C1-C4, P1-P4) |
| `SH-SY5Y_msfragger_whole_prot_raw.zip` | 8 `.mzML` (C1-C4, P1-P4) |
| `iNGNs_dia_enrichment_raw.zip` | 40 `.mzML` |
| `iNGNs_dia_whole_prot_raw.zip` | 20 `.mzML` |

The dataset is neuro-related (tubulin tyrosination in SH-SY5Y neuroblastoma cells and iPSC-derived neurons).

## Notes for a later run
- The paper (doi 10.1002/cbic.202200414) names an Orbitrap Eclipse; PRIDE lists Orbitrap Fusion Lumos. The raw headers
  would settle it.
- The sample-to-run map for the 40 and 20 numbered iNGN runs was not looked for, because no SDRF can be built.

## What would unblock it
The submitters deposit the Thermo `.raw` files behind the 76 `.mzML` files.
