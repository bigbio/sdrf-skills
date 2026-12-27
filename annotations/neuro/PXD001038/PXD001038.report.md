# PXD001038: OCT-embedded vs flash-frozen glioblastoma (iTRAQ 8plex)

Status: BLOCKED. No SDRF written: no source states which iTRAQ channel holds which tumor section.

What the sources give
- 4 deposited archives (A1, A2, B1, B2), 5 IEF fractions each, TripleTOF 5600 .wiff files.
- Paper Table 1: age, sex, recurrence and brain region for 8 patients.
- Figure 1A: sample order in each design (1a: 1O 1F 2Fa 2Fb 4O 4F 5O 5F; 1b: 1O 1F 3O 3F 4O 4F 5O 5F; 2a/2b: patients 5-8, O and F each), without channel numbers.
- Checked for channel labels: paper text, supplement PDFs S1-S6 (keyword search), supplement xlsx (007, 008 read in part; 009, 010 first rows), one PeptideSummary export header (A1: channels only), one .wiff (A1, keyword search: no labels).
- Not read: the other PeptideSummary exports, the mgf archives. sdrf-tools channel-evidence failed (www.ebi.ac.uk read timeout).

Candidate map, not used
- In supplement pr500418w_si_007.xlsx, sheet "Overlap", row 2 (analysis 1a), the eight ratios in the patient-numbered columns equal the normalized channel columns 113..121 divided by channel 121, in order. That gives 113=1O, 114=1F, 115=2Fa, 116=2Fb, 117=4O, 118=4F, 119=5O, 121=5F, matching the left-to-right order of Figure 1A.
- This is a reconstruction from result values, which the campaign brief does not accept as evidence. Only one 1a row was compared; 1b, 2a and 2b were not checked.

What would unblock it
- A channel table from the authors, or
- a decision by the maintainer that the arithmetic identity in the authors' worksheet, together with Figure 1A, is acceptable evidence (then verify it on rows of all four analyses).
