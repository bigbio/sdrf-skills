# PXD044395: BLOCKED (deposited runs cannot be linked to any sample)

No SDRF was built.

## Study
Mouse BV-2 microglia treated for 4 h with nanoparticles (rHDL, PEG-PLA, QD, PEG-QD, AuNP). Neuro-related.
No publication is linked in PRIDE, and a Europe PMC search for the accession returned no hit.

## Why blocked
- The deposited result table (`protein_data_log2_processed.tsv`, Spectronaut-style `PG.*` columns) quantifies
  21 samples: AU, CTL, PAU, PLA, PQD, QD and rHDL, three replicates each. No raw file for these 21 samples is
  deposited.
- The deposit holds 16 files `GXL-DDA-F2.raw` to `GXL-DDA-F9.raw` and `...-2.raw`. Each `-2` file has the same
  PRIDE checksum and size as its partner, so there are 8 distinct runs.
- The header of `GXL-DDA-F2.raw` shows an Orbitrap Lumos, a DDA method under `...\IDENTIFICATION\...` and the
  folder `D:\DATA\20210304`. PRIDE lists a TripleTOF 5600. The runs look like fractions for a spectral library,
  but no source says so, or what material they contain.

## Sources checked
PRIDE record and protocols (no LC-MS or fractionation text), full file list, protein table header, sample/group
count workbook, sample correlation table, first 3 MB of one raw header, Europe PMC search. There is no
parameter or design file in the deposit and no supplement or repository to read.

## What would unblock it
The submitter states what the F2 to F9 fractions were made from (for example a pool of BV-2 lysates), whether
the `-2` files are meant to be copies, and deposits the quantitative runs of the 21 samples (or confirms that
only the library runs are to be annotated).
