# PXD022579: BLOCKED (no channel-to-sample map)

Brain tissue of marine medaka (Oryzias melastigma, NCBITaxon not verified here) under hypoxia, "rep3". Neuro-related: yes. No SDRF, evidence manifest or provenance record was written.

## Why blocked

iTRAQ 8-plex (Mascot .dat header: `QUANTITATION=iTRAQ 8plex`), 16 .wiff fraction files deposited (P170117_3_1 to _5 and _10 to _20 among them). No source says which reporter channel holds which group or pool, or which channels were used.

## What is known

- Paper (not linked from PRIDE, but it cites PXD022579): Lai et al. 2021, Front. Mar. Sci., doi:10.3389/fmars.2021.618489. Brains of male fish; normoxia and hypoxia, short-term (F0, 1 month) and multi-generational (three generations); 9 fish per group, pooled by 3 into biological replicates, 3 replicates; iTRAQ 8-plex; trypsin; iodoacetamide; 20 high-pH RP fractions; TripleTOF 5600. No channel assignment in the text.
- Siblings in PRIDE: PXD026257 (rep1), PXD026260 (rep2).
- The PRIDE description and sample protocol describe testis work (Wang et al. 2016, Nat. Commun.), not the brain experiment.

## Sources checked for the map

- PRIDE record and file list: no sample sheet or design file.
- Mascot .dat header and last 200 kB (of 2.0 GB): search settings and reagent only, no sample names.
- One .wiff (P170117_3_1): sample name is only `P170117_3_1`.
- Frontiers article XML: no channel table, no code or data repository.
- Frontiers Supplementary Tables 1-5 (figshare 14694498, 14694501, 14694504, 14694507, 14694510): protein list and enrichment tables, no channel or ratio columns seen. Table 1's sheet is named F19FTSHMHT1141..., whereas the deposit's project code is F17FTSHMHT0045.
- Europe PMC search on the accession: no hit. Wang et al. 2016 (PMC4932196) is testis only.
- Not read: the rest of the .dat file and the .mgf (2.2 GB each); neither is expected to name samples.

## What would unblock

A statement from the authors of the channel-to-group/pool map for this run (and which channels are empty), for example the IQuant configuration or the service provider's iTRAQ labelling sheet (project F17FTSHMHT0045).

## Search settings noted for a later annotation (from the .dat header)

Fixed: Carbamidomethyl (C), iTRAQ8plex (N-term), iTRAQ8plex (K). Variable: Oxidation (M), iTRAQ8plex (Y). Trypsin; precursor 0.05 Da; fragment 0.1 Da.
