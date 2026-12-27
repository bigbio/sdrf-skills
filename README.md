# sdrf-skills

**Turn [Claude Code](https://docs.anthropic.com/en/docs/claude-code), [Cursor](https://cursor.com), [OpenAI Codex](https://developers.openai.com/codex), [Gemini CLI](https://github.com/google-gemini/gemini-cli), or [OpenCode](https://opencode.ai) into an expert proteomics SDRF annotator.**

[![Claude Code Skill](https://img.shields.io/badge/Claude_Code-Skill-blue?logo=anthropic&logoColor=white)](https://docs.anthropic.com/en/docs/claude-code)
[![Cursor](https://img.shields.io/badge/Cursor-Skill-black?logo=cursor&logoColor=white)](https://cursor.com)
[![Codex](https://img.shields.io/badge/Codex-Skill-green?logo=openai&logoColor=white)](https://developers.openai.com/codex)
[![Gemini CLI](https://img.shields.io/badge/Gemini_CLI-Skill-4285F4?logo=google&logoColor=white)](https://github.com/google-gemini/gemini-cli)
[![OpenCode](https://img.shields.io/badge/OpenCode-Skill-purple)](https://opencode.ai)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![SDRF Spec](https://img.shields.io/badge/SDRF-proteomics--metadata--standard-orange)](https://github.com/bigbio/proteomics-metadata-standard)
[![Skills](https://img.shields.io/badge/skills-5-informational)](#available-skills)

> **Pick a dataset → the agent fetches PRIDE + paper → you review a validated SDRF.**

Structured skills that give AI assistants expert-level capabilities for annotating,
validating, improving, and reviewing proteomics metadata in the
[SDRF](https://github.com/bigbio/proteomics-metadata-standard) format. Instead of guessing
at ontology terms or SDRF rules, the agent follows the methodology of experienced annotators
using real tools (OLS, PRIDE, PubMed). The specification data (column definitions, templates)
lives in a git submodule and is read at runtime, so the skills stay current as the spec evolves.

## Available skills

Four skills. Three are slash commands under `/sdrf-skills:`; `sdrf-adversarial-review` is dispatched by
`sdrf-annotate` into a fresh context and is never typed as a command (a pipeline can also run it
directly as a separate task):

| Skill | What it does |
|-------|-------------|
| `/sdrf-skills:sdrf-annotate` | Everything about one SDRF. A PXD: record + paper → `samples.tsv` + `technical.tsv` → `sdrf-tools build` → validate → **independent review, always**. An existing `.sdrf.tsv`: review it (validate, structure, check, reconcile, cross-reference, score, then the independent review). A question: explain the format, look up a term, or plan what to capture. A short core plus `references/` it reads only when a step needs them |
| `/sdrf-skills:sdrf-contribute` | Contribute a reviewed SDRF back to sdrf-annotated-datasets via PR, behind the review gate |
| `/sdrf-skills:sdrf-campaign` | Screen a class of studies against your criteria into a resumable TSV, then loop `sdrf-annotate` over the included ones, keeping only evidence-backed improvements |
| `sdrf-adversarial-review` (dispatched, not typed) | Independent review of an SDRF in a fresh context, checked against the evidence, with a verdict bound to the file's hash |

## Installation

Then `pip install -e .` from the checkout gives you the `sdrf-tools` command (`pip install -e '.[mcp]'` adds the
bundled MCP server's dependencies), and `sdrf-tools doctor` checks `parse_sdrf`, `sdrf-tools`, the spec submodule and `prideqc`,
and says what to install for anything missing.

**Claude Code, in two lines** — no clone needed; the marketplace install fetches the `spec/`
submodules with it:

```text
/plugin marketplace add bigbio/sdrf-skills
/plugin install sdrf-skills@sdrf-skills
```

Then run `sdrf-tools doctor`; if it reports something missing, `skills/sdrf-annotate/references/setup.md` has the
install steps for `parse_sdrf` and `prideqc`. The skills resolve `spec/`, `tools/` and `data/` against
`$CLAUDE_PLUGIN_ROOT`, so you can work from any directory.

**From a checkout** (for development, or for the other platforms below):

```bash
# 1. Clone WITH submodules (the spec data is a submodule):
git clone --recurse-submodules https://github.com/bigbio/sdrf-skills
# already cloned without them?  git submodule update --init --recursive

# 2. Install the deterministic helper tools (conda recommended — includes thermorawfileparser):
conda env create -f environment.yml && conda activate sdrf-skills
# pip alternative (thermorawfileparser not on PyPI):
#   pip install -r requirements.txt
# optional raw-file verification, in its own environment (prideQC pins sdrf-pipelines<0.2):
#   uv tool install prideQC

# 3. Point the skills at this checkout (they resolve spec/, tools/ and data/ against it).
#    Run from the checkout; this writes its absolute path to your shell profile (in an image, use ENV):
echo "export SDRF_SKILLS_ROOT=\"$PWD\"" >> ~/.bashrc
```

Update the bundled spec any time with `git submodule update --remote --recursive`.

**Container image.** `ghcr.io/bigbio/sdrf-skills` holds the skills, the `spec/` submodule, `tools/`
and `data/` at `/opt/sdrf-skills`, with `sdrf-tools`, `parse_sdrf`, `git`, `curl` and `jq` on `PATH`.
`SDRF_SKILLS_ROOT` and `CLAUDE_PLUGIN_ROOT` point at `/opt/sdrf-skills`. The `parse_sdrf` ontology
cache is included, so validation works offline and as any user. The image installs the core
dependencies from `pyproject.toml` without the `[mcp]` extra, and has no `prideqc`. Tags: `X.Y.Z`,
`X.Y` and `latest` for each release, `main` for the tip of `main`, and `sha-<commit>` for every build.
To release, push a tag `vX.Y.Z` that matches the `version` in `.claude-plugin/plugin.json`; the
workflow refuses any other tag.

```bash
docker run --rm -v "$PWD":/data ghcr.io/bigbio/sdrf-skills:main sdrf-tools doctor
docker run --rm -v "$PWD":/data ghcr.io/bigbio/sdrf-skills:main \
  parse_sdrf validate-sdrf --sdrf_file file.sdrf.tsv --template ms-proteomics --template human
```

A pipeline can use it as the container of an agent task (Nextflow: `container 'ghcr.io/bigbio/sdrf-skills:<version>'`)
and load the skills from `/opt/sdrf-skills/skills`, or use it as a base image
(`FROM ghcr.io/bigbio/sdrf-skills:<version>`) and add the agent runtime. Pin the same version for the skills and the image.

## Setup by AI platform

<details><summary>Claude Code (plugin)</summary>

**Marketplace install (recommended)**
```text
/plugin marketplace add bigbio/sdrf-skills
/plugin install sdrf-skills@sdrf-skills
```
Claude Code clones the repository with its submodules, so the SDRF spec data comes with the plugin.
Skills resolve bundled paths through `$CLAUDE_PLUGIN_ROOT`, so any working directory is fine — your
SDRF files stay where they are. Setting `SDRF_SKILLS_ROOT` overrides the plugin's own copy for the
skills; the hooks and the MCP server still run from the plugin copy, so keep both at the same version.
Run `sdrf-tools doctor` (install notes: `sdrf-annotate/references/setup.md`) once for `parse_sdrf`/`prideqc`, then
`/sdrf-skills:sdrf-annotate PXD######` or `/sdrf-skills:sdrf-annotate <file.sdrf.tsv>` (review mode).

**From a working tree (development)**
```bash
cd sdrf-skills && claude --plugin-dir .   # loads skills from the working tree
```

**Bundled MCP server (optional).** `.mcp.json` wires `mcp/server.py` (PRIDE + Europe PMC + OLS
helpers) and expects a virtualenv *next to the plugin*, so create it inside the plugin directory —
`sdrf-tools doctor` (install notes: `sdrf-annotate/references/setup.md`) prints the exact path for your install:

```bash
uv venv "$PLUGIN_ROOT/.venv" && uv pip install --python "$PLUGIN_ROOT/.venv/bin/python" -e "$PLUGIN_ROOT[mcp]"
```

Without it the server simply fails to connect; the skills fall back to their other sources.
A plugin upgrade replaces the plugin directory, so re-create the venv after upgrading.

</details>

<details><summary>Cursor</summary>

Ensure `.cursor/rules/sdrf-skills.mdc` is in your project; then ask *"Follow the sdrf setup workflow"* (Cursor does not run Claude Code's `SessionStart` hook).
</details>

<details><summary>Codex / Gemini CLI / OpenCode</summary>

- **Codex** — follow `.codex/INSTALL.md` to symlink `skills/` and `spec/` into your Codex skills path.
- **Gemini CLI** — auto-loads `GEMINI.md` from the repo root.
- **OpenCode** — follow `.opencode/AGENTS.md` to wire the skills in.

For full annotation, configure the **OLS**, **PRIDE**, **PubMed**, and **bioRxiv** MCP servers, and validate with `parse_sdrf validate-sdrf`.
</details>

## Usage

```text
/sdrf-skills:sdrf-annotate PXD045678     → record + paper → tables → sdrf-tools build → validate → independent review
/sdrf-skills:sdrf-annotate file.sdrf.tsv → review an existing SDRF against its record and the spec
`/sdrf-skills:sdrf-annotate <file.sdrf.tsv>` (review mode) file.sdrf.tsv → template + ontology validation
`sdrf-tools fix` (patterns: `sdrf-annotate/references/fix-patterns.md`) file.sdrf.tsv      → repair UNIMOD swaps, case, formats, artifacts (with changelog)
/sdrf-skills:sdrf-contribute PXD045678   → open a PR to bigbio/sdrf-annotated-datasets
```

## Python tools

The repo is **skills-first**: new user-facing workflows go in `skills/`. `tools/` holds deterministic
helpers a skill can call (TSV parsing, OLS client, hallucination detection, quality scoring, auto-fix,
cell-line enrichment, MassIVE fallback, and the review gate). Run them via the unified CLI:

```bash
sdrf-tools check  file.sdrf.tsv          # hallucinated terms / UNIMOD swaps; OLS errors and Cellosaurus-only cell lines are notes, not failures
sdrf-tools rules  file.sdrf.tsv [--record pride.json] [--files files.json] [--offline]  # curation rules of sdrf-annotated-datasets (organism part, label); exit 1 on a blocker
sdrf-tools score  file.sdrf.tsv          # quality score (0-100, 5 dimensions)
sdrf-tools completeness file.sdrf.tsv [--json]  # distance from template completeness: missing columns, cells to fill, 0..1 score (completeness/1)
sdrf-tools qc file.sdrf.tsv --json -o qc.json  # QC metrics (qc/1): completeness by class, reanalysis readiness, validation, ontology, design, evidence
sdrf-tools survival agent.sdrf.tsv curated.sdrf.tsv  # share of the agent's values a later curated version kept (survival/1)
sdrf-tools fix    file.sdrf.tsv -o out.tsv
sdrf-tools verify UNIMOD:1 --label Acetyl
sdrf-tools ols "breast carcinoma" --ontology mondo  # label -> accession
sdrf-tools fetch PXD000001               # PRIDE record, raw file list, paper -> evidence/ (no MCP needed)
sdrf-tools review-gate gate              # enforce independent-review receipts
sdrf-tools schema-check PXD000001.evidence.json  # evidence manifest against its JSON Schema
sdrf-tools manifest-coverage file.sdrf.tsv file.evidence.json  # columns with values but no evidence claim
sdrf-tools manifest-scope file.sdrf.tsv file.evidence.json  # cells each scoped claim resolves to; value mismatches
sdrf-tools blockers sandbox/ [--reason no-channel-map] [--json]  # why datasets are blocked, by reason
sdrf-tools unavailable datasets/ [--json]  # sources the manifests could not read, by reason; datasets worth a re-run
sdrf-tools digest file.sdrf.tsv          # content SHA-256 (CRLF and lone CR folded to LF) for artifact_sha256
sdrf-tools provenance append file.sdrf.tsv --step review ... [--qc qc.json]  # add one step to file.provenance.json
sdrf-tools provenance check file.sdrf.tsv --require-review     # record matches the file; final content reviewed
sdrf-tools provenance summary datasets/                        # rounds, models, findings fixed, reasons: per record and corpus
sdrf-tools provenance errors datasets/ --min-files 10           # which model makes which errors, by column and error class
sdrf-tools doctor                        # is everything installed?
sdrf-tools search-params mqpar.xml       # mods, enzyme, tolerances from a deposited search file
sdrf-tools contract -t ms-proteomics -t human          # column contract of a template union
sdrf-tools build --samples samples.tsv --technical technical.tsv \
  --files files.json -t ms-proteomics -t human -o out.sdrf.tsv  # SDRF from a sample table, deterministically
```

**Feeding a pipeline.** quantms reads SDRF natively (`nextflow run bigbio/quantms --input file.sdrf.tsv --fasta proteins.fasta`).
For the others, `sdrf-pipelines` converts: `parse_sdrf convert-maxquant --sdrf file.sdrf.tsv --fastafilepath proteins.fasta`,
`convert-openms --sdrf file.sdrf.tsv --onetable`, `convert-diann --sdrf file.sdrf.tsv`, `convert-msstats`, `convert-normalyzerde`.

**Adversarial review gate.** Changed SDRFs are identified by SHA-256; a passing receipt is valid only
for that exact content, and any edit makes it pending again. Changed artifacts are discovered from git
(measured against the merge base), so the gate works from Claude Code, another assistant, CI, or a plain
shell: `python3 tools/review_gate.py gate --cwd <repo-root>` (exit 1 = review still needed). On Claude
Code a `Stop` hook runs the same check; the hook is a convenience, not the enforcement.

**Provenance record.** Every SDRF the skills produce travels with two siblings: `<stem>.evidence.json`
(the sources and claims behind its values) and `<stem>.provenance.json`, an append-only list of the
steps that produced, reviewed and changed it. Each entry names the step, the actor and its model (as the
runtime reports it, or `unknown`), the review verdict and findings with their resolution, the cells
changed, and the SDRF's content digest before and after. Each changed value is recorded with its old
and new value and why it changed (a review finding, an evidence claim, a rule or a note; `append
--reason`), so others can trace and repeat each decision. The digests chain the entries, so
`sdrf-tools provenance check` can tell whether the record describes the file and whether an update only
appended to the published record. `sdrf-tools provenance summary` counts facts over a record or a whole
`datasets/` tree (datasets per producing model, review rounds, findings fixed per category, share of
datasets whose final content was independently reviewed, counting a dataset with several SDRFs only
when every one of them was, and apart from it the share whose final content has a person's edits that no
review entry covers, and the changed cells per kind of reason); it gives no score, and `--trail` lists every
changed value with its reason. `provenance check --require-review` accepts a person's correction
(`--step manual-edit --actor-kind human`) without a new review entry, since the maintainer who approves
the PR reviews it; an agent's change still needs a review. For a dataset with no sidecars yet, that
`append` also writes a minimal evidence manifest from `--note`. Schema:
`sdrf-tools schema-check --print-schema provenance-record`.

## How it works

The `skills/` directory is platform-agnostic markdown; each platform needs only a thin shim
(`.claude-plugin/`, `.cursor/rules/`, `.codex/`, `GEMINI.md`, `.opencode/`) to discover and load it.
The MCP tools an agent needs already exist (OLS, PRIDE, PubMed) — what was missing was the *expertise*:
which ontology to search per column, how to read a paper for SDRF metadata, the common errors and their
fixes, and what "good" annotation looks like. Skills encode that as step-by-step workflows, and the
`spec/` submodule keeps the column/template data current with no SKILL.md changes.

A skill's `SKILL.md` is loaded whole whenever it is invoked, and it stays in the model's context for every
turn after that, so its length is a per-turn cost. The largest skill, `sdrf-annotate`, is therefore a
short core (the workflow: operating mode, templates, the two tables, `build`, validate) plus
`references/` files — gathering the record, finding sample and technical values, the channel-map
ladder, reconciliation, planning — that it tells the model to read only when that step needs them.
The format rules themselves exist once, in `skills/sdrf-annotate/references/format-rules.md`.

## Contributing

Add a skill by creating `skills/your-skill/SKILL.md` with YAML frontmatter, writing the workflow in
markdown, and referencing `spec/` for any specification data (never hardcode). For questions about the
SDRF specification itself, open an issue in
[bigbio/proteomics-metadata-standard](https://github.com/bigbio/proteomics-metadata-standard).

## Contributors

Maintained by the [BigBio](https://github.com/bigbio) team.

- **Yasset Perez-Riverol** (maintainer) — [@ypriverol](https://github.com/ypriverol) · [ypriverol@gmail.com](mailto:ypriverol@gmail.com)
- **Timo Sachsenberg** — [@timosachsenberg](https://github.com/timosachsenberg)
- **Julianus Pfeuffer** — [@jpfeuffer](https://github.com/jpfeuffer)
- **Fabian Egli** — [@fabianegli](https://github.com/fabianegli)
- **Enrique Audain** — [@enriquea](https://github.com/enriquea)
- **Husen M. Umer** — [@husensofteng](https://github.com/husensofteng)
- **Chengxin Dai** — [@daichengxin](https://github.com/daichengxin)
- **Yixuan Yang** — [@Yixuan39](https://github.com/Yixuan39)
- **Selvakumar** — [@selva439](https://github.com/selva439)
- **Jonas Scheid** — [@jonasscheid](https://github.com/jonasscheid)
- **Yufei Shen** — [@Shen-YuFei](https://github.com/Shen-YuFei)
- **Asier Larrea Sebal** — [@asierlarrea](https://github.com/asierlarrea) · EMBL-EBI
- [@2024-denglei](https://github.com/2024-denglei)

## License

MIT
