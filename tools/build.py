"""Expand a sample table and a technical table into a structurally valid SDRF.

The model writes two small tables; this tool produces the SDRF. Fractions, technical
replicates, channel rows, repeated columns and column order are decided here, the same
way every time. Anything the tool would have to guess - above all a channel-to-sample
map - it refuses, names the row, and writes nothing.

Multiple-cardinality values in the input tables are separated by '|' (not ';', which is
part of the NT=;AC= value syntax). The tables name each column once: the repeated columns of
the SDRF are written by this tool, and a repeated name in an input is refused."""

from __future__ import annotations

import csv
import json
import re
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from tools.contract import Contract, template_contract

# a single reporter channel or SILAC state - not a plex name such as TMT10 or TMT11plex
CHANNEL_RE = re.compile(r"^(TMT1(2[6-9]|3[0-5])[NC]?|iTRAQ1(1[3-9]|2[01])|SILAC (light|medium|heavy))$", re.I)
MULTI_SEP = "|"
# Single-cardinality in the template YAML, but repeated once per agent by convention when a
# digest combines enzymes (Lys-C + trypsin): parse_sdrf accepts it and the curated corpus uses it.
REPEATABLE = {"comment[cleavage agent details]"}
TECH_REP = "comment[technical replicate]"
STRUCTURAL = {"source name", "files", "label", "assay name", "technical replicate", "fraction identifier"}
BIO_REP = "characteristics[biological replicate]"


class BuildError(Exception):
    pass


@dataclass
class Sample:
    source: str
    files: list[str]
    label: str
    assay: str | None
    technical_replicate: int
    values: dict[str, str] = field(default_factory=dict)
    # explicit comment[fraction identifier] per file (optional 'fraction identifier' column,
    # comma-separated, parallel to 'files'); default is the position in 'files'
    fractions: list[int] | None = None
    # True when samples.tsv gave a technical replicate; SDRF 2.0.0 forbids a placeholder 1, so the
    # column is written only when every sample row gave one
    technical_given: bool = False

    def fraction_ids(self) -> list[int]:
        return self.fractions or list(range(1, len(self.files) + 1))


def read_table(path: str | Path) -> tuple[list[str], list[dict[str, str]]]:
    with open(path, newline="", encoding="utf-8-sig") as fh:
        reader = csv.DictReader(fh, delimiter="\t")
        header = [h.strip() for h in (reader.fieldnames or [])]
        # DictReader keeps only the last of identically named columns, without saying so
        repeated = sorted(h for h, n in Counter(header).items() if h and n > 1)
        if repeated:
            raise BuildError(f"{Path(path).name}: column name(s) given more than once: {', '.join(repeated)}; "
                             f"write each column once and separate its values with '{MULTI_SEP}' "
                             f"(build writes the repeated SDRF columns)")
        rows = [{(k or "").strip(): (v or "").strip() for k, v in r.items()} for r in reader]
    return header, rows


def parse_samples(header: list[str], rows: list[dict[str, str]]) -> list[Sample]:
    for need in ("source name", "files", "label"):
        if need not in header:
            raise BuildError(f"samples.tsv: missing required column '{need}'")
    out = []
    for n, r in enumerate(rows, start=2):
        files = [f.strip() for f in r["files"].split(",") if f.strip()]
        if not files:
            raise BuildError(f"samples.tsv row {n} ('{r['source name']}'): 'files' is empty")
        if not r["label"]:
            raise BuildError(f"samples.tsv row {n} ('{r['source name']}'): 'label' is empty")
        given = bool(r.get("technical replicate"))
        tr = r.get("technical replicate") or "1"  # '1' only keys the uniqueness check below; it is not written unless given
        if not tr.isdigit():
            raise BuildError(f"samples.tsv row {n}: 'technical replicate' must be an integer, got '{tr}'")
        values = {k: v for k, v in r.items() if k not in STRUCTURAL and k}
        fractions = None
        if r.get("fraction identifier"):
            raw = [x.strip() for x in r["fraction identifier"].split(",")]
            if len(raw) != len(files) or not all(x.isdigit() and int(x) > 0 for x in raw):
                raise BuildError(f"samples.tsv row {n} ('{r['source name']}'): 'fraction identifier' must list one "
                                 f"positive integer per file in 'files' ({len(files)}), got '{r['fraction identifier']}'")
            fractions = [int(x) for x in raw]
        out.append(Sample(r["source name"], files, r["label"], r.get("assay name") or None, int(tr), values, fractions, given))
    return out


def parse_technical(rows: list[dict[str, str]]) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for n, r in enumerate(rows, start=2):
        col, val = r.get("column", ""), r.get("value", "")
        if not col:
            raise BuildError(f"technical.tsv row {n}: 'column' is empty")
        if col in out:
            raise BuildError(f"technical.tsv row {n}: '{col}' is listed twice; write one row and separate "
                             f"its values with '{MULTI_SEP}'")
        out[col] = [v.strip() for v in val.split(MULTI_SEP) if v.strip()] or [""]
    return out


# runs.tsv: per-data-file overrides. The structural comment columns are set from samples.tsv
# (fraction identifier there, label and technical replicate per row) and are refused here.
RUN_KEY = "data file"
RUN_STRUCTURAL = {"comment[data file]", "comment[label]", "comment[fraction identifier]",
                  "comment[technical replicate]"}


def parse_runs(header: list[str], rows: list[dict[str, str]]) -> dict[str, dict[str, str]]:
    """runs.tsv -> {data file: {column: value}}: values that differ between the runs of one source.

    One row per data file that needs them, keyed by 'data file'; every other column is a
    comment[...] column whose non-empty cell replaces the samples.tsv or technical.tsv value for
    that file only (collision energy per run, a second digest only on some runs). An empty cell
    keeps the inherited value. Sample properties (characteristics, factor values) belong to the
    source and are refused.
    """
    if RUN_KEY not in header:
        raise BuildError(f"runs.tsv: missing required column '{RUN_KEY}'")
    bad = [h for h in header if h != RUN_KEY and (not h.startswith("comment[") or h in RUN_STRUCTURAL)]
    if bad:
        raise BuildError(f"runs.tsv: only per-run comment[...] columns can vary by data file, got "
                         f"{', '.join(repr(b) for b in bad)}; sample properties go in samples.tsv, "
                         f"fractions in its 'fraction identifier' column")
    out: dict[str, dict[str, str]] = {}
    for n, r in enumerate(rows, start=2):
        f = r.get(RUN_KEY, "")
        if not f:
            raise BuildError(f"runs.tsv row {n}: '{RUN_KEY}' is empty")
        if f in out:
            raise BuildError(f"runs.tsv row {n}: data file '{f}' is listed twice")
        out[f] = {k: v for k, v in r.items() if k != RUN_KEY and k and v}
    return out


def check_runs(samples: list[Sample], runs: dict[str, dict[str, str]]) -> None:
    """Every runs.tsv data file is one samples.tsv lists, so no override is silently unused."""
    listed = {f for s in samples if s.source for f in s.files}
    unknown = sorted(set(runs) - listed)
    if unknown:
        raise BuildError(f"runs.tsv: data file(s) not in any samples.tsv row: {', '.join(unknown[:5])}"
                         f"{' ...' if len(unknown) > 5 else ''}")


def _split_multi(value: str) -> list[str]:
    return [v.strip() for v in value.split(MULTI_SEP) if v.strip()] or [""]


def _repeat_cell(vals: list[str], i: int, col, name: str, source: str) -> str:
    """Value for position i of a repeated column, refusing to leave a required cell empty.

    Which reserved word fills an unused position (e.g. no second digest on some runs) is a
    claim about the sample, so the table must state it ('X|not applicable'); build never picks one.
    """
    if i < len(vals):
        return vals[i]
    if col is not None and col.requirement == "required":
        raise BuildError(f"samples.tsv row '{source}': {name} is required and repeated "
                         f"{i + 1}+ times, but only {len(vals)} value(s) are given; write every "
                         f"position, using a reserved word where the column allows one")
    return ""


def is_channel(label: str) -> bool:
    return bool(CHANNEL_RE.match(label.strip()))


def check_files(samples: list[Sample], files: list[str]) -> None:
    known = set(files)
    owner: dict[str, str] = {}
    for s in samples:
        for f in s.files:
            if f not in known:
                raise BuildError(f"samples.tsv ('{s.source}'): file '{f}' is not in files.json")
            if not is_channel(s.label) and f in owner:
                raise BuildError(f"samples.tsv: file '{f}' is claimed by both '{owner[f]}' and '{s.source}'")
            owner[f] = s.source


def check_channels(samples: list[Sample]) -> None:
    multiplexed = [s for s in samples if is_channel(s.label)]
    if not multiplexed:
        return
    plex = sorted({s.label for s in multiplexed})
    per_run: dict[str, set[str]] = {}
    for s in multiplexed:
        for f in s.files:
            per_run.setdefault(f, set()).add(s.label)
    for run, channels in sorted(per_run.items()):
        missing = [c for c in plex if c not in channels]
        if missing:
            raise BuildError(
                f"channel map incomplete for run '{run}': no row for {', '.join(missing)}. "
                f"Add a row per missing channel (empty 'source name' marks it unused); build never fills a channel in.")


def check_coordinates(samples: list[Sample]) -> None:
    """(source name, biological replicate, technical replicate, fraction identifier) must be unique.

    Two rows of the same source with the same replicates would both number their files from
    fraction 1: that is two replicate runs written as if they were the same injection. The
    fix is the model's to make, so this refuses instead of renumbering."""
    seen: dict[tuple[str, str, int, int, str], str] = {}
    for s in samples:
        if not s.source:
            continue
        for f, k in zip(s.files, s.fraction_ids()):
            key = (s.source, s.values.get(BIO_REP, ""), s.technical_replicate, k, s.label)
            if key in seen:
                raise BuildError(
                    f"samples.tsv: two rows for source '{s.source}' share biological replicate "
                    f"'{key[1] or '-'}', technical replicate {s.technical_replicate} and fraction {k} "
                    f"(files '{seen[key]}' and '{f}'). Separate replicate runs need a different "
                    f"'{BIO_REP}' or 'technical replicate'; fractions of one injection go in one row's 'files'.")
            seen[key] = f


def _stem(name: str) -> str:
    return re.sub(r"\.(raw|d|wiff2?|mzml|mzxml|mgf|zip|gz)$", "", name, flags=re.I)


def expand(samples: list[Sample], technical: dict[str, list[str]], contract: Contract,
           runs: dict[str, dict[str, str]] | None = None) -> tuple[list[str], list[list[str]]]:
    runs = runs or {}
    spec = {c.name: c for c in contract.columns}
    contract_names = [c.name for c in contract.columns]
    # technical.tsv keys the declared templates do not define are kept, not dropped: an extra
    # characteristics[...] or factor value[...] joins the samples' extra columns of its kind,
    # anything else follows the contract's columns
    extra_tech = sorted(k for k, v in technical.items() if k not in spec and any(v))
    for name in extra_tech:
        if len(technical[name]) > 1:
            raise BuildError(f"technical.tsv: {name} is not a column of the declared templates, so it "
                             f"takes one value, got {len(technical[name])} ('{MULTI_SEP}'-separated); "
                             f"refusing to drop any")
    extra_char = sorted({k for s in samples for k in s.values
                         if k.startswith("characteristics[") and k not in spec}
                        | {k for k in extra_tech if k.startswith("characteristics[")})
    extra_comment = [k for k in extra_tech if not k.startswith(("characteristics[", "factor value["))]
    extra_fv = sorted({k for s in samples for k in s.values if k.startswith("factor value[")}
                      | {k for k in extra_tech if k.startswith("factor value[")})
    # Structural columns populated directly by expand() (fixed) are always in use when the
    # active contract includes them, even if a newer sdrf-pipelines template marks them
    # recommended/optional rather than required (e.g. comment[technical replicate]).
    # The technical replicate is the exception: SDRF 2.0.0 forbids a placeholder 1, so it is in use only when given.
    always_filled = {"source name", "assay name", *(RUN_STRUCTURAL - {TECH_REP})} | (
        {"technology type"} if contract.technology_type else set()
    )
    used = (always_filled
            | {k for s in samples for k, v in s.values.items() if v}
            | {k for k, v in technical.items() if any(v)}
            | {k for r in runs.values() for k in r}
            | ({TECH_REP} if any(s.technical_given for s in samples) else set()))
    if any(s.technical_given for s in samples) and not all(s.technical_given for s in samples if s.source):
        raise BuildError("samples.tsv: some rows give a 'technical replicate' and others do not; SDRF 2.0.0 needs a value on "
                         "every row once the column is present, and a placeholder 1 is not allowed. Fill it on every row or on none.")
    unknown_run_cols = sorted({k for r in runs.values() for k in r} - set(spec))
    if unknown_run_cols:
        raise BuildError(f"runs.tsv: {', '.join(unknown_run_cols)} is not a column of the "
                         f"declared templates")
    # header: contract order; optional columns only when something fills them; extra characteristics
    # after the contract's; factor values last; 'multiple' columns repeated per value
    header: list[str] = []
    repeat: set[str] = set()
    for name in contract_names:
        col = spec[name]
        if name == "comment[sdrf template]":
            header += [name] * len(contract.templates)
            continue
        if col.requirement != "required" and name not in used:
            continue
        if name in technical and len(technical[name]) > 1 and not (col.multiple or name in REPEATABLE):
            raise BuildError(f"technical.tsv: {name} takes one value, got {len(technical[name])} "
                             f"('{MULTI_SEP}'-separated); refusing to drop any")
        if col.multiple or name in REPEATABLE:
            # one column per value: as many as technical.tsv or any samples.tsv row ('|'-separated) gives
            n = max([len(technical.get(name, []))]
                    + [len(_split_multi(s.values[name])) for s in samples if s.values.get(name)]
                    + [len(_split_multi(r[name])) for r in runs.values() if r.get(name)])
            repeat.add(name)
            header += [name] * max(n, 1)
        else:
            header.append(name)
    last_char = max((i for i, h in enumerate(header) if h.startswith("characteristics[")), default=0)
    header[last_char + 1:last_char + 1] = extra_char
    header += extra_comment
    header += extra_fv
    rows: list[list[str]] = []
    template_cells = [f"NT={t};VV=v{contract.versions[t]}" for t in contract.templates]
    for s in samples:
        if not s.source:  # explicitly unused channel
            continue
        for k, f in zip(s.fraction_ids(), s.files):
            # a runs.tsv value for this data file wins over the source's own and technical.tsv
            values = {**s.values, **runs.get(f, {})}
            fixed = {
                "source name": s.source,
                # one assay per data file: the channels of a multiplexed run share it, and
                # comment[label] tells them apart (spec: "Uniqueness constraints")
                "assay name": s.assay or _stem(f),
                "comment[data file]": f,
                "comment[label]": s.label,
                "comment[fraction identifier]": str(k),
                TECH_REP: str(s.technical_replicate) if s.technical_given else "",
            }
            if contract.technology_type and not values.get("technology type") \
                    and not technical.get("technology type", [""])[0]:
                fixed["technology type"] = contract.technology_type
            row: list[str] = []
            multi_i: dict[str, int] = {}
            tmpl_i = 0
            for h in header:
                if h == "comment[sdrf template]":
                    row.append(template_cells[tmpl_i])
                    tmpl_i += 1
                elif h in fixed:
                    row.append(fixed[h])
                elif h in repeat and (values.get(h) or h in technical):
                    # a row's (or run's) own value wins over technical.tsv; its '|' parts fill the repeated
                    # columns in order, and a column past its last part stays empty (never invented)
                    i = multi_i.get(h, 0)
                    multi_i[h] = i + 1
                    vals = _split_multi(values[h]) if values.get(h) else technical[h]
                    row.append(_repeat_cell(vals, i, spec.get(h), h, s.source))
                elif values.get(h):
                    row.append(values[h])
                elif h in technical:
                    i = multi_i.get(h, 0)
                    multi_i[h] = i + 1
                    vals = technical[h]
                    row.append(vals[i] if i < len(vals) else "")
                else:
                    col = spec.get(h)
                    row.append("not available" if (col and col.requirement == "required"
                                                   and col.allow_not_available) else "")
            rows.append(row)
    return header, rows


def write_sdrf(header: list[str], rows: list[list[str]], path: str | Path) -> None:
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh, delimiter="\t", lineterminator="\n", quoting=csv.QUOTE_NONE, escapechar="\\")
        w.writerow(header)
        w.writerows(rows)


def build(samples_path, technical_path, files_path, templates: list[str], out_path,
          runs_path=None) -> int:
    contract = template_contract(templates)
    header, rows = read_table(samples_path)
    samples = parse_samples(header, rows)
    technical = parse_technical(read_table(technical_path)[1]) if technical_path else {}
    runs = parse_runs(*read_table(runs_path)) if runs_path else {}
    files = json.loads(Path(files_path).read_text())
    if isinstance(files, dict):
        files = files.get("files", [])
    check_files(samples, list(files))
    check_channels(samples)
    check_coordinates(samples)
    check_runs(samples, runs)
    h, r = expand(samples, technical, contract, runs)
    write_sdrf(h, r, out_path)
    print(f"wrote {out_path}: {len(r)} rows x {len(h)} columns")
    return 0
