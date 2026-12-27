# PXD029501: BLOCKED (no TMT channel-to-donor map)

No SDRF was built. Considered in scope: iPSC-derived retinal pigment epithelium (neuroectoderm-derived retinal
tissue) from donors with geographic atrophy (advanced AMD) and controls.

## What is established
- 64 raw files (ea04394 to ea04464), eight TMT10plex sets with eight fractions each (Senabouth et al., Nat Commun 2022,
  PMC9325891); Orbitrap Fusion Lumos, HCD NCE 37.
- Supplement MOESM3, sheet "Total proteins identified", names the 80 channels R1_126 to R8_131.
- Sheet "Cell line quality control" lists the donor lines (GA or control, age, sex).

## What is missing
- No source links a channel (R<set>_<tag>) to a donor line. Read: PRIDE record and file list, full paper text,
  supplement sheets of MOESM3, MOESM4, MOESM5, MOESM7 (searched for channel names and TOB/WAB identifiers),
  supplementary tables PDF. No design or parameter file is deposited.
- The condition of each channel is not stated either. The column order of the sheet suggests two blocks of 40,
  but neither block reproduces the authors' Means.Control or Means.GA columns, so it was not used.
- Which raw files make up which set (R1 to R8) is also not stated in any source read.

## To unblock
From the authors: a table of TMT set and channel -> donor line, and raw file -> set and fraction.
