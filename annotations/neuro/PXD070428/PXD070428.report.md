# PXD070428 - laser-dissected motoneurons, ependymal cells and DRG after rat spinal cord transection

Status: BLOCKED (no SDRF written)

## Why
The only channel map is the deposited `TMT_decoding.pdf` (evidence/TMT_decoding.pdf). For Set 4 (files `fr_*_D`, DRG L3) it assigns **131N to both hb13 (SCT 2 weeks) and hb14 (control)**, so at least one row is wrong. hb12 (SCT 6 weeks) is listed at 131C, which differs from the ascending order used for these animals in Sets 2, 5 and 6, so hb12 may be affected too.

The deposited MaxQuant proteinGroups table shows reporter signal at the otherwise unlisted 132N in Set 4. That only shows the channel is occupied; assigning an animal to it would be a reconstruction.

## Sources checked
PRIDE record, article full text (PMC13219497, Sci Data 2026), TMT_decoding.pdf, MaxQuant parameters/summary/proteinGroups. RepOD 10.18150/9VXNRH (processed tables) is behind a bot check and was not read.

## Unblock
A corrected decoding table (submitter, or a deposited experimental design) giving the TMT channels of hb12, hb13 and hb14 in Set 4.

## Ready once unblocked
- Sets 1-3, 5 and 6 are fully listed (animal to channel). In Set 6 the 134N row reads "DRGL5" without an animal ID (the only control missing from that list is hb18).
- TMT 18-plex channel names are used (134C, 135N); channels not listed per set stay empty.
- Per article: adult male Wistar rats; control hb8, hb14, hb17, hb18, ha6, ha7; SCT 2 weeks hb4, hb9, hb10, hb13, hb16; SCT 6 weeks hb2, hb6, hb11, hb12, hb15.
- MaxQuant: Trypsin/P, 2 missed cleavages, fixed Carbamidomethyl (C), variable Oxidation (M), Acetyl (protein N-term), Deamidation (NQ); Q Exactive HF-X, HCD 32 NCE, DDA.
