# PXD055079 annotation report

Status: BLOCKED (no readable source for the TMT channel to sample map). No SDRF was built.

Neuro-related: mouse adult spinal cord neural stem cell cultures, oligodendrocyte precursor formation, Hippo/YAP1.

## What is known
- 32 raw files (Exploris 480, FAIMS): two TMT11 plexes, called "N" (FEX_100 to FEX_500) and "D" (FEX_D100 to FEX_D500) in summary.txt, each with 8 high-pH fractions injected at CV -45 and -60 (MaxQuant fraction numbers 1-8 and 11-18).
- parameters.txt / summary.txt: MaxQuant 2.0.3.0, Trypsin/P, Carbamidomethyl (C) fixed, Oxidation (M) and Acetyl (protein N-term) variable.
- proteinGroups.txt has reporter channels 1-11 per plex with no sample names.

## Sources checked
- PRIDE record and file list; deposited parameters.txt, summary.txt, proteinGroups.txt header, mzTab metadata (identification mode, no assay or channel definitions).
- Publication DOI 10.1007/s00018-026-06294-y (Cell Mol Life Sci, 2026): no record with full text found in Europe PMC or PubMed; a Europe PMC author search found no preprint.

## Sources not read
- The publication and its supplement: link.springer.com answered HTTP 503 with an error page (one attempt).

## What would unblock it
The channel assignment of both TMT11 plexes (which channel holds which genotype, condition and replicate; what N and D stand for), from the article's methods or supplementary tables if they state it, or from the authors (Hugnot lab / FPP Montpellier).
