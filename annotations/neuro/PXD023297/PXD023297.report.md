# PXD023297: BLOCKED

Neuro-related (mouse medial septum, hTau overexpression, donepezil). Not already annotated (annotated.sh printed nothing). No SDRF written.

## Why
- 30 RAW files named w-1.raw to w-30.raw. The names carry no group, mouse, plex or fraction information.
- The paper (PMC8161512, Proteomic analysis) says only that samples were "divided into groups, labeled with TMT (Thermo Fisher 90406)". It gives no channel assignment, plex size, number of plexes, mice per group or fractionation scheme.
- The deposited search summary TXT1.rar (in fact a plain-text PRIDE submission summary) lists all 30 RAW files against one search result and gives no sample mapping.
- The w-1.raw header shows a Q Exactive DDA method file named "...120min..._TMT.meth" (acquired 2020.8.23). PRIDE's "SWATH MS" experiment type therefore disagrees with the raw method.
- No repository is linked. The supplement could not be retrieved (Europe PMC supplementaryFiles returned an HTTP 500 page twice; no direct link found on the PMC page), so it was not read.

## Unblocks with
From the authors (or the supplement, if it has it): TMT reagent/plex, channel-to-mouse/group table (control, MS-hTau, MS-hTau low-dose and high-dose donepezil), and which of w-1..w-30 are fractions of which plex.
