# PXD055958: spatial proteomics of Alzheimer's disease mouse brain

Status: BLOCKED (no SDRF written).

## Blocker
Curation rule "vendor RAW only in comment[data file]": the PRIDE deposit holds no Bruker .d data, only mzML (532 files), one DIA-NN protein matrix (APP261 runs only), a docx and a fasta.

## Other notes for a later annotation
File names carry a mouse prefix: WT131 (113 files), WT133 (100), WT135 (104), APP228 (106), 261 (109; APP261 in the matrix). That is 3 wild type and only 2 AD prefixes, while the record states 3 AD mice. The header of one mzML (261_1_Slot1-13_1_2841) names its source as E:\...\20230624_APPPS1_261\261_1_Slot1-13_1_2841.d, so mouse 261 is APP/PS1. Section positions are not deposited. No publication was found (PRIDE, Europe PMC accession search, PubMed).

## Would unblock
Deposit of the vendor .d folders in PRIDE (ideally with a table of mouse, genotype and section position per run).

## Sources read
PRIDE record and file list, PRIDE.docx, App261report.pg_matrix.xlsx, one mzML header.
