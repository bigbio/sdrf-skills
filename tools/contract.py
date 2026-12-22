"""The column contract of a template union: what an SDRF built for these templates must
contain, in order, with the value form and reserved-word permissions of every column.

Reads the merged template view from sdrf-pipelines' own registry (so the contract is
exactly what the validator enforces) and joins per-term permissions from TERMS.tsv.
No network."""

from __future__ import annotations

import csv
import json
from dataclasses import asdict, dataclass, field
from pathlib import Path

from tools.column_ontology_map import resolve_terms_tsv

SECTION_ORDER = ["source name", "characteristics", "special", "comment", "factor value"]
TOLERANCE_COLUMNS = {"comment[precursor mass tolerance]", "comment[fragment mass tolerance]"}
INTEGER_COLUMNS = {"comment[fraction identifier]", "comment[technical replicate]",
                   "characteristics[biological replicate]"}
FREE_TEXT_COLUMNS = {"source name", "assay name", "comment[data file]", "comment[sdrf version]",
                     "comment[sdrf template]", "comment[sdrf annotation tool]",
                     "comment[sdrf validation hash]", "comment[acquisition date]",
                     "comment[sample preparation batch]", "comment[lc batch]"}
# comment columns whose values are ontology terms and therefore take NT=;AC=
TERM_COMMENT_COLUMNS = {"comment[instrument]", "comment[cleavage agent details]", "comment[label]",
                        "comment[proteomics data acquisition method]", "comment[dissociation method]",
                        "comment[fractionation method]", "comment[reduction reagent]",
                        "comment[alkylation reagent]", "comment[ms2 mass analyzer]",
                        "comment[modification parameters]"}
# characteristics that keep their keys (the templates' pattern validators; QY= and the PS=/AC=/CV= of a
# peptide/protein/mixture are required by SAMPLE-GUIDELINES.adoc). No '|': samples.tsv splits on it.
STRUCTURED_CHARACTERISTICS = {
    "characteristics[spiked compound]": "CT=<type>;QY=<qty>;PS(peptide)/AC(protein)/CV(mixture)[;CN/SP=..]",
    "characteristics[pooled sample]": "not pooled, pooled or SN=<source>[;SN=..]",
    "characteristics[spatial coordinates]": "X=<number>;Y=<number>",
}


@dataclass
class ColumnSpec:
    name: str
    section: str
    requirement: str
    multiple: bool
    ontology: str | None
    allow_not_available: bool
    allow_not_applicable: bool
    value_form: str
    ontologies: str = ""  # TERMS.tsv 'values': which ontologies to search, or a fixed list


@dataclass
class Contract:
    templates: list[str]
    versions: dict[str, str]
    columns: list[ColumnSpec]
    rules: list[str] = field(default_factory=list)
    technology_type: str | None = None  # fixed by the technology template when it is MS; else the model's call


MS_TECHNOLOGY_TYPE = "proteomic profiling by mass spectrometry"  # TERMS.tsv: fixed value for MS templates


def _extends_chain(registry, name: str) -> list[str]:
    """The template and every ancestor it extends, e.g. dia-acquisition -> ms-proteomics -> ..."""
    chain, seen = [], set()
    while name and name not in seen:
        seen.add(name)
        chain.append(name)
        schema = registry.get_schema(name)
        parent = getattr(schema, "extends", None) if schema else None
        if isinstance(parent, list):
            parent = parent[0] if parent else None
        name = str(parent).split("@")[0].strip() if parent else ""
    return chain


def _truthy(s: str | None) -> bool:
    return (s or "").strip().lower() in ("true", "1", "yes")


def load_terms(terms_path: str | Path | None = None) -> dict[str, dict[str, object]]:
    """TERMS.tsv keyed by lower-case inner term name."""
    path = resolve_terms_tsv(terms_path)
    if path is None:
        return {}
    out: dict[str, dict[str, object]] = {}
    with path.open(newline="", encoding="utf-8-sig") as fh:
        for row in csv.DictReader(fh, delimiter="\t"):
            name = (row.get("term") or row.get("name") or "").strip().lower()
            if not name:
                continue
            out[name] = {
                "values": (row.get("values") or "").strip(),
                "allow_not_available": _truthy(row.get("allow_not_available")),
                "allow_not_applicable": _truthy(row.get("allow_not_applicable")),
            }
    return out


def inner_name(column: str) -> str:
    """'comment[fraction identifier]' -> 'fraction identifier'; 'source name' -> 'source name'."""
    c = column.strip()
    if "[" in c and c.endswith("]"):
        return c[c.index("[") + 1:-1].strip().lower()
    return c.lower()


def _section_of(column: str) -> str:
    c = column.lower()
    if c == "source name":
        return "source name"
    if c.startswith("characteristics["):
        return "characteristics"
    if c.startswith("comment["):
        return "comment"
    if c.startswith("factor value["):
        return "factor value"
    return "special"


def value_form(column: str, section: str) -> str:
    if column in TOLERANCE_COLUMNS:
        return "<number> ppm|Da"
    if column in INTEGER_COLUMNS:
        return "integer"
    if column in FREE_TEXT_COLUMNS:
        return "free text"
    if column in STRUCTURED_CHARACTERISTICS:
        return STRUCTURED_CHARACTERISTICS[column]
    if section in ("characteristics", "factor value"):
        return "bare value"
    if column in TERM_COMMENT_COLUMNS:
        return "NT=<name>;AC=<accession>"
    return "free text"


REQUIREMENT_RANK = {"required": 0, "recommended": 1, "optional": 2}


def _req_value(req) -> str:
    return req.value if hasattr(req, "value") else str(req)


def _strictest_requirements(registry, templates: list[str]) -> dict[str, str]:
    """Each column's strictest requirement over the templates of the union.

    sdrf-pipelines' compile_columns_from_schemas keeps the definition of the first template that
    has the column, so `ms-proteomics + human` read characteristics[disease] as recommended (the
    ms-proteomics/sample-metadata level) while `human + ms-proteomics` read it as required (human's).
    A union must satisfy every template in it, whatever order they are listed in."""
    out: dict[str, str] = {}
    for t in templates:
        schema = registry.get_schema(t)
        for col in getattr(schema, "columns", None) or []:
            req = _req_value(col.requirement)
            if col.name not in out or REQUIREMENT_RANK.get(req, 9) < REQUIREMENT_RANK.get(out[col.name], 9):
                out[col.name] = req
    return out


def split_pins(templates: list[str]) -> tuple[list[str], dict[str, str]]:
    """Split `name@2.0.0` pins into bare names and a {name: version} map.

    The installed sdrf-pipelines can bundle a template version the spec has not released
    (it once shipped ms-proteomics 1.2.0, a pre-release of 2.0.0, while the spec listed 1.1.0),
    and the registry otherwise always picks its own latest. A pin keeps the file on the released one.
    The core templates (base, sample-metadata, ms-proteomics) are 2.0.0 in SDRF 2.0.0; their 1.x
    versions are pre-releases, not pins to use for new files.
    """
    names, pins = [], {}
    for t in templates:
        name, _, version = t.partition("@")
        name = name.strip()
        if name not in names:
            names.append(name)
        version = version.strip().lstrip("v")
        if version:
            if pins.get(name, version) != version:
                # which one wins would depend on the order the pins are listed in
                raise ValueError(f"template {name} is pinned to two versions: {pins[name]} and {version}")
            pins[name] = version
    return names, pins


def template_contract(templates: list[str], terms_path: str | Path | None = None, registry=None) -> Contract:
    """The contract of a template union. `registry` lets a caller that already holds an unpinned
    sdrf-pipelines SchemaRegistry reuse it (loading one takes a second or two); pins always get their own."""
    from sdrf_pipelines.sdrf.schemas.registry import SchemaRegistry

    class _PinRespectingRegistry(SchemaRegistry):
        # A child's `extends: ms-proteomics@>=2.0.0,<3.0.0` re-resolves the parent to the newest available
        # version and overwrites a pinned one; let an explicit pin win.
        def _get_template_version(self, template_name, constraint=None):
            if template_name in self.template_versions:
                return self.template_versions[template_name]
            return super()._get_template_version(template_name, constraint)

    templates, pins = split_pins(templates)
    if pins:
        registry = _PinRespectingRegistry(template_versions=pins)
    elif registry is None:
        registry = SchemaRegistry()
    for name, version in pins.items():
        loaded = registry.get_schema(name)
        if loaded is not None and str(loaded.version) != version:
            raise ValueError(f"template {name}@{version} is not available; the registry loaded {loaded.version}")
    known = sorted(registry.get_schema_names())
    unknown = [t for t in templates if t not in known]
    if unknown:
        raise ValueError(f"unknown template(s) {unknown}; known templates: {', '.join(known)}")
    ordered, sections = registry.compile_columns_from_schemas(list(templates))
    if len(set(templates)) > 1:
        # compile_columns_from_schemas collects every inherited column and ignores `excludes`:
        # metaproteomics excludes sample-metadata, so with ms-proteomics organism and organism part
        # are not required. effective_schemas() applies it, as the validator does; keep its columns.
        effective = {col.name for s in registry.effective_schemas(list(dict.fromkeys(templates))).values()
                     for col in s.columns}
        ordered = [name for name in ordered if name in effective]
    terms = load_terms(terms_path)
    defs = {name: col for sec in sections.values() for name, col in sec.items()}
    strictest = _strictest_requirements(registry, templates)
    columns: list[ColumnSpec] = []
    for name in ordered:
        d = defs[name].model_dump()
        section = _section_of(name)
        term = terms.get(inner_name(name), {})
        req = strictest.get(name) or _req_value(d["requirement"])
        columns.append(ColumnSpec(
            name=name, section=section, requirement=req,
            multiple=(d.get("cardinality") == "multiple"),
            ontology=d.get("ontology_accession"),
            allow_not_available=bool(d.get("allow_not_available")) or bool(term.get("allow_not_available")),
            allow_not_applicable=bool(d.get("allow_not_applicable")) or bool(term.get("allow_not_applicable")),
            value_form=value_form(name, section),
            ontologies=str(term.get("values") or "")[:70],
        ))
    columns.sort(key=lambda c: SECTION_ORDER.index(c.section))  # stable: keeps registry order within a section
    versions = {t: str(registry.get_schema(t).version) for t in templates}
    ms = any("ms-proteomics" in _extends_chain(registry, t) for t in templates)
    rules = [
        "source name first; characteristics[...]; assay name, technology type; comment[...]; factor value[...] last.",
        "(source name, assay name, comment[label]) must be unique per row.",
        "Repeated column names are legal for 'multiple' columns; never suffix them.",
        "Characteristics carry the bare value unless their value form has keys; "
        "ontology-backed comments take NT=<name>;AC=<accession>.",
        "'not available' / 'not applicable' only where the column permits it (flags below).",
        "comment[label] is 'label free sample' or ONE channel (TMT126, TMT127N, iTRAQ114, SILAC heavy); "
        "a plex name such as TMT10 or TMT11plex is not a label.",
    ]
    return Contract(templates=list(templates), versions=versions, columns=columns, rules=rules,
                    technology_type=MS_TECHNOLOGY_TYPE if ms else None)


def render_text(c: Contract) -> str:
    lines = [f"CONTRACT for templates: {', '.join(f'{t} v{c.versions[t]}' for t in c.templates)}", ""]
    lines += ["Rules:"] + [f"  - {r}" for r in c.rules] + [""]
    lines.append("Columns, in order  [req/rec/opt] [multiple] value form | reserved words allowed:")
    for col in c.columns:
        flags = []
        if col.allow_not_available:
            flags.append("not available")
        if col.allow_not_applicable:
            flags.append("not applicable")
        mult = " [multiple]" if col.multiple else ""
        onto = f"  <- {col.ontologies}" if col.ontologies and col.section in ("characteristics", "comment") else ""
        lines.append(f"  {col.name}  [{col.requirement[:3]}]{mult}  {col.value_form} | {', '.join(flags) or '-'}{onto}")
    lines.append("")
    lines.append("factor value[...] last: add one column per experimental variable you set, after every comment column.")
    return "\n".join(lines)


def render_json(c: Contract) -> str:
    return json.dumps(asdict(c), indent=1)
