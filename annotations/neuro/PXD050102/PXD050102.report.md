# PXD050102 - BLOCKED

Neuro-related: yes (Dyrk1a-I48K knock-in mice, whole brain, autism/neurodevelopment model). Not found in
sdrf-annotated-datasets (datasets, sandbox, open PRs, claims). No SDRF was built.

## Why blocked
The deposit is 12 high-pH fractions (20231102_IBS_phospho_F1-F12) of a TMTpro 16-plex phosphoproteome
(Supplementary Information i: P21 heterozygous knock-in and WT mice, vehicle or lithium, 4 biological
replicates per group; Comet search with TMT +304.207 on K and peptide N-term, per the pepXML header).
No source gives the channel to genotype / treatment / animal assignment.

Sources read: PRIDE record and file list; full paper (PubMed/PMC12092274); Supplementary Information PDF;
every sheet of Supplementary files MOESM2-MOESM8 (only fold changes, no channel or sample columns);
pepXML search header of F1. The `sdrf-tools channel-evidence` run failed (Europe PMC HTTP 500).
The other pepXML files (80-580 MB) were not downloaded.

## To unblock
The TMT channel to sample table (channel, WT/KI, vehicle/lithium, animal) from the authors (Kim E. lab / Bertis).

## Other observations
The PRIDE sample protocol describes the PTMScan immunoaffinity experiment of homozygous 2-3 month mice
(Supplementary Information iii), which does not match the deposited file set; experiment type is listed as top-down.
