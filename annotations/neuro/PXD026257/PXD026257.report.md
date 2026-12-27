# PXD026257 - BLOCKED (no sourced channel/sample map)

Title: "Brain tissus of Oryzias melastigma under hypoxia, rep1" (marine medaka; PRIDE organism field says Oryzias latipes). Nervous tissue by title and organism-part field, so treated as in scope. Not already annotated.

## Why no SDRF was built
iTRAQ 8plex (Mascot .dat QUANTITATION=iTRAQ 8plex), 16 TripleTOF 5600 fractions, one search. No source says which reporter channel (113-121) holds which fish group (generation, normoxia or hypoxia).
- PRIDE lists no publication; its description and sample protocol are about testis and reproduction, contradicting the title and "brain" organism part.
- Wang et al. 2016 (Nat Commun, PMC4932196), which the description text comes from, reports iTRAQ on testis only and gives no brain channel table.
- Deposit holds only wiff/wiff.scan, one mgf and one Mascot .dat (parameter block read: no sample or group names). No design file or repository link.

## What would unblock it
The submitter's (Tong Yin / K.P. Lai) iTRAQ channel table for the brain samples, and confirmation that the samples are brain, not testis, and of the species.
