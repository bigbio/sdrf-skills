# PXD073186 annotation report

Status: BLOCKED. No SDRF, manifest or provenance record was written.

Neuro: human brain endothelial cells, astrocytes and neurons, cells and extracellular vesicles (3 types x 2 fractions x 3 replicates = 18 samples; Proteomes 2026, doi:10.3390/proteomes14020024).

## Why blocked
The vendor raw data of 17 or all 18 runs is not deposited.
- The 18 per-sample files are Spectronaut `.htrms` conversions, which are not vendor raw files and may not go into `comment[data file]`.
- The only Bruker data is the loose content of one `.d` directory (`analysis.tdf`, `analysis.tdf_bin`, method and log files) at the top level of the deposit. `SampleInfo.xml` names it `HA2_Slot1-29_1_2191.d` (dia-PASEF, acquired 2023-06-20). Its run number and name match none of the `.htrms` files, so it cannot be tied to a sample (for example Astrocytes2) without guessing.

## Also noted
- PRIDE lists the quantification as iTRAQ; the protocol and paper describe label-free directDIA.

## Would unblock
The 18 Bruker `.d` directories (or a submitter statement that maps them), deposited in PRIDE.

## Sources read
PRIDE record and file list, full text of the paper, `SampleInfo.xml`, `system-info_2191.txt`, `execution-log_2191.txt`. The paper's supplement was not opened, because no supplement can supply the missing raw files.
