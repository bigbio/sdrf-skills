# PXD000478 - BLOCKED (iTRAQ 4-plex channel map has no source)

Neuro-related: yes (Drosophila brat brain tumour, female fly heads). Juschke et al. 2013, Genome Biology, PMC4053992.
Not found in sdrf-annotated-datasets (main, open PRs, claims; 203 raw file names grepped in origin/main datasets/ and sandbox/).

## What is known
- Two conditions (control and brat[k06028] female fly heads), each digested with trypsin or LysC and labelled in duplicate with iTRAQ 4-plex; "Labeled peptides from four samples were combined" (Methods).
- Figure 3A names eight preparations: ctrl 1-2 (trypsin), ctrl 3-4 (LysC), brat 1-2 (trypsin), brat 3-4 (LysC). It gives no reporter mass for any of them.
- 203 RAW files (trypsin and LysC SCX fractions; the file names carry digest and fraction only).

## What is missing
Which of iTRAQ 114, 115, 116, 117 carries control and which brat, in the trypsin set and in the LysC set. Without this no row can be assigned a sample.

## Sources checked
- PRIDE record and file list (no sample or design file; protocols "Not available").
- Paper full text, all figure captions and the Figure 3 image.
- Supplement (PMC4053992): S1, S2, S3, S5 PDFs searched as text, S6 XLS strings (gene-level brat/ctrl ratios only), S4 is a Cytoscape network. PDF figures were not inspected visually.
- First 3 MB of CJ_XtanTryPHCD4.msf: the embedded quantification method is the stock "iTRAQ 4plex" method with tags named 114-117 and ratios 115/114, 116/114, 117/115, 117/116; no sample names. Ratio settings are not evidence of the map. The other .msf and .pep.xml files (0.5-8 GB) were not read.
- `sdrf-tools channel-evidence`: found only the paper and record (evidence/channel_bundle.txt); no LLM answer was taken from it.
- No code or data repository is linked besides GEO GSE51412 (transcriptome; not a proteome channel map).

## What would unblock
A statement from the authors (or a lab sheet / PD result with named channels) giving reporter mass to sample for both the trypsin and the LysC set.
