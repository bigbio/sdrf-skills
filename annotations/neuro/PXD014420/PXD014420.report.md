# PXD014420: BLOCKED (dimethyl label to sample map not retrievable)

Sui et al., PNAS 2020, doi:10.1073/pnas.1912897117. Mouse Neuro2a cells under six proteostasis stresses, reductive dimethyl labelling (light, medium, heavy). No SDRF was built.

## Why blocked
The PRIDE sample protocol says the light, medium and heavy labels were added to "the corresponding peptides implicated in supplementary tables for each stress". Raw files hold two or three labelled samples each (for example *_Totalproteome_* and *_Pelletproteome_*, and *_Supernatant_Totalproteome_Control_* versus the treated file). Neither the file names nor the main text says which channel is which sample. Assigning channels from the direction of ratios is not evidence.

## Sources tried
- PRIDE record and file list (148 files: raw, pep.xml, prot.xml; no design or label table).
- Main text, read from the PMC article page (evidence/manuscript.txt). It only refers to SI Appendix, Supplementary Methods.
- Supplements (sapp.pdf, sd01-sd10.xlsx): PMC serves them behind a browser proof-of-work check (not bypassed); pnas.org returns 403; Europe PMC says the article is not open access; the PMC open-access bucket has no entry.
- PubMed full text: empty.
- bioRxiv preprint 10.1101/692103: full text and supplement returned HTTP 429 on every try.
- Headers of four raw files: method and vial only, no label annotation. They name the instrument "Q Exactive HF" (PRIDE lists Q Exactive and Orbitrap Fusion Lumos).
- Companion record PXD015573 (17-AAG set): raw and search files only.

## What would unblock it
The SI Appendix (pnas.1912897117.sapp.pdf, Supplementary Methods or labelling tables), placed under evidence/, or a submitter's table of light/medium/heavy assignment per stress, fraction and replicate. Not searched: the content of the pep.xml files for a sample map (they hold search results).
