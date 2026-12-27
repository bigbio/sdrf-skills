# PXD027350 - BLOCKED (no sourced channel-to-sample map)

Neuro relevance: in scope (mouse microglia, Plcg2, Alzheimer's disease); the study also has human and mouse macrophages.
Already-annotated check: nothing found. Publication: Jing et al., PNAS 2021, doi:10.1073/pnas.2112971118 (PMC8522274, PMID 34607960).

## What is known
36 RAW files, all TMT10plex, in six experiments that the deposited census files tie to runs:
- microglia FP-ABPP DO34/MJN110: 20200612_M1-M3
- mouse BMDM FP-ABPP DO34/MJN110: 20200811_M1_01-03
- human MDM FP-ABPP DO34/MJN110: 20200811_H1_01-03
- human MDM FP-ABPP DH376/DO34: hMAC_DH376_FP_01-03
- microglia Plcg2 +/+ vs -/- whole proteome, set 1: 201123_PLG2_microglia_WP_01-12
- microglia Plcg2 +/+ vs -/- whole proteome, set 2: MG_Plcg2KO_WP_01-12

## What is missing
No accessible source assigns a TMT channel to a genotype, treatment or replicate. The PRIDE record and protocols do not say;
census headers name the reporter ions only by m/z; the main text refers the methods to the SI Appendix.

## What was tried
Europe PMC full text (HTTP 500) and supplementaryFiles (connection refused), PMC OA bucket (no entry), PubMed full text (none),
PNAS site (403), PMC supplement links (a browser download page, not followed further).

## What would unblock it
The SI Appendix and Datasets S1/S2 (pnas.2112971118.sapp.pdf, sd01.xlsx, sd02.xlsx) if they state the channel layout,
or the layout from the authors.
