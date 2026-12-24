"""Organism-part curation rules of the sdrf-annotated-datasets corpus.

The SDRF specification accepts `not available` in characteristics[organism part]. The curated corpus does not: the
value is found from the paper, the repository record or the supplement, or the SDRF goes to manual curation. These
rules check that policy; they are not specification checks.

  - `not available`, empty, `cell culture`, `cell`, `cells`, `cell line` and `primary cell` are blockers.
  - `not applicable` passes only where no anatomical part exists: a unicellular or microbial organism, a metagenome,
    or synthetic material (characteristics[material type]). Where the organism cannot be classified it is a warning.
  - `multicellular organism` (UBERON:0000468) is a blocker on a unicellular organism: the term requires more than one
    cell.
  - A cell-line row (characteristics[cell line] holds a line) takes the tissue of origin of the line: the primary
    tissue, also for a line taken from a metastasis (MCF-7: breast; the metastatic site, pleural effusion, goes to
    characteristics[sampling site]). A cell-type or culture term on such a row (`thyroid cancer cell`, `HeLa cells`,
    `cultured cells`) is a blocker.
  - A cell line found in the curated cell-line database: a blocked value gets the database's tissue of origin, as an
    UBERON label, as the suggestion; a different anatomical value is a warning (the authors may give a more precise
    site).

Organisms are classified by NCBITaxon lineage (kind_from_lineage).
"""

from __future__ import annotations

import csv
import re
from collections import OrderedDict
from pathlib import Path
from typing import Protocol

from tools.cellline_db import uberon_organism_part
from tools.findings import BLOCKER, WARNING, Finding
from tools.sdrf_parser import SDRFFile, parse_sdrf

RULE = "organism-part"
COLUMN = "characteristics[organism part]"

MULTICELLULAR = "multicellular"
UNICELLULAR = "unicellular"
METAGENOME = "metagenome"

BLOCKED = {"not available", "", "cell culture", "cell", "cells", "cell line", "primary cell", "culture medium",
           "cell suspension culture"}
WHOLE_MULTICELLULAR = "multicellular organism"
# A cell-type or culture phrase: `thyroid cancer cell`, `epithelial cells`, `cultured cells`, `cell line`.
_CELL_TERM = re.compile(r"\bcells?\b(?! layer)|\bcultur(?:e|ed)\b")

# NCBITaxon clades. A lineage is the set of taxon ids from the root to the organism.
_METAGENOMES = {408169, 256318}  # "metagenomes", "metagenome"
_MULTICELLULAR_CLADES = {
    33208,   # Metazoa
    3193,    # Embryophyta (land plants)
    147538,  # Pezizomycotina (filamentous ascomycetes)
    5302,    # Agaricomycotina (mushrooms)
    2870,    # Phaeophyceae (brown algae)
    2806,    # Florideophyceae (red seaweeds)
    2797,    # Bangiophyceae (Porphyra, Pyropia)
    33103,   # Ulvophyceae (green seaweeds)
}
# Yeast clades inside a multicellular clade
_UNICELLULAR_EXCEPTIONS = {
    155616,  # Tremellomycetes (Cryptococcus), in Agaricomycotina
}
_UNICELLULAR_ROOTS = {2, 2157, 10239, 2759}  # Bacteria, Archaea, Viruses, other Eukaryota


def kind_from_lineage(lineage: set[int]) -> str | None:
    """MULTICELLULAR, UNICELLULAR or METAGENOME for an NCBITaxon lineage, None if it cannot be told.

    Eukaryotes outside the multicellular clades (yeasts, apicomplexans, trypanosomes, Chlamydomonas, diatoms) count as
    unicellular; viruses too, as they have no anatomy.
    """
    if lineage & _METAGENOMES:
        return METAGENOME
    if lineage & _MULTICELLULAR_CLADES and not lineage & _UNICELLULAR_EXCEPTIONS:
        return MULTICELLULAR
    if lineage & _UNICELLULAR_ROOTS:
        return UNICELLULAR
    return None


class Taxonomy(Protocol):
    def kind(self, organism: str) -> str | None: ...


class StaticTaxonomy:
    """Organism kinds from a fixed {lower-case name: kind} table; any name containing 'metagenome' is a metagenome."""

    def __init__(self, kinds: dict[str, str]):
        self.kinds = {k.strip().lower(): v for k, v in kinds.items()}

    def kind(self, organism: str) -> str | None:
        name = organism.strip().lower()
        if "metagenome" in name:
            return METAGENOME
        return self.kinds.get(name)


DEFAULT_KINDS_PATH = Path(__file__).resolve().parent.parent / "data" / "organism-kinds.tsv"


def load_kinds(path: Path = DEFAULT_KINDS_PATH) -> dict[str, str]:
    """{organism name: kind} from the offline table (organism, ncbitaxon, kind)."""
    with path.open(encoding="utf-8") as handle:
        return {row["organism"]: row["kind"] for row in csv.DictReader(handle, delimiter="\t")}


class OLSTaxonomy:
    """Kinds from the offline table, then from the NCBITaxon lineage in OLS. A failed lookup gives None."""

    def __init__(self, client=None, offline: StaticTaxonomy | None = None):
        self.client = client
        self.offline = offline or StaticTaxonomy({})
        self._cache: dict[str, str | None] = {}

    def kind(self, organism: str) -> str | None:
        known = self.offline.kind(organism)
        if known or self.client is None or not organism.strip():
            return known
        name = organism.strip().lower()
        if name not in self._cache:
            self._cache[name] = self._lookup(organism.strip())
        return self._cache[name]

    def _lookup(self, organism: str) -> str | None:
        try:
            hits = self.client.search_term(organism, ontology_id="ncbitaxon", exact=True, rows=1)
            accession = hits[0].short_form.replace("_", ":", 1) if hits else ""  # /search gives NCBITaxon_562
            if not accession.startswith("NCBITaxon:"):
                return None
            return kind_from_lineage(self.client.get_ancestor_ids(accession))
        except Exception:  # noqa: BLE001 - an unreachable OLS leaves the organism unclassified
            return None


def default_taxonomy(offline_only: bool = False) -> OLSTaxonomy:
    """The offline table, backed by OLS unless offline_only."""
    from tools.ols_client import OLSClient  # noqa: PLC0415 - requests only when used

    return OLSTaxonomy(None if offline_only else OLSClient(), offline=StaticTaxonomy(load_kinds()))


def _name(cell: str) -> str:
    """The term name of a cell, NT=<name>;AC=<accession> or a bare name."""
    match = re.search(r"NT=([^;]*)", cell, flags=re.I)
    return (match.group(1) if match else cell).strip()


def _first(sdrf: SDRFFile, row: dict[str, str], name: str, raw: bool = False) -> str:
    keys = sdrf.all_keys_for_name(name)
    cell = row.get(keys[0], "") if keys else ""
    return cell.strip() if raw else _name(cell)


def check_organism_part(source, taxonomy: Taxonomy, celllines=None) -> list[Finding]:
    """Findings for every characteristics[organism part] column of an SDRF (a path or its text)."""
    sdrf = source if isinstance(source, SDRFFile) else parse_sdrf(source)
    keys = sdrf.all_keys_for_name(COLUMN)
    if not keys:
        return [Finding(RULE, BLOCKER, f"The SDRF has no {COLUMN} column.", column=COLUMN)]

    grouped: OrderedDict[tuple, Finding] = OrderedDict()
    lines: dict[str, tuple[str | None, set[str], str]] = {}  # one cell-line lookup per distinct cell

    def add(level: str, message: str, row: int, suggestion: str | None = None) -> None:
        finding = grouped.setdefault((level, message, suggestion), Finding(RULE, level, message, [], COLUMN, suggestion))
        if row not in finding.rows:
            finding.rows.append(row)

    for number, row in enumerate(sdrf.rows, start=1):
        organism = _first(sdrf, row, "characteristics[organism]")
        material = _first(sdrf, row, "characteristics[material type]").lower()
        line_cell = _first(sdrf, row, "characteristics[cell line]", raw=True)
        line = _name(line_cell)
        if line_cell not in lines:
            lines[line_cell] = _cell_line(celllines, line_cell)
        origin, line_names, table_value = lines[line_cell]
        is_line = line.lower() not in ("", "not available", "not applicable")
        for key in keys:
            value = _name(row.get(key, ""))
            low = value.lower()
            if low in BLOCKED or any(_names_line(low, name) for name in {line, *line_names}):
                if origin:
                    add(BLOCKER, f"`{value or 'empty'}` is not an organism part; cell line {line} comes from "
                        f"{origin} (Cellosaurus).", number, origin)
                else:
                    add(BLOCKER, f"`{value or 'empty'}` is not an organism part: find the tissue or fluid in the paper, "
                        "the repository record or the supplement, or send the SDRF to manual curation.", number)
            elif is_line and _CELL_TERM.search(low):
                hint = f"cell line {line} comes from {origin} (Cellosaurus)." if origin else (
                    f"give the tissue of origin of cell line {line} (Cellosaurus, the paper or the supplement).")
                add(BLOCKER, f"`{value}` is a cell type or culture term, not an organism part; it belongs in "
                    f"characteristics[cell type]. On a cell-line row the organism part is the tissue of origin: {hint}",
                    number, origin)
            elif low == "not applicable":
                if material == "synthetic":
                    continue
                kind = taxonomy.kind(organism)
                if kind == MULTICELLULAR and origin:
                    add(BLOCKER, f"`not applicable` on cell line {line}: the organism part is its tissue of origin, "
                        f"{origin} (Cellosaurus).", number, origin)
                elif kind == MULTICELLULAR:
                    add(BLOCKER, f"`not applicable` on {organism}, a multicellular organism: give the anatomical part, "
                        "or `multicellular organism` for whole organisms.", number)
                elif kind is None:
                    add(WARNING, f"`not applicable` could not be verified: the organism `{organism}` could not be "
                        "classified as unicellular or multicellular.", number)
            elif low == WHOLE_MULTICELLULAR:
                if taxonomy.kind(organism) == UNICELLULAR:
                    add(BLOCKER, f"`multicellular organism` on {organism}, a unicellular organism: use `not applicable`.",
                        number)
            elif origin and not _same_place(low, origin) and not (table_value and _same_place(low, table_value)):
                add(WARNING, f"`{value}` differs from the tissue of origin of cell line {line}, {origin} "
                    "(Cellosaurus); keep it only if the paper gives a more precise site of the primary tissue. A "
                    "metastatic site goes to characteristics[sampling site].", number, origin)
    return list(grouped.values())


def _cell_line(celllines, cell: str) -> tuple[str | None, set[str], str]:
    """(tissue of origin as an UBERON label, names, lower-cased table value) of the database entry for an exact or
    synonym match, else (None, set(), "").

    The table value is kept so that a row using it (`soft tissue` for HT-1080) is not warned about as a different
    place from its UBERON label (`connective tissue`).

    The whole cell goes to the database, which prefers the accession of `NT=<alias>;AC=CVCL_...` to a local alias.
    """
    if not celllines or not cell or _name(cell).lower() in ("not available", "not applicable"):
        return None, set(), ""
    match = celllines.find(cell)
    if match.entry is None or match.match_type not in ("exact", "synonym"):
        return None, set(), ""
    entry = match.entry
    names = {n for n in (entry.cell_line, entry.cellosaurus_name, *entry.synonyms) if n and n != "not available"}
    term = uberon_organism_part(entry.organism_part)
    table_value = (entry.organism_part or "").strip().lower()
    if table_value == "not available":
        table_value = ""
    return (term[0] if term else None), names, table_value


def _names_line(value: str, line: str) -> bool:
    """An organism part that is the cell line's own name, with or without `cell`/`cells`: `HeLa cell` for HeLa."""
    if not line or line.lower() in ("not available", "not applicable"):
        return False
    key = lambda text: re.sub(r"[^a-z0-9]", "", re.sub(r"\s+cells?$", "", text.lower()))  # noqa: E731
    return bool(key(value)) and key(value) == key(line)


def _same_place(value: str, origin: str) -> bool:
    """Labels that name the same place, one inside the other: `uterine cervix` and `cervix`."""
    return value == origin or origin in value or value in origin
