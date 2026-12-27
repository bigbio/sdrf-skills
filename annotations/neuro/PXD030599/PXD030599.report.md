# PXD030599: BLOCKED

Study: VRK1 as a synthetic-lethal target in VRK2-methylated gliomas and neuroblastomas (So et al., JCI Insight 2022, doi 10.1172/jci.insight.158755, PMC9675470). On topic (nervous-system cancers). The proteomic part is a TMT16 phosphoproteome of dTAG-VRK1-NB-1 neuroblastoma cells, vehicle vs dTAGV-1, at 4 h and 8 h, in triplicate (Figure 6 text and legend).

## Why no SDRF was written
21 raw files (eb01428-eb01450.raw). No source states which TMT channel holds which time point, treatment or replicate, how many channels are used, or whether the 21 files are fractions of one TMT set.

## Sources read
- PRIDE record and file list: 21 raw files and 21 Comet pep.xml files (the header of one pep.xml was read: search parameters only, no sample names).
- Article full text; supplementary PDF (text searched: tables list cell line models, CRISPR guides and antibodies, no TMT layout). The PMC package has no data tables (one PDF, one video).
- JCI article supplement pages sd/2 and sd/3 returned HTML pages with no data file; sd/1 did not load.

## What would unblock it
The TMTpro channel-to-sample sheet of the experiment (authors, or Thermo Fisher Scientific Center for Multiplexed Proteomics, Harvard, which acquired the data).

## Partial facts for a later run
Homo sapiens; search (pep.xml header): Comet, human UniProt, trypsin, carbamidomethyl C and TMTpro (304.2071) K and N-term fixed, oxidation M and phospho STY variable; IMAC phospho-enrichment; Orbitrap Eclipse with FAIMS (PRIDE). The PRIDE data protocol says "Uniprot Mouse database"; the pep.xml and the article say human.
