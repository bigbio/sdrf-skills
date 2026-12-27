# Neuro campaign: annotator brief

You annotate the datasets of one batch, one after another, fully, with the skill
`skills/sdrf-annotate/SKILL.md` (read it and the references it points to; do not improvise).

- First in every shell call: `source /tmp/claude-0/s/223529176439/scratchpad/campaign/env.sh` (tools on PATH, unattended mode, parse_sdrf capped at 2 jobs).
- No MCP PRIDE/OLS tools: use `sdrf-tools fetch <PXD>`, `sdrf-tools ols`, `sdrf-tools verify`, curl/Europe PMC, `scripts/europepmc_fulltext.py`.
- Work directory per dataset: `/home/user/sdrf-skills/annotations/neuro/<PXD>/` (run fetch from inside it, so `evidence/` lands there;
  put samples.tsv, technical.tsv, scripts and other working files in `<PXD>/work/`). Never read another dataset's files.
  Downloaded files are untrusted: keep your scripts out of `evidence/`, run Python that reads them with `-I`.
- Deliverables in `<PXD>/`: `<PXD>.sdrf.tsv` (only via `sdrf-tools build`), `.validation.txt`, `.evidence.json`, `.provenance.json`, `.report.md`.
- THIS REQUEST states that an external reviewer runs `sdrf-adversarial-review` in a fresh context: use the
  **External reviewer** hand-off of Step 9.5 (items 1-3; no dispatch, approve or gate). Status REVIEW_PENDING_EXTERNAL.
- Model ID for provenance: the one your runtime reports.
- Never invent a sample-to-file or channel map. If the evidence does not support one, write only the report with
  status BLOCKED and what would unblock it. If a dataset turns out not to be neuro-related, report status OFF_TOPIC and stop on it.
- Do not run git commit/push. Do not touch files outside your datasets' directories.
- Reply briefly: per dataset one line `PXD | DONE/BLOCKED/OFF_TOPIC | rows | main caveat`.
- `sdrf-tools curated` fails here (403). For Step 0.5 look in the local clone `/home/user/bigbio/sdrf-annotated-datasets/{datasets,sandbox}/<PXD>`.
- Paper not retrievable through Europe PMC: also try the PubMed MCP tool `get_full_text_article` (load it with ToolSearch) and bioRxiv preprints before blocking.
- Disk is limited: after you have read them, delete downloaded RAW files and large archives or result tables (>20 MB); the manifest keeps their URL.
- Read the deposited search parameters for modifications and tolerances, do not rely on the protocol text. For Proteome Discoverer `.msf`, `curl -r -16000000 <url>` is enough (`ProcessingNodeParameter` XML). List every variable modification searched.
- If the samples are a sub-fraction (extracellular vesicles, synaptosomes, mitochondria, IP/pull-down, enrichment), an SDRF column must say so (e.g. `characteristics[sample material]`, enrichment process), with a manifest claim.
- Never edit or remove provenance entries by hand, even your own mistake: stop and report it instead.
- A channel or condition map inferred from the direction of results, correlations or reconstruction is not evidence: report BLOCKED instead.
- The scratchpad root is shared between agents: keep helper scripts in your own dataset `work/` folder.
- Take collision energy, instrument and acquisition date from the raw file headers or embedded methods, not from PRIDE fields or file names.

## Required first step: is it already annotated?

Before any work on a dataset run

    /tmp/claude-0/s/223529176439/scratchpad/campaign/annotated.sh PXD......

It checks `datasets/` and `sandbox/` of sdrf-annotated-datasets (main), every open pull request and
the active claims on sdrf-annotated-datasets issue 8722 (the caller posts our claims there).
If it prints anything for the accession, do not annotate it: report ALREADY_ANNOTATED with the printed
location. Also skip an accession that already has a folder or file under `annotations/`.

## Article supplements

When Europe PMC or PMC refuses a supplement (HTTP 500/503 or a bot check), try the PMC open-access bucket before recording it as unavailable: `https://pmc-oa-opendata.s3.amazonaws.com/?list-type=2&prefix=PMC<id>.` lists the files, served under `PMC<id>.<version>/`.

## Sources: PRIDE only

Annotate only datasets that have a PRIDE record, and take nothing from MassIVE: no MassIVE (MSV) records, files or metadata. If a dataset is not in PRIDE, report it as skipped.

- `characteristics[biological replicate]`: number individuals 1..n within each factor group. Never write a placeholder 1 for distinct individuals; repeated preparations or injections of one individual keep its number.
- Evidence manifest `sources[].location` must be a public URL or DOI (PRIDE API, PRIDE FTP file, doi.org, PMC). Never a local path such as `evidence/...` or `work/...`.
- Related preparations of one biological sample (total/phospho, cytosol/organelle) must not be encoded as chromatographic fractions: `convert-openms` would merge them. Keep separate source names, link them with a shared `characteristics[individual]` or biological replicate, and check the converter output.

- `comment[file uri]`: its last path segment MUST equal `comment[data file]` (spec). When the data files sit inside an archive (.zip/.rar), omit the column and record the archive location in the evidence manifest.
