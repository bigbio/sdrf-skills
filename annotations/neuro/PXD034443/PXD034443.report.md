# PXD034443 - chronic intermittent ethanol in young and aged rat hippocampus (TMTpro 16plex)

Status: BLOCKED. No SDRF was built.

On topic (rat hippocampus, alcohol-related cognitive decline). Not found in sdrf-annotated-datasets, open pull requests or claims.

Why blocked: no source gives the TMTpro channel to rat (age group, ethanol or water) assignment.

Sources checked
- PRIDE record and file list: age is in the file names (Young/Old, Y/O); no channel information.
- Paper (PMC9774340, ACS Omega 2022): samples pooled by age group and labelled with TMTpro 16plex; no channel table.
- Supplement: ao2c04528_si_001.xlsx (Tables S1-S8, group ratios only) and si_002.pdf (figures); no per-sample values or channels.
- Deposited mzTab files (all four): identifications and search settings only; no assay or study_variable metadata, no reporter abundances. MaxQuant output tables are not deposited.
- Raw headers of one Young and one Old total-proteome file: method only, no sample or channel list.
- sdrf-tools channel-evidence: failed twice (Europe PMC HTTP 502/500); the full text had already been read by hand.

Notes for a later annotation
- 72 raw files: total proteome 24 fractions per age group (paper says 12), phosphoproteome 12 per group; Orbitrap Exploris 480, HCD 32 NCE.
- The paper reports proteomics on 13 young (7 water, 6 ethanol) and 12 aged (6+6) rats, phosphoproteomics on 13 young and 15 aged (7+8).

What would unblock: the authors' (or Mayo Clinic Proteomics Core) table of TMTpro channel to rat ID and treatment for each of the four plexes, or the MaxQuant output with named experiments/channels.
