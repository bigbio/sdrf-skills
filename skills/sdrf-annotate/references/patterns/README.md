# Pattern cards

Worked examples of the SDRF patterns that are most often written wrong. Each card shows correct rows from a
reviewed dataset, the common mistake, why it is wrong, and where the values come from. The rows show
structure: their values belong to the dataset each card names.

Annotation pipelines match cards to a dataset by the triggers in each card's front matter and give the
matching ones to the annotating agent; a check finding that a card explains names it.

- [silac-label-mods](silac-label-mods.md) — SILAC heavy and medium channels carry a Label modification
- [reagent-sites](reagent-sites.md) — A labelling reagent on lysine and on the peptide N-terminus takes two columns
- [protein-nterm-acetyl](protein-nterm-acetyl.md) — Protein N-terminal acetylation is a position, written in PP
- [fractions](fractions.md) — Fractions of one sample share its source name and technical replicate
- [factor-values](factor-values.md) — A factor value carries the compared groups, with the same values as its characteristic
- [replicates-batches](replicates-batches.md) — Biological and technical replicates, and batches, are separate columns
- [tmt-channel-map](tmt-channel-map.md) — One row per file and channel, each channel with its own sample
- [pulsed-silac-source](pulsed-silac-source.md) — In pulsed SILAC, the light and heavy rows of one file are one sample
- [iodotmt-labels](iodotmt-labels.md) — iodoTMT sixplex uses channels 126 to 131 and labels cysteine
- [tolerances](tolerances.md) — Precursor and fragment tolerances are the search settings, each in its own unit
