# PXD007126 report

Status: BLOCKED (no SDRF built). Step 0.5: no existing annotation, PR or claim.

Study: purification of a precursor processing protease from Cupiennius salei spider venom (J Biol Chem 2017, PMC5808768). The neuro link is venom neurotoxin maturation; the dataset is borderline on topic.

What was read: PRIDE v3 record and file list (9 RAW; trypsin/chymotrypsin/proteinase K digests of gel bands A32 x3, A37 x2, B3 x3 runs by file name), protocol text with search settings (SearchGUI/X!Tandem, 10 ppm, 0.01 Da, carbamidomethyl C fixed, oxidation M variable), the article abstract. The full text is not retrievable: sdrf-tools fetch failed (Europe PMC HTTP 500, twice), Europe PMC fullTextXML 500, PubMed MCP get_full_text_article returned an empty text for PMC5808768, the PMC open-access bucket has no copy, a WebFetch of PMC was refused. No supplement available.

Why blocked: what A32, A37 and B3 are (purification fractions or bands, which venom, which sample each file holds) and the replicate structure (1-3 suffix = replicate or band) are stated only in the paper's Methods and figures, which could not be read. Inventing that map is not allowed.

Would unblock: the article full text (Methods, Fig. on purification fractions) or a sample sheet from the authors; retry Europe PMC when it is up. Not written: samples.tsv, evidence/, manifest, provenance.
