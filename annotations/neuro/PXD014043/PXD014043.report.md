# PXD014043 - rat hippocampal neurons, mGluR activation

Status: BLOCKED. No SDRF written.

## Reason
The TMT10 channel-to-condition map for the 8 pAHA/TMT raw files is not given. The paper (PMC7710149, Methods) says channels 126-130C carry the nine conditions (DHPG+AHA, AHA without DHPG, DHPG+methionine at 15, 45 and 90 min) and 131 carries a reference pool of the replicate 1 samples, but not the order within 126-130C.

## Sources tried
- Paper main text (PMC HTML, evidence/manuscript.txt).
- DHPG_AHA_TMT_TableS1.xlsx: ratios by time point and replicate, no channels.
- Supplement PDF on PMC: returns an HTML page, not the file. Europe PMC supplementaryFiles: not open access.
- No Proteome Discoverer result or design file is deposited.

## Would unblock
The channel order (supplement or authors), including which samples were replicates 1, 2, 3 and 5.

## Already settled (for the retry)
- The 12 OR10_..._phospho_{control,5min,10min,20min}_{A,B,C}.raw files are label-free Fe-IMAC phosphopeptide runs; A-C are biological replicates from separate cultures (paper). The deposited mqpar lists all 12.
- mqpar: Trypsin/P, 2 missed cleavages, Carbamidomethyl (C) fixed; Oxidation (M), Acetyl (protein N-term), Phospho (STY) variable; 4.5 ppm main search; 20 ppm fragment (paper).
- Cultures: E18 rat hippocampal neurons, DIV14-17.
