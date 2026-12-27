# PXD057020: BLOCKED

Guldner et al., "Ageing promotes microglial accumulation of slow-degrading synaptic proteins", Nature 2026 (PMID 41565824, PMC12935553). BONCAT-labelled Camk2a+ excitatory neurons, mouse brain (neuro-related). Not in sdrf-annotated-datasets, open PRs or claims; raw file names not found on origin/main. No SDRF written.

## Reason
No source assigns the samples to TMT channels.

- Three TMTpro plexes: `Met_MS2.raw`, `Tyr_MS2.raw`, `P1_MS2.raw` (PheRS*; `Phe-1_MS2.msf` names `P1_MS2.raw`).
- The data availability statement gives the sample IDs per plex: MetRS* 1676-79 background, 1538-41 labelled; PheRS* 910-12 background, 1584-90 labelled; TyrRS* 1701-04 background, 1482-83 and 1471-72 labelled. It gives no channel for any ID, and the order of the IDs is not evidence of one.

## Sources read
PRIDE record and file list; article XML (PMC open-access bucket; Europe PMC answered 500); supplementary tables 1-4 (sheet headers); supplementary information PDFs (searched for TMT, channel and sample IDs); last 16 MB of `Met_MS2.msf` and `Phe-1_MS2.msf` (no mouse IDs); first 1.5 MB of `Met_MS2.raw` (the same read of `P1_MS2.raw` and `Tyr_MS2.raw` returned nothing). No code repository or design file is deposited for this comparison. Not read: `Tyr_MS2.msf` (the request returned 0 bytes).

## What would unblock
The channel-to-mouse-ID table for the three plexes (or the Proteome Discoverer study/consensus file, `.pdStudy` / `.pdResult`, if it carries the sample names).

## Useful for a later annotation
- Instrument Orbitrap Eclipse (raw method block, paper); TMTpro, SPS-MS3 real-time search (paper).
- `.msf` search settings: static carbamidomethyl C (UNIMOD:4), dynamic oxidation M (UNIMOD:35); the file holds two search nodes with tolerances 20 ppm / 0.5 Da and 10 ppm / 0.02 Da. The paper also states TMTpro on K and peptide N-terminus and protein N-terminal acetylation; check the full modification list in the `.msf`.
- Samples are enriched BONCAT-labelled proteins, not whole brain; an SDRF must say so.
