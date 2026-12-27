# PXD051647: BLOCKED (no channel-to-sample map)

No SDRF was built.

## Study
Human iPSC-derived cortical brain organoids, ALG13-CDG against control (neuro-related). Paper: Shah et al.,
Cells 2026;15:147, doi:10.3390/cells15020147, PMC12839988. 24 Thermo RAW files: 12 total-proteome fractions
(TP) and 12 N-glycoproteome fractions (NGP), TMTpro, Orbitrap (PRIDE record).

The paper names three patient lines (CDG-11740, CDG-11816, CDG-1017) and three control lines
(CTRL-5381, CTRL-5400, CTRL-8856.1). The deposited Proteome Discoverer study uses six channels:
126, 127N, 127C, 128N, 128C, 129N.

## Why blocked
No source says which line is in which channel.

## Sources checked
- PRIDE record and file list: no sample sheet or design file.
- Paper full text (Europe PMC / PMC open-access text): lines listed, no channel assignment; the TMT method
  refers to earlier work.
- Paper supplement (cells-15-00147-s001.zip, one PDF): patient table and figure legends, no channel table.
- `061423_RB_ALG13_Brain_TMT18_HCD_TP.pdResult` (13 GB, read by range requests): the `StudyInformation`
  table and the analysis definition give method `TMTPro_18plex_6channels_ALG13_Rohit`, the six channels,
  samples named only `<run set> - [channel]` / `F1, <channel>, Sample`, and an empty `<Factors />` list.
- `pGlycoDB-GP-FDR-Pro-Quant-Site.txt`: no sample or channel names in its header.
- Data Availability: PRIDE, Metabolomics Workbench ST003121 and GEO GSE266155 (other assays). No code
  repository is linked there. The two other records were not opened: they describe other assays and
  cannot carry this TMT labelling layout.
- `sdrf-tools channel-evidence` failed with a read timeout on www.ebi.ac.uk; the sources above were read by hand.

Sex-linked protein abundance (for example EIF1AY) was not used to assign channels: that would be
reconstruction from results, not evidence.

## What would unblock it
The submitter's table of TMTpro channel (126 to 129N) to organoid line, and confirmation that the TP and NGP
fraction sets use the same layout.

## Note for a later annotation
PRIDE says three organoids per line were lysed; the paper says five.
