# PXD063372: BLOCKED (no channel-to-sample map)

CDKL5 deficiency disorder iPSC-derived neurons, TMT6plex (neuro-related; not found in the already-annotated checks).

What is known: 24 raw files, three sets (A, B, C = MaxQuant experiments Rep 1-3, 8 high-pH fractions each, summary.txt);
TMT6plex; fixed cysteine +113.084; variable Oxidation (M), Acetyl (protein N-term), and Deamidation per protocol.

What is missing: which TMT channel holds mutant (p.Arg59*) or isogenic corrected neurons, and which replicate, in each set.

Sources tried: PRIDE record; txt.zip (parameters.txt, summary.txt, mzTab header, proteinGroups header: reporter channels
numbered 1-6 only, no sample names); Europe PMC (no full text, abstract only); ScienceDirect (HTTP 403);
web search; the later paper PMC11335273 (no channel assignment found for this experiment). `sdrf-tools channel-evidence`
bundle (paper abstract and record) holds no channel statement. No map was inferred from intensities.

Unblock: the full text of Van Bergen et al. 2021 (doi:10.1016/j.nbd.2021.105370) if its Methods or supplement
give the channel layout, or the layout from the submitters.

Note for later: the protocol describes 12 fractions but each set has 8 files (E1-E8).
