# PXD009920 - BLOCKED (no SDRF written)

Activity-dependent degradation of the nascentome by the neuronal membrane proteasome
(Ramachandran et al., Mol Cell 2018, PMC6070390, doi:10.1016/j.molcel.2018.06.013). Neuro-related: mouse primary cortical neurons.

## Why blocked
The TMT channel to condition map is not documented in any source read. The paper and the PRIDE protocol give the nine
channels used (126, 127N, 127C, 128N, 128C, 129N, 129C, 130N, 130C) and three conditions in biological triplicate
(bicuculline+DMSO, bicuculline+Bio-Epox, bicuculline+Bio-Epox+CHX), but not which channel holds which sample.
Table S1 lists abundances as "Replicate 1-3" under each condition without channel names; taking its column order as
channel order would be a reconstruction, so it was not used.

## Sources checked
- PRIDE record and file list (24 raw, 1 pep.xml, 1 FASTA)
- Full text via the PubMed MCP tool (evidence/manuscript.txt); data availability names only PRIDE, no code or data repository
- Supplements from BioStudies S-EPMC6070390: supplement-1.xlsx (Table S1) searched for channel labels, none;
  supplement-2.xlsx opened; supplement-3.pdf (text searched for TMT, DMSO, channel labels: no map)
- pep.xml header (first 400 kB; Proteome Discoverer 2.1 log, method 'TMT 10plex', no sample or study definition)
- Raw header of F1 (method block only, no sample names)
- Not read: Europe PMC supplementaryFiles (error page, "Connection refused"; same files obtained from BioStudies);
  `sdrf-tools fetch` and `sdrf-tools channel-evidence` failed with Europe PMC HTTP 500

## What would unblock it
The authors' channel assignment (sample sheet, or the Proteome Discoverer .pdStudy/.pdResult with study factors).
Contact: corresponding author of the Mol Cell paper.

## Notes for a later annotation
Raw header of F1: Orbitrap Fusion Lumos (the PRIDE instrument field says Q Exactive), HCD 35, acquired 2017-09-16.
Search (paper): trypsin, 10 ppm, 0.02 Da, Carbamidomethyl (C) and TMT (K, peptide N-term) fixed, Oxidation (M) variable.
Digest: Lys-C then trypsin; 24 concatenated basic-pH fractions.
