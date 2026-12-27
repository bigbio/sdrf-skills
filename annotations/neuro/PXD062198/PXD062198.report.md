# PXD062198 report

Status: BLOCKED (no SDRF built). Step 0.5: no existing annotation, PR or claim.

Study: TurboID proximity labelling and wild-type proteomes of mouse sensory neurons, DRG, nerve, skin, spinal cord, with oxaliplatin or vehicle (Eur J Pain 2026, PMC13111903), diaPASEF on timsTOF HT, DIA-NN 1.8.2.

What was read: PRIDE record and file list, full paper (via sdrf-tools fetch), and the deposited metadata-all.csv (160 rows: sample .d name, dataset, tissue, TurboID condition, chemo condition, sex).

Why blocked: PRIDE holds only four huge archives of runs (TurboID-compartments.zip 199 GB, TurboID-explants.zip 23 GB, WT-explants.zip 61 GB, WT-tissues.zip 109 GB). The runs inside them (Bruker .d) are named in metadata-all.csv, but the archive contents are not listed in the PRIDE record, so which .d sits in which archive, and that the 160 listed samples exactly match the deposited runs, cannot be checked. The four archive names cannot be rows of an SDRF (each holds many samples), and the SDRF build refuses files outside files.json. I did not download the archives.

Would unblock: the archive listings (zip central directories, by HTTP range reads of ftp.pride.ebi.ac.uk, or a deposit of the .d names), then an annotation with per-run data-file names from metadata-all.csv; the paper's methods for age, strain and digestion are in evidence/manuscript.txt. Not written: samples.tsv, manifest, provenance.
