# PXD009690 - BLOCKED (no TMT10 channel-to-sample map)

Neurological relevance: yes (Brd1+/- mouse model for schizophrenia and bipolar disorder; striatum cell lysate, female mice).

No SDRF was written. The study is TMT10plex and no source gives which channel holds which mouse (WT or Brd1+/-),
so ten rows per file cannot be assigned without inventing sample identities.

## Sources checked
- PRIDE record and protocols: says 10 samples were pooled; no channel assignment.
- PRIDE file list: 21 RAW files (8 `TMT-mix-ST` F1-F8, 6 `TMT-ST` F3-F8, 6 `-exclusion`, 1 `-no-exclusion`), one `.mgf`, one `.msf`.
- Proteome Discoverer `.msf` (first 8 MB and last 16 MB): quantification method with channel tags and ratios over 126 (127N, 127C, 128C seen); no sample or group names.
- Paper (PMID 30590179, doi 10.1016/j.nbd.2018.12.011): abstract only; no PMC copy; the King's College repository page answered HTTP 403.
- Elsevier supplements mmc1-mmc6 (PII S0969996118307678): enrichment and protein-level log fold changes only; mmc3 methods have no TMT channel assignment.
- `sdrf-tools channel-evidence`: record and abstract only; no channel statement.

## What would unblock it
The channel-to-animal table for the striatum cell-lysate TMT10 set (submitter: Veerle Paternoster / Johan Palmfeldt, Aarhus),
or the Methods text of the paper if it states it; also how the `mix-ST`, `ST`, `exclusion` and `no-exclusion` runs relate
(same pool re-injected or separate sets).

The same gap is likely for the sibling deposits PXD009688, PXD009689, PXD009691, PXD009692 and PXD009961 (not examined).
