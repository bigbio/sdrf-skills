# PXD032065 annotation report

Status: BLOCKED. No SDRF, manifest or provenance record was written.

Neuro: cortex proteome of 9-month-old Snca-NLS (nuclear alpha-synuclein) and control mice, TMT10plex, 6 fractions (Hum Mol Genet 2022, doi:10.1093/hmg/ddac035).

## Why blocked
No vendor raw file is deposited. PRIDE holds three files: an mzIdentML, its MGF peak list, and `RAW.sqml`, which despite its name is a Scaffold Q+S quantitation export (XML, `ScaffoldQuantML`). None may go into `comment[data file]`.

## Would unblock
The 6 Orbitrap Fusion Lumos `.raw` fraction files in PRIDE, plus the TMT channel to mouse/genotype map. The supplement and Zenodo record 10.5281/zenodo.6082270 were not opened for the map, because the missing raw files block the dataset either way.
