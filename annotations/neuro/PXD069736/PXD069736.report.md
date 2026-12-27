# PXD069736 - proteogenomic atlas of iPSC-derived cortical neuron differentiation

Status: BLOCKED (external review round 1: FAIL). The SDRF is left unchanged and must not be published.

- 132 rows x 41 columns: 11 TMT channels x 12 fractions. iPSC (day 0, n=4), intermediate (day 4, n=3), neurons (day 30, n=4).
- Templates: ms-proteomics 2.0.0, human 1.1.0, cell-lines 1.1.0.
- Channel map: authors' code (github nuoxuxu/SFARI, scripts/figures/figure_3/CPM_DESeq2_clusters.R).
- Validation: parse_sdrf, structure, rules and convert-openms pass with warnings only. reconcile reports one MAJOR: organism part for cultured material; "blood" (tissue of origin of PGPC17_11) is kept because the corpus rules require an organism part.

## Open points

- Blocker: the channel map rests on the analysis script alone. Supplementary Data 1-8 and Source Data (both read, PMC open-access bucket) have no channel table (evidence/supp/supplement_scan.txt). No channel table was found in the paper text or supplementary PDFs either.
- To unblock: a TMT channel-to-sample table in the PRIDE deposit or publication, or written confirmation from the authors.
- Deferred minor findings (would change the SDRF): day-4 cell type (paper says NPC), comment[technical replicate], study scope (no neuro disease samples).
- Instrument: raw header and paper say Fusion Lumos, PRIDE says Eclipse.
- Paper says three cultures in one place, four stocks in another.
- Donor age and Cellosaurus accession not available. Day 4 cell type not available.
- MS3 (HCD 55) is not encoded.
