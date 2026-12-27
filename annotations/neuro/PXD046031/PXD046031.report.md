# PXD046031: BLOCKED (no TMT channel-to-sample map)

Study: Gourisankar et al., Mol Cell 2025, 10.1016/j.molcel.2025.05.017 (PMC13794629). Mouse (CD-1) embryonic cortical neurons,
membrane depolarization with and without kinase inhibitors; BAF (SWI/SNF) complex composition and phosphorylation.
The PRIDE record's linked reference was not this paper; it was found by title search.

Scope note: borderline for a neurological-disease collection. The motivation is that BAF genes carry de novo mutations in
intellectual disability and autism, but the samples are wild-type neurons with no disease model. The campaign owner should
decide whether it stays even if the channel map is obtained.

## What is known
- key.xlsx (PRIDE) maps the 40 RAW files to experiments: a23622-a23646 (24 files) whole-proteome fractions (Lumos);
  ea07551/ea07552/ea07582 the matching phospho runs (Eclipse); 8 BAF IP runs and 5 IP phospho runs (Eclipse).
- Supplementary tables mmc2 (whole nuclear extract) and mmc3 (BAF IP) list 16 quantified samples each, by condition and replicate.

## What is missing
No inspected source says which TMT reporter channel holds which sample: key.xlsx, main text, supplementary PDFs
(text search), mmc2 and mmc3 headers, PRIDE protocols. The partial reads of two mzIdentML files showed no reporter assignment.
The bioRxiv preprint (10.1101/2023.10.13.562244) returned HTTP 429 and was not read. Column order in the supplements is not
evidence of channel order, and matching reporter intensities to the tables would be a reconstruction, so no SDRF was written.

Also unresolved: PRIDE says TMT 11plex for the BAF IP-MS, but mmc3 has 16 samples (15 conditions plus IgG), which 11 channels cannot hold.

## To unblock
Ask the authors or submitter for the channel layout of the two TMT sets (whole proteome/phospho and BAF IP/phospho) and the reagent kit of the IP set.
