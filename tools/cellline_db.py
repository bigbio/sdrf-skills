"""Cell line metadata database and annotation enrichment.

Provides offline cell line lookup from the curated cl-annotations-db.tsv
database. Integrates with the Cellosaurus REST API for live verification.

Ported from bigbio/sdrf-cellline-metadata-db (annotator.py + cl_db.py),
rewritten to use stdlib only (no pandas, spacy, or sklearn).
"""

from __future__ import annotations

import csv
import difflib
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

# ---------------------------------------------------------------------------
# Database schema
# ---------------------------------------------------------------------------

DB_COLUMNS = [
    "cell line",
    "cellosaurus name",
    "cellosaurus accession",
    "bto cell line",
    "organism",
    "organism part",
    "sampling site",
    "age",
    "developmental stage",
    "sex",
    "ancestry category",
    "disease",
    "cell type",
    "Material type",
    "synonyms",
    "curated",
]

# Columns we enrich into an SDRF row
ENRICHMENT_COLUMNS = [
    "cellosaurus name",
    "cellosaurus accession",
    "bto cell line",
    "organism",
    "organism part",
    "sampling site",
    "age",
    "developmental stage",
    "sex",
    "ancestry category",
    "disease",
    "cell type",
]

# Default data directory
_DATA_DIR = Path(__file__).parent.parent / "data"
DEFAULT_DB_PATH = _DATA_DIR / "cl-annotations-db.tsv"
DEFAULT_SYNONYMS_PATH = _DATA_DIR / "ai-synonyms.tsv"


# ---------------------------------------------------------------------------
# Data structures
# ---------------------------------------------------------------------------

#: UBERON term (label, accession) for each tissue of origin the curated table writes. The table uses
#: cancer-registry site names ("Haematopoietic and Lymphoid", "Soft Tissue", "Cervix"); SDRF wants UBERON labels.
#: "Soft Tissue" has no UBERON class: soft-tissue sarcomas arise in connective tissue.
UBERON_ORGANISM_PART: dict[str, tuple[str, str]] = {
    "adrenal gland": ("adrenal gland", "UBERON:0002369"),
    "alveolar ridge": ("alveolar ridge", "UBERON:0004103"),
    "alveolar ridgey": ("alveolar ridge", "UBERON:0004103"),
    "ascites": ("ascitic fluid", "UBERON:0007795"),
    "biliary tract": ("biliary tree", "UBERON:0001173"),
    "bladder": ("urinary bladder", "UBERON:0001255"),
    "blood": ("blood", "UBERON:0000178"),
    "bone": ("bone element", "UBERON:0001474"),
    "bone marrow": ("bone marrow", "UBERON:0002371"),
    "brain": ("brain", "UBERON:0000955"),
    "breast": ("breast", "UBERON:0000310"),
    "cerebrospinal fluid": ("cerebrospinal fluid", "UBERON:0001359"),
    "cervix": ("uterine cervix", "UBERON:0000002"),
    "chest": ("chest", "UBERON:0001443"),
    "colon": ("colon", "UBERON:0001155"),
    "endometrium": ("endometrium", "UBERON:0001295"),
    "esophagus": ("esophagus", "UBERON:0001043"),
    "eye": ("eye", "UBERON:0000970"),
    "haematopoietic and lymphoid": ("hemolymphoid system", "UBERON:0002193"),
    "head and neck": ("craniocervical region", "UBERON:0007811"),
    "kidney": ("kidney", "UBERON:0002113"),
    "large intestine": ("large intestine", "UBERON:0000059"),
    "larynx": ("larynx", "UBERON:0001737"),
    "liver": ("liver", "UBERON:0002107"),
    "lung": ("lung", "UBERON:0002048"),
    "mouth": ("mouth", "UBERON:0000165"),
    "muscle": ("muscle organ", "UBERON:0001630"),
    "ovary": ("ovary", "UBERON:0000992"),
    "pancreas": ("pancreas", "UBERON:0001264"),
    "peripheral nervous system": ("peripheral nervous system", "UBERON:0000010"),
    "peritoneum": ("peritoneum", "UBERON:0002358"),
    "placenta": ("placenta", "UBERON:0001987"),
    "pleural effusion": ("pleural effusion", "UBERON:0000175"),
    "prostate": ("prostate gland", "UBERON:0002367"),
    "prostate gland": ("prostate gland", "UBERON:0002367"),
    "right humerus": ("humerus", "UBERON:0000976"),
    "skin": ("skin of body", "UBERON:0002097"),
    "small intestine": ("small intestine", "UBERON:0002108"),
    "soft tissue": ("connective tissue", "UBERON:0002384"),
    "stomach": ("stomach", "UBERON:0000945"),
    "testis": ("testis", "UBERON:0000473"),
    "thorax": ("thoracic segment of trunk", "UBERON:0000915"),
    "thyroid": ("thyroid gland", "UBERON:0002046"),
    "uterus": ("uterus", "UBERON:0000995"),
    "vulva": ("mammalian vulva", "UBERON:0000997"),
}

#: Tissue-of-origin values that say nothing: no organism part can be derived from them.
NO_TISSUE = {"", "not available", "not applicable", "unknown"}


def uberon_organism_part(value: str) -> tuple[str, str | None] | None:
    """(UBERON label, accession) for a tissue of origin from the cell-line table, None for a placeholder.

    A value outside UBERON_ORGANISM_PART comes back lower-cased with no accession: look it up in OLS before writing it.
    """
    low = (value or "").strip().lower()
    if low in NO_TISSUE:
        return None
    return UBERON_ORGANISM_PART.get(low, (low, None))


#: Cellosaurus accession, e.g. CVCL_0030. An exact identifier: no similar one is ever suggested.
ACCESSION_RE = re.compile(r"CVCL_[A-Z0-9]+", re.I)


@dataclass
class CellLineEntry:
    """A single cell line record from the database."""
    cell_line: str
    cellosaurus_name: str = "not available"
    cellosaurus_accession: str = "not available"
    bto_cell_line: str = "not available"
    organism: str = "not available"
    organism_part: str = "not available"
    sampling_site: str = "not available"
    age: str = "not available"
    developmental_stage: str = "not available"
    sex: str = "not available"
    ancestry_category: str = "not available"
    disease: str = "not available"
    cell_type: str = "not available"
    material_type: str = "cell"
    synonyms: list[str] = field(default_factory=list)
    curated: str = "not curated"

    @classmethod
    def from_row(cls, row: dict[str, str]) -> CellLineEntry:
        """Create from a TSV row dict."""
        syns = row.get("synonyms", "")
        syn_list = [s.strip() for s in syns.split(";") if s.strip()] if syns else []
        return cls(
            cell_line=row.get("cell line", "").strip(),
            cellosaurus_name=row.get("cellosaurus name", "not available").strip(),
            cellosaurus_accession=row.get("cellosaurus accession", "not available").strip(),
            bto_cell_line=row.get("bto cell line", "not available").strip(),
            organism=row.get("organism", "not available").strip(),
            organism_part=row.get("organism part", "not available").strip(),
            sampling_site=row.get("sampling site", "not available").strip(),
            age=row.get("age", "not available").strip(),
            developmental_stage=row.get("developmental stage", "not available").strip(),
            sex=row.get("sex", "not available").strip(),
            ancestry_category=row.get("ancestry category", "not available").strip(),
            disease=row.get("disease", "not available").strip(),
            cell_type=row.get("cell type", "not available").strip(),
            material_type=row.get("Material type", "cell").strip(),
            synonyms=syn_list,
            curated=row.get("curated", "not curated").strip(),
        )

    @property
    def tissue_of_origin(self) -> str | None:
        """UBERON label of the line's primary tissue, the value for characteristics[organism part]; None if unknown."""
        term = uberon_organism_part(self.organism_part)
        return term[0] if term else None

    def all_names(self) -> list[str]:
        """Return all known names for this cell line (for matching)."""
        names = [self.cell_line]
        if self.cellosaurus_name != "not available":
            names.append(self.cellosaurus_name)
        if self.cellosaurus_accession != "not available":
            names.append(self.cellosaurus_accession)
        names.extend(self.synonyms)
        return names

    def to_enrichment_dict(self) -> dict[str, str]:
        """Return metadata columns suitable for SDRF enrichment."""
        return {
            "cellosaurus name": self.cellosaurus_name,
            "cellosaurus accession": self.cellosaurus_accession,
            "bto cell line": self.bto_cell_line,
            "organism": self.organism,
            "organism part": self.tissue_of_origin or "not available",
            "sampling site": self.sampling_site,
            "age": self.age,
            "developmental stage": self.developmental_stage,
            "sex": self.sex,
            "ancestry category": self.ancestry_category,
            "disease": self.disease,
            "cell type": self.cell_type,
        }


@dataclass
class MatchResult:
    """Result of looking up a cell line."""
    query: str
    entry: CellLineEntry | None
    match_type: str = ""  # "exact", "synonym", "prefix", "none"
    confidence: float = 0.0
    matched_name: str = ""
    #: Without a match: the line with the closest name. Most often another line; for a person to judge.
    suggestion: str = ""


def suggestion_text(result: MatchResult) -> str:
    """What to add to "not found": the line with the closest name, with the warning that it is most often another one."""
    if not result.suggestion:
        return ""
    return (f". The closest name belongs to {result.suggestion}, which is another line unless '{result.query}' is a "
            "misspelling: look the name up in Cellosaurus")


@dataclass
class AnnotationReport:
    """Report from annotating an SDRF with cell line metadata."""
    total_rows: int = 0
    matched: int = 0
    unmatched: int = 0
    match_details: list[MatchResult] = field(default_factory=list)

    def summary(self) -> str:
        lines = [
            "Cell Line Annotation Report",
            f"  Total rows: {self.total_rows}",
            f"  Matched: {self.matched}",
            f"  Unmatched: {self.unmatched}",
        ]
        if self.match_details:
            by_type: dict[str, int] = {}
            for m in self.match_details:
                by_type[m.match_type] = by_type.get(m.match_type, 0) + 1
            lines.append("  Match types:")
            for t, c in sorted(by_type.items()):
                lines.append(f"    {t}: {c}")

        unmatched = [m for m in self.match_details if m.match_type == "none"]
        if unmatched:
            lines.append(f"  Unmatched cell lines:")
            for m in unmatched[:10]:
                closest = f" (closest name: {m.suggestion}; most often another line)" if m.suggestion else ""
                lines.append(f"    - {m.query}{closest}")
            if len(unmatched) > 10:
                lines.append(f"    ... and {len(unmatched) - 10} more")

        return "\n".join(lines)


# ---------------------------------------------------------------------------
# Database loading
# ---------------------------------------------------------------------------

class CellLineDatabase:
    """In-memory cell line metadata database."""

    def __init__(self):
        self.entries: dict[str, CellLineEntry] = {}  # keyed by cell_line name
        self._index: dict[str, str] = {}  # normalized_name -> cell_line key
        self._literal: dict[str, str] = {}  # a line's own names as written, lower case -> cell_line key
        self._synonyms: dict[str, str] = {}  # AI synonym -> canonical name

    def load(
        self,
        db_path: str | Path = DEFAULT_DB_PATH,
        synonyms_path: str | Path | None = DEFAULT_SYNONYMS_PATH,
        curated_only: bool = True,
    ) -> None:
        """Load the cell line database from TSV files."""
        db_path = Path(db_path)
        if not db_path.exists():
            raise FileNotFoundError(
                f"Cell line database not found: {db_path}\n"
                "Download from: https://github.com/bigbio/sdrf-cellline-metadata-db"
            )

        with db_path.open(encoding="utf-8-sig") as f:
            reader = csv.DictReader(f, delimiter="\t")
            # Validate required columns
            required = {"cell line", "organism"}
            if reader.fieldnames and not required.issubset(set(reader.fieldnames)):
                missing = required - set(reader.fieldnames)
                raise ValueError(f"Cell line DB missing required columns: {missing}")
            for row in reader:
                if curated_only and row.get("curated", "").strip() != "curated":
                    continue
                entry = CellLineEntry.from_row(row)
                if entry.cell_line:
                    self.entries[entry.cell_line] = entry
                    # Build search index
                    for name in entry.all_names():
                        self._index[self._normalize(name)] = entry.cell_line
        # A line's own name beats the synonym of another line: "PC3" is PC-3, not JPC-3 (synonym PC-3).
        for entry in self.entries.values():
            for name in (entry.cell_line, entry.cellosaurus_name):
                if name != "not available":
                    self._index[self._normalize(name)] = entry.cell_line
                    self._literal.setdefault(name.strip().lower(), entry.cell_line)

        # The BTO name ("KG-1 cell") is what most SDRFs write; it gives way to every other name.
        for entry in self.entries.values():
            if entry.bto_cell_line not in ("", "not available"):
                self._index.setdefault(self._normalize(entry.bto_cell_line), entry.cell_line)
                self._literal.setdefault(entry.bto_cell_line.lower(), entry.cell_line)

        # Load AI synonyms
        if synonyms_path:
            syn_path = Path(synonyms_path)
            if syn_path.exists():
                with syn_path.open(encoding="utf-8-sig") as f:
                    reader = csv.DictReader(f, delimiter="\t")
                    for row in reader:
                        canonical = row.get("cell line", "").strip()
                        syns = row.get("synonyms", "")
                        if canonical and syns:
                            for syn in syns.split(";"):
                                syn = syn.strip()
                                if syn:
                                    self._synonyms[self._normalize(syn)] = canonical

    @staticmethod
    def _normalize(name: str) -> str:
        """Normalize a cell line name for matching."""
        return re.sub(r"[\s\-_]+", "", name.strip().lower())

    @staticmethod
    def _boundary_after(query: str, n: int) -> bool:
        """True when the first ``n`` normalised characters of ``query`` end at a separator."""
        seen = 0
        for i, ch in enumerate(query.strip()):
            if re.match(r"[\s\-_]", ch):
                continue
            if seen == n:
                return bool(re.match(r"[\s\-_/.(:]", query.strip()[i - 1]))
            seen += 1
        return False

    @staticmethod
    def _unwrap_query(query: str) -> tuple[str, bool]:
        """Return (what to look up, whether it is a Cellosaurus accession).

        SDRF writes a cell line as ``NT=<name>;AC=<accession>``. The accession identifies the line
        exactly, so it is preferred over the name, which may be a local alias. A bare accession is
        recognised too, so callers do not have to know which form they hold.
        """
        text = query.strip()
        pairs = dict(re.findall(r"(NT|AC)=([^;]*)", text, flags=re.I))
        accession = (pairs.get("AC") or pairs.get("ac") or "").strip()
        if accession:
            return accession, bool(ACCESSION_RE.fullmatch(accession))
        name = (pairs.get("NT") or pairs.get("nt") or "").strip()
        if name:
            return name, False
        return text, bool(ACCESSION_RE.fullmatch(text))

    @property
    def size(self) -> int:
        return len(self.entries)

    # ------------------------------------------------------------------
    # Lookup methods
    # ------------------------------------------------------------------

    def find(self, query: str) -> MatchResult:
        """Look up a cell line by name, accession, or synonym.

        Tries in order: exact match (names, also with "cell" after them, and synonyms), AI synonym, prefix (a known
        name plus more text after a separator, but not a number). A name that only resembles a known one is no match;
        the result then carries that line as `suggestion`. An SDRF cell carrying ``NT=<name>;AC=<accession>`` is
        unwrapped first -- see _unwrap_query.
        """
        if not query or query.lower() in ("not available", "not applicable"):
            return MatchResult(query=query, entry=None, match_type="none")

        query, is_accession = self._unwrap_query(query)
        norm = self._normalize(query)

        # 1. Exact match via index. A line's own name, as written, comes first: without separators "TT" is also T-T.
        #    SDRFs often write "TT cell".
        literal = query.strip().lower()
        bare = re.sub(r"\s+cells?$", "", literal)
        key = self._literal.get(literal) or self._literal.get(bare) or self._index.get(norm)
        if key:
            return MatchResult(
                query=query,
                entry=self.entries[key],
                match_type="exact",
                confidence=1.0,
                matched_name=key,
            )

        # 2. AI synonym match
        if norm in self._synonyms:
            canonical = self._synonyms[norm]
            norm_canonical = self._normalize(canonical)
            if norm_canonical in self._index:
                key = self._index[norm_canonical]
                return MatchResult(
                    query=query,
                    entry=self.entries[key],
                    match_type="synonym",
                    confidence=0.95,
                    matched_name=key,
                )

        # 3. Prefix match: the query is a known name followed, at a token boundary, by more text
        #    ("HeLa-GFP", "HEK293-T-REx" -> the line it starts with). A query that only starts a name
        #    ("BT54" for BT-549) or continues its last token ("Kasumi-10", "SNU-17") names another line,
        #    so it is not matched here; nor does one that goes on with a number ("HeLa 229", "HEL 299"), which is only
        #    suggested. Of two equally long names a line's own beats a synonym: "KG-1 GFP" is KG-1, not KG-1-C.
        #    The result is labelled "prefix", not "synonym".
        numbered = ""
        if len(norm) >= 4 and not is_accession:
            best = None
            for key, entry in self.entries.items():
                for name in entry.all_names():
                    norm_name = self._normalize(name)
                    if len(norm_name) >= 3 and len(norm) > len(norm_name) and norm.startswith(norm_name) \
                            and self._boundary_after(query, len(norm_name)):
                        rank = (len(norm_name), name in (entry.cell_line, entry.cellosaurus_name))
                        if best is None or rank > best[0]:
                            best = (rank, key, entry)
            if best is not None and re.match(r"\W*\d", norm[best[0][0]:]):
                numbered = best[1]
            elif best is not None:
                return MatchResult(
                    query=query,
                    entry=best[2],
                    match_type="prefix",
                    confidence=0.7,
                    matched_name=best[1],
                )

        # 4. No match. The closest name is a suggestion for a person, never an answer: of 285 names in published SDRFs
        #    that only resembled a name of this table, one was that line (HEL is not HeLa, H4 not SH-4).
        #    An accession gets no suggestion: CVCL_ ids are exact identifiers.
        close = [] if is_accession or numbered else difflib.get_close_matches(
            self._normalize(bare), list(self._index), n=1, cutoff=0.8)
        return MatchResult(query=query, entry=None, match_type="none",
                           suggestion=numbered or (self._index[close[0]] if close else ""))

    def find_all(self, queries: list[str]) -> list[MatchResult]:
        """Look up multiple cell lines. Caches results for repeated queries."""
        cache: dict[str, MatchResult] = {}
        results = []
        for q in queries:
            key = q.strip().lower()  # as written: TT and T-T are two lines
            if key not in cache:
                cache[key] = self.find(q)
            cached = cache[key]
            # Preserve the original query text for each result
            results.append(MatchResult(
                query=q,
                entry=cached.entry,
                match_type=cached.match_type,
                confidence=cached.confidence,
                matched_name=cached.matched_name,
                suggestion=cached.suggestion,
            ))
        return results


# ---------------------------------------------------------------------------
# SDRF annotation enrichment
# ---------------------------------------------------------------------------

def annotate_sdrf_celllines(
    sdrf_source: str | Path,
    db_path: str | Path = DEFAULT_DB_PATH,
    synonyms_path: str | Path | None = DEFAULT_SYNONYMS_PATH,
) -> tuple[str, AnnotationReport]:
    """Annotate an SDRF file with cell line metadata from the database.

    For each row with a characteristics[cell line] value, looks up the cell
    line in the database and produces an enriched output TSV with suggested
    metadata columns.

    Args:
        sdrf_source: Path to SDRF file or raw TSV content.
        db_path: Path to cl-annotations-db.tsv.
        synonyms_path: Path to ai-synonyms.tsv.

    Returns:
        Tuple of (enriched TSV content, AnnotationReport).
    """
    import io
    from tools.sdrf_parser import parse_sdrf

    sdrf = parse_sdrf(sdrf_source)
    report = AnnotationReport(total_rows=sdrf.n_rows)

    # Find the cell line column
    cl_col_key = None
    for i, col in enumerate(sdrf.columns):
        if col.col_type == "characteristics" and col.inner_name.lower() == "cell line":
            cl_col_key = sdrf.key_for_column(i)
            break

    if cl_col_key is None:
        report.unmatched = report.total_rows
        # No cell line column — return original content unchanged
        if isinstance(sdrf_source, Path) or (isinstance(sdrf_source, str) and Path(sdrf_source).is_file()):
            return Path(sdrf_source).read_text(encoding="utf-8-sig"), report
        return str(sdrf_source), report

    # Load database
    db = CellLineDatabase()
    db.load(db_path, synonyms_path)

    # Build output
    output = io.StringIO()
    writer = csv.writer(output, delimiter="\t", lineterminator="\n")

    # Header: original columns + enrichment columns
    enrichment_headers = [f"suggested[{col}]" for col in ENRICHMENT_COLUMNS]
    enrichment_headers.append("match_type")
    enrichment_headers.append("match_confidence")

    original_headers = [col.raw_name for col in sdrf.columns]
    writer.writerow(original_headers + enrichment_headers)

    # Process each row
    for row in sdrf.rows:
        cl_name = row.get(cl_col_key, "").strip()
        match = db.find(cl_name)
        report.match_details.append(match)

        if match.entry:
            report.matched += 1
            enrichment = match.entry.to_enrichment_dict()
        else:
            report.unmatched += 1
            enrichment = {col: "not available" for col in ENRICHMENT_COLUMNS}

        # Write original values
        row_values = [row.get(sdrf.key_for_column(i), "") for i in range(len(sdrf.columns))]
        # Add enrichment values
        row_values.extend([enrichment.get(col, "not available") for col in ENRICHMENT_COLUMNS])
        row_values.append(match.match_type)
        row_values.append(f"{match.confidence:.2f}")

        writer.writerow(row_values)

    return output.getvalue(), report


# ---------------------------------------------------------------------------
# Developmental stage estimation (from upstream)
# ---------------------------------------------------------------------------

def estimate_developmental_stage(age_string: str) -> str:
    """Estimate developmental stage from age string (e.g. '58Y' -> 'Adult')."""
    age_str = age_string.replace("Y", "").replace("y", "")
    if age_str.isdigit():
        age = int(age_str)
        if 0 <= age <= 2:
            return "Infant"
        elif 3 <= age < 12:
            return "Children"
        elif 12 <= age < 18:
            return "Juvenile"
        elif 18 <= age < 65:
            return "Adult"
        elif age >= 65:
            return "Elderly"
    return "not available"


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def organism_part_line(entry: CellLineEntry) -> str:
    """The lookup's organism-part line: UBERON label and accession of the tissue of origin, and the table's value."""
    term = uberon_organism_part(entry.organism_part)
    if term is None:
        return f"not available (table: {entry.organism_part or 'empty'})"
    label, accession = term
    shown = f"{label} ({accession})" if accession else f"{label} (no UBERON accession; look it up in OLS)"
    return shown if entry.organism_part.strip().lower() == label else f"{shown}, table: {entry.organism_part}"

def main(argv: list[str] | None = None) -> int:
    """CLI entry point for cell line database tools."""
    import argparse
    import sys

    parser = argparse.ArgumentParser(
        description="Cell line metadata lookup and SDRF annotation enrichment"
    )
    sub = parser.add_subparsers(dest="command", required=True)

    # lookup
    p = sub.add_parser("lookup", help="Look up a cell line in the database")
    p.add_argument("name", help="Cell line name (e.g. HeLa, MCF-7, CVCL_0030)")
    p.add_argument("--db", default=str(DEFAULT_DB_PATH))

    # annotate
    p = sub.add_parser("annotate", help="Annotate SDRF with cell line metadata")
    p.add_argument("sdrf_file", help="Path to .sdrf.tsv file")
    p.add_argument("-o", "--output", help="Output path for enriched TSV")
    p.add_argument("--db", default=str(DEFAULT_DB_PATH))

    # stats
    p = sub.add_parser("stats", help="Show database statistics")
    p.add_argument("--db", default=str(DEFAULT_DB_PATH))

    args = parser.parse_args(argv)

    if args.command == "lookup":
        db = CellLineDatabase()
        db.load(args.db)
        result = db.find(args.name)
        if result.entry:
            print(f"Cell line: {result.entry.cell_line}")
            print(f"Match type: {result.match_type} (confidence: {result.confidence:.2f})")
            print(f"Cellosaurus: {result.entry.cellosaurus_name} ({result.entry.cellosaurus_accession})")
            print(f"Organism: {result.entry.organism}")
            print(f"Disease: {result.entry.disease}")
            print(f"Organism part: {organism_part_line(result.entry)}")
            print(f"Sampling site: {result.entry.sampling_site}")
            print(f"Cell type: {result.entry.cell_type}")
            print(f"Age: {result.entry.age}")
            print(f"Sex: {result.entry.sex}")
            print(f"Synonyms: {'; '.join(result.entry.synonyms[:10])}")
        else:
            print(f"Cell line '{args.name}' not found in database" + suggestion_text(result))
            return 1

    elif args.command == "annotate":
        enriched, report = annotate_sdrf_celllines(args.sdrf_file, db_path=args.db)
        print(report.summary())
        if args.output:
            Path(args.output).write_text(enriched)
            print(f"\nEnriched SDRF written to: {args.output}")

    elif args.command == "stats":
        db = CellLineDatabase()
        db.load(args.db)
        organisms: dict[str, int] = {}
        diseases: dict[str, int] = {}
        for entry in db.entries.values():
            org = entry.organism
            organisms[org] = organisms.get(org, 0) + 1
            dis = entry.disease
            diseases[dis] = diseases.get(dis, 0) + 1

        print("Cell Line Database Statistics")
        print(f"  Total entries: {db.size}")
        print(f"  Index size: {len(db._index)} names")
        print(f"  AI synonyms: {len(db._synonyms)}")
        print("\n  Top organisms:")
        for org, count in sorted(organisms.items(), key=lambda x: -x[1])[:5]:
            print(f"    {org}: {count}")
        print("\n  Top diseases:")
        for dis, count in sorted(diseases.items(), key=lambda x: -x[1])[:5]:
            print(f"    {dis}: {count}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
