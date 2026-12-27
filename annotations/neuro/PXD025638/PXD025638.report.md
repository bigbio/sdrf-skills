# PXD025638 - fiber-deficient diet, mouse hippocampus proteome (Shi et al., Microbiome 2021, PMID 34758889)

Status: BLOCKED (no sourced TMT channel-to-mouse map). No SDRF written.

## What is established
- Mouse (C57BL/6J, male, 11 weeks at diet start), hippocampus, control vs fiber-deficient diet for 15 weeks.
- mqpar.xml: TMT6plex (126-131), 9 fractions (S9050TQ_1..9), MaxQuant 1.6.6.0, trypsin/P; carbamidomethyl C fixed; Met oxidation, protein N-term acetylation, NQ deamidation variable.

## Why blocked
- The article text, PRIDE record and mqpar.xml give no channel-to-group or channel-to-mouse assignment, and no number of mice (or pooling) per channel.
- Methods point to the additional files for the proteomics procedure. The relevant file is probably 40168_2021_1172_MOESM2_ESM.docx (Additional file 2), which could not be read:
  Europe PMC supplementaryFiles zip is cut off before it (truncated at about 150 MB, later HTTP 500); static-content.springer.com returns 503; PMC serves a JavaScript download challenge (not bypassed).
- sdrf-tools channel-evidence timed out (EBI).

## What would unblock
- The Additional file 2 docx (download in a browser from PMC8582174), or a channel table from the authors, stating which TMT channel holds which sample.

## Other points for whoever resumes
- PRIDE names a Q Exactive, but the files are Bruker-style .d folders (timsTOF family likely); read the instrument from the .d metadata.
