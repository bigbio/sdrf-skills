# PXD061255 - status: BLOCKED

Study: total proteome of frontal cortex (PRIDE text says whole brain) of vehicle- or Slc6a20a-ASO-treated
Shank3 heterozygous and wild-type male mice (autism / Phelan-McDermid model; in scope). PMID 42215483, PMC13392139.
25 raw files (B10001-B10024 and a second B10009 run of 2024-01-22), labelled with a 16-plex TMT reagent.

## Why blocked
No source says which mouse or group is in which TMT channel, how many mice per group went into the plex, or
whether the channels were all used.

## Sources read
PRIDE record and files (config.json, results.json: Sage search with TMTpro mass 304.207 static, no reporter
quantification configured); full text; Supplementary Information PDF (methods, figure legends); Supplementary
Table 1 workbook and Supplementary Data 2-9 (group-level statistics only); source data (functional assays only).
results.sage.tsv (348 MB) not read: the search ran without quantification.

## Other notes for whoever unblocks it
PRIDE protocol says Shank2-KO whole brains; the paper assigns PXD061255 to Shank3-HT frontal cortex total
proteome, and the file names say Shank3. PRIDE says "top-down" experiment type, which is wrong (trypsin digest).

## What would unblock it
The channel assignment table (TMT channel to animal, genotype, treatment) from the authors.
