"""`sdrf-tools rules`: the curation rules of the sdrf-annotated-datasets corpus.

These rules are stricter than the SDRF specification. They check:
  - characteristics[organism part] (tools.organism_part): never `not available` or a placeholder such as `cell culture`;
    `not applicable` only where no anatomical part exists;
  - the label (tools.label_rules): a label-free SDRF that its modifications, its labelling characteristics columns,
    the PRIDE record or a deposited MaxQuant parameter file contradicts; modification cells a search engine misreads.

usage: sdrf-tools rules SDRF [--record pride.json] [--files files.json] [--offline] [--json]
Exit status 1 when a blocker is found, else 0.
"""

from __future__ import annotations

import json

from tools.findings import BLOCKER, Finding
from tools.label_rules import label_findings, params_classes
from tools.organism_part import check_organism_part, default_taxonomy

ROW_LIMIT = 12


def run_rules(sdrf, record=None, files=None, taxonomy=None, celllines=None, offline=False) -> list[Finding]:
    """Organism-part and label findings for one SDRF. `files` is evidence/files.json: its mqpar.xml urls are read,
    except offline."""
    if taxonomy is None:
        taxonomy = default_taxonomy()
    if celllines is None:
        from tools.cellline_db import CellLineDatabase  # noqa: PLC0415

        celllines = CellLineDatabase()
        celllines.load()
    params = params_classes(files) if files and not offline else None
    return check_organism_part(str(sdrf), taxonomy=taxonomy, celllines=celllines) + label_findings(sdrf, record, params)


def _rows(rows: list[int]) -> str:
    shown = ", ".join(str(r) for r in rows[:ROW_LIMIT])
    return shown + (f" (+{len(rows) - ROW_LIMIT} more)" if len(rows) > ROW_LIMIT else "")


def render_markdown(findings: list[Finding]) -> str:
    out = ["## Curation rules (sdrf-tools rules)", ""]
    if not findings:
        out.append("No finding: organism part and label follow the curation rules.")
        return "\n".join(out) + "\n"
    for f in sorted(findings, key=lambda f: f.level != BLOCKER):
        where = f", rows {_rows(f.rows)}" if f.rows else ""
        hint = f" Suggested: `{f.suggestion}`." if f.suggestion else ""
        out.append(f"- **{f.level.upper()}** ({f.rule}{where}): {f.message}{hint}")
    return "\n".join(out) + "\n"


def main(sdrf, record=None, files=None, offline=False, as_json=False) -> int:
    findings = run_rules(sdrf, record=record, files=files, taxonomy=default_taxonomy(offline_only=offline), offline=offline)
    if as_json:
        print(json.dumps([f.to_dict() for f in findings], indent=1))
    else:
        print(render_markdown(findings), end="")
    return 1 if any(f.level == BLOCKER for f in findings) else 0
