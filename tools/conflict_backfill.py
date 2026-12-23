"""Backfill structured `conflict` entries into evidence manifests that describe source disagreements in prose.

Three stages; only the first and the last are code, because only reading the prose can say what each source gave:

1. ``candidates``: list the claims whose evidence (or a limitation or uncertainty naming the claim's column)
   describes a disagreement, as a JSON-lines worklist, with the rule the column's class suggests.
2. proposals: an agent reads each candidate and writes one JSON line per candidate, either
   ``{"decision": "none"}`` or ``{"decision": "conflict", "conflict": {...}}``
   (skills/sdrf-annotate/references/conflict-backfill.md).
3. ``apply``: check each proposal and write the patched manifests to an output directory (or, with
   ``--in-place``, over the originals). A proposal is refused when its claim moved or already has a conflict,
   when an observed value does not occur in the manifest's own text (the claim's value and evidence, the
   limitations and the uncertainties), when it cites a source the manifest does not define, or when the patched
   manifest has a schema error the original did not have. Nothing else in the manifest changes, apart from adding
   a source to the claim's source_ids when an observation needs it and the text names it, or describes it next
   to the value by a word that fits no other source. A hand-formatted file gets the entries inserted into its
   text rather than being re-serialized.

The SDRF is never touched, so artifact_sha256 still matches and `sdrf-tools provenance check` passes as before.
Stdlib only.
"""

from __future__ import annotations

import json
import re
import sys
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from tools.json_schema import (
    CONFLICT_RULES,
    _conflict_errors,
    _fold,
    _header,
    _location_columns,
    load_schema,
    manifest_errors,
    manifest_warnings,
    schema_errors,
)

DISAGREEMENT = re.compile(r"\b(disagree\w*|contradict\w*|conflict\w*|discrepan\w*|inconsisten\w*)\b", re.IGNORECASE)
NEGATED = re.compile(r"\b(no|not|without|nor|never)\s+(\w+\s+)?$", re.IGNORECASE)
BOM = b"\xef\xbb\xbf"

# Column-name fragments -> the rule their class follows (gather-context.md, Weighing the sources and 1.6). The label
# column is left out on purpose: its reagent and plex are `search`, its channel map is `design`.
RULE_BY_COLUMN = (
    ("instrument", "acquisition"), ("collision energy", "acquisition"), ("dissociation method", "acquisition"),
    ("data acquisition method", "acquisition"), ("ms2 mass analyzer", "acquisition"),
    ("modification parameters", "search"), ("precursor mass tolerance", "search"),
    ("fragment mass tolerance", "search"),
    ("cleavage agent", "preparation"),
    ("organism part", "sample"), ("organism", "sample"), ("cell type", "sample"), ("cell line", "sample"),
    ("disease", "sample"), ("sex", "sample"), ("age", "sample"), ("developmental stage", "sample"),
    ("ethnicity", "sample"), ("individual", "sample"),
    ("source name", "design"), ("biological replicate", "design"), ("technical replicate", "design"),
    ("fraction identifier", "design"), ("factor value", "design"), ("data file", "design"),
)


class BackfillError(ValueError):
    """Unreadable input."""


def suggested_rule(column: str) -> str | None:
    folded = _fold(column)
    if "factor value" in folded:
        return "design"
    inner = folded.split("[", 1)[1].rstrip("]") if "[" in folded else folded
    for fragment, rule in RULE_BY_COLUMN:
        if re.search(rf"\b{re.escape(fragment)}\b", inner):
            return rule
    return None


def _disagrees(text: str) -> bool:
    """A disagreement word that is not negated ('no conflict', 'not inconsistent')."""
    return any(not NEGATED.search(text[max(0, m.start() - 30):m.start()]) for m in DISAGREEMENT.finditer(text))


class _File:
    """A manifest as bytes on disk: its JSON, and the BOM, line ending and trailing whitespace to write back."""

    def __init__(self, path: Path):
        try:
            raw = path.read_bytes()
        except (OSError, ValueError) as e:  # ValueError: e.g. an embedded null byte in the path
            raise BackfillError(f"cannot read {path}: {e}") from e
        self.raw = raw
        self.bom = raw.startswith(BOM)
        try:
            text = raw[len(BOM):].decode("utf-8") if self.bom else raw.decode("utf-8")
        except UnicodeDecodeError as e:
            raise BackfillError(f"cannot read {path}: {e}") from e
        self.newline = "\r\n" if "\r\n" in text else "\n"
        # Mixed line endings cannot be written back as they were: layout() then reports a hand-formatted file.
        self.mixed = "\r\n" in text and "\n" in text.replace("\r\n", "")
        self.text = text.replace("\r\n", "\n")
        try:
            self.manifest = json.loads(self.text)
        except ValueError as e:
            raise BackfillError(f"cannot read {path}: {e}") from e
        if not isinstance(self.manifest, dict) or not isinstance(self.manifest.get("claims"), list):
            raise BackfillError(f"{path} is not an evidence manifest (no claims list)")

    def layout(self) -> tuple[int | None, bool] | None:
        """The json.dumps settings (indent, ensure_ascii) that reproduce the file, so that a backfill diff shows
        only the added conflicts; None for a hand-formatted file no setting reproduces, or mixed line endings."""
        if self.mixed:
            return None
        body = self.text.rstrip()
        # An ASCII-only file matches both; keep it ASCII, so a new non-ASCII note is escaped as the producer did.
        order = (True, False) if body.isascii() else (False, True)
        for indent in (2, 1, 4, None):
            for ensure_ascii in order:
                if json.dumps(self.manifest, indent=indent, ensure_ascii=ensure_ascii) == body:
                    return indent, ensure_ascii
        return None

    def dump(self, manifest: dict[str, Any], changed: Iterable[int] = (), reformat: bool = False) -> bytes:
        """The patched file. A file json.dumps reproduces is dumped with its settings; any other is spliced: the
        new entries go into the original text, so a hand-formatted file keeps its layout. reformat re-indents a
        file the splice cannot handle (mixed line endings, a layout it fails on) with 2 spaces instead of refusing
        it."""
        layout = self.layout()
        if layout is not None:
            text = json.dumps(manifest, indent=layout[0], ensure_ascii=layout[1]) + self.text[len(self.text.rstrip()):]
        else:
            try:
                if self.mixed:
                    raise BackfillError("mixed line endings: writing would rewrite the whole file "
                                        "(pass --allow-reformat to accept that)")
                text = _splice(self.text, self.manifest, manifest, changed)
            except BackfillError:
                if not reformat:
                    raise
                text = json.dumps(manifest, indent=2, ensure_ascii=False) + self.text[len(self.text.rstrip()):]
        return (BOM if self.bom else b"") + text.replace("\n", self.newline).encode("utf-8")


_WS = re.compile(r"[ \t\n\r]*")
_DECODER = json.JSONDecoder()


def _scan(text: str, i: int) -> tuple[int, tuple[int, int, Any]]:
    """Parse the JSON value at text[i:]; return (end, node). A node is (start, end, members): members is a dict of
    key -> node for an object, a list of nodes for an array, None for a scalar. Positions index the text."""
    i = _WS.match(text, i).end()
    start, char = i, text[i:i + 1]
    if char not in ("{", "["):
        _, end = _DECODER.raw_decode(text, i)
        return end, (start, end, None)
    close = "}" if char == "{" else "]"
    members: Any = {} if char == "{" else []
    i = _WS.match(text, i + 1).end()
    if text[i:i + 1] == close:
        return i + 1, (start, i + 1, members)
    while True:
        if char == "{":
            if text[i:i + 1] != '"':
                raise ValueError(f"expected a key at {i}")
            key, i = json.decoder.scanstring(text, i + 1)
            i = _WS.match(text, i).end()
            if text[i:i + 1] != ":":
                raise ValueError(f"expected ':' at {i}")
            i, node = _scan(text, i + 1)
            members[key] = node
        else:
            i, node = _scan(text, i)
            members.append(node)
        i = _WS.match(text, i).end()
        if text[i:i + 1] == ",":
            i = _WS.match(text, i + 1).end()
        elif text[i:i + 1] == close:
            return i + 1, (start, i + 1, members)
        else:
            raise ValueError(f"expected ',' or {close!r} at {i}")


def _line_indent(text: str, position: int) -> str:
    line = text[text.rfind("\n", 0, position) + 1:position]
    return line[:len(line) - len(line.lstrip(" \t"))]


def _splice(text: str, before: dict[str, Any], after: dict[str, Any], changed: Iterable[int]) -> str:
    """Insert each changed claim's new conflict (and its added source ids) into the original text, in the layout of
    the surrounding lines, and check that the result parses to exactly the patched manifest."""
    ensure_ascii = text.isascii()
    try:
        _, (_, _, root) = _scan(text, 0)
        claims = root["claims"][2]
        edits: list[tuple[int, int, str]] = []
        for index in changed:
            old, new = before["claims"][index], after["claims"][index]
            start, _, members = claims[index]
            added = new["source_ids"][len(old["source_ids"]):]
            if added:
                a_start, a_end, items = members["source_ids"]
                if not items:
                    edits.append((a_start, a_end, json.dumps(new["source_ids"], ensure_ascii=ensure_ascii)))
                else:
                    if len(items) > 1:  # copy the separator: whitespace, comma, whitespace ('\n  , ' too)
                        pre, _, post = text[items[-2][1]:items[-1][0]].partition(",")
                    else:
                        lead = text[a_start + 1:items[0][0]]
                        pre, post = "", lead if "\n" in lead else " "
                    edits.append((items[-1][1], items[-1][1],
                                  "".join(pre + "," + post + json.dumps(v, ensure_ascii=ensure_ascii) for v in added)))
            first_key = text[start + 1:].lstrip()
            gap = text[start + 1:len(text) - len(first_key)]
            last_end = max(node[1] for node in members.values())
            if "\n" in gap:
                own, inner = _line_indent(text, start), gap.rsplit("\n", 1)[1]
                unit = inner[len(own):] if inner.startswith(own) and len(inner) > len(own) else "  "
                value = json.dumps(new["conflict"], indent=unit, ensure_ascii=ensure_ascii).replace("\n", "\n" + inner)
            else:
                gap, value = " ", json.dumps(new["conflict"], ensure_ascii=ensure_ascii)
            edits.append((last_end, last_end, f",{gap}\"conflict\": {value}"))
        for e_start, e_end, insert in sorted(edits, key=lambda e: (e[0], e[1]), reverse=True):
            text = text[:e_start] + insert + text[e_end:]
        result = json.loads(text)
    except (ValueError, KeyError, IndexError, TypeError) as e:
        raise BackfillError(f"cannot insert into the hand-formatted file ({e}); pass --allow-reformat") from e
    if result != after:
        raise BackfillError("inserting into the hand-formatted file did not give the patched manifest; "
                            "pass --allow-reformat")
    return text


def _texts(entries: Any) -> list[str]:
    if not isinstance(entries, list):
        return []
    return [entry if isinstance(entry, str) else json.dumps(entry, ensure_ascii=False) for entry in entries]


def _pattern(needle: str) -> re.Pattern[str]:
    """The folded needle as a whole token: not inside a longer word, and not inside a longer number ('10 Da' is not
    in '0.10 Da', '10' is not in '10.5 ppm'). A number keeps its sign and exponent: '20 °C' is not in '-20 °C',
    '5 ppm' is not in '1e+5 ppm'."""
    signed = r"(?<![-+\u2212])(?<![eE])" if needle[:1].isdigit() else ""
    return re.compile(rf"(?<![\w\[])(?<!\d[.,])(?<!\w[-/]){signed}{re.escape(needle)}(?![\w\]])(?![.,]\d)(?![-/]\w)")


def _token(needle: str, haystack: str) -> bool:
    """Whether the folded needle occurs in the folded haystack as a whole token (_pattern)."""
    needle = _fold(needle)
    return bool(needle) and _pattern(needle).search(_fold(haystack)) is not None


def _token_spans(needle: str, folded: str) -> list[tuple[int, int]]:
    needle = _fold(needle)
    return [m.span() for m in _pattern(needle).finditer(folded)] if needle else []


def _sources(manifest: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """sources[] by id, skipping malformed entries (sources null, an entry not an object, an id not a string)."""
    entries = manifest.get("sources")
    if not isinstance(entries, list):
        return {}
    return {s["id"]: s for s in entries if isinstance(s, dict) and isinstance(s.get("id"), str)}


# How manifests refer to a source without its id: words for its class, decided by the tokens of the source's kind
# (a free-text field: 'publication', 'repository', 'raw-file', 'search-output', 'search-parameters', ...), and the
# repository a record belongs to. A word attributes a value only when it fits exactly one of the manifest's sources
# and is the source mention nearest to the value (_attribute).
ALIASES_BY_KIND = (
    ("publication", ("paper", "manuscript", "publication", "article", "methods", "preprint")),
    ("preprint", ("paper", "manuscript", "preprint")),
    ("repository", ("record", "deposit", "submission", "dropdown", "submitter")),
    ("record", ("record", "deposit", "submission", "dropdown", "submitter")),
    ("deposit", ("record", "deposit", "submission", "dropdown", "submitter")),
    ("raw", ("raw header", "raw headers", "raw file", "raw files", "instrument method")),
    ("search", ("search output", "search results", "parameter file")),
    ("parameter", ("parameter file",)),
)
REPOSITORIES = ("pride", "iprox", "massive", "jpost", "panorama")
# A file name in a source's location ('report.log.txt', 'evidence/pride.json', 'mqpar.xml'); web pages are left out.
FILE_NAME = re.compile(r"[\w.+-]*\w\.(?:txt|json|xml|log|tsv|csv|pdf|xlsx?|docx?|zip|mzid|mztab|pepxml|params?|cfg)\b",
                       re.IGNORECASE)
# Words for a search-result format, from the extension of a file name in the location ('the set-1 mzid').
FORMAT_WORDS = {"mzid": ("mzid", "mzidentml"), "pepxml": ("pepxml",), "pep.xml": ("pepxml",), "mztab": ("mztab",)}
FILE_LIST = re.compile(r"file[-_ ]?list|(?<![a-z])files(?![a-z])", re.IGNORECASE)
# A location that is a file list: a /files endpoint or a listing, not one that only mentions 'the RAW files'.
LIST_LOCATION = re.compile(r"/files(?:/all)?/?(?:[\s)?#]|$)|file[-_ ]?list", re.IGNORECASE)


def _aliases(source: dict[str, Any]) -> set[str]:
    """Words that name this source in prose: the file names in its location and their search-result format, its
    class words, and for a repository record the repository's name. A file list ('pride-files', 'deposit-file-list',
    a location in files.json or at /files) or another file that is not a raw file ('deposited-file') is not the
    record, so it gets no class words."""
    location = str(source.get("location", ""))
    files = set(FILE_NAME.findall(location))
    kind, ident = str(source.get("kind", "")).lower(), str(source.get("id", "")).lower()
    tokens = [t for t in re.split(r"[^a-z]+", kind) if t]
    if FILE_LIST.search(kind) or FILE_LIST.search(ident) or LIST_LOCATION.search(location) \
            or any(FILE_LIST.search(f) for f in files) or ("file" in tokens and "raw" not in tokens):
        return files
    names = set(files)
    for name in files:
        lower = name.lower()
        names |= {w for ext, words in FORMAT_WORDS.items() if lower.endswith("." + ext) for w in words}
    if "supplement" not in kind and "supplementary" not in tokens:
        for fragment, words in ALIASES_BY_KIND:
            # 'deposit' only as a whole token: 'deposited search result' is no record.
            if any(t == fragment if fragment == "deposit" else t.startswith(fragment) for t in tokens):
                names |= set(words)
                if fragment in ("repository", "record", "deposit"):
                    names |= {r for r in REPOSITORIES if r in ident or r in location.lower()}
    return names


def _sentences(text: str) -> list[str]:
    return [s for s in re.split(r"(?<=[.;!?])\s+|\n+", text) if s.strip()]


NEGATION = re.compile(r"\b(not|no|never|nor|unlike|without|except|neither|instead of|rather than|correct\w*|revis\w*|"
                      r"replac\w*|updat\w*|chang\w*|amend\w*|wrong\w*|cit\w*|reus\w*|et al|and|or|but|while|whereas|vs|"
                      r"versus)\b|n't\b")
# Words that refer to some source although they are no alias of the manifest's sources: in the value's clause they
# make it contested, so an unknown source cannot hand its value to a known one.
OTHER_SOURCES = ("author", "authors", "submitter", "submitters", "supplement", "supplementary", "table",
                 "proteomexchange", "spreadsheet", "sheet", "figure", "reviewer", "annotator", "curator", "study",
                 "studies", "dataset", "datasets", "et al")
SUBJECT_NEGATION = re.compile(r"\b(no|not|never|neither|nor|none|without)\b")
# An accession or DOI in the value's clause that is not in the target source's location is another source.
ACCESSION = re.compile(r"\b(?:pxd|msv|ipx|pmc|pmid|rpxd|jpst)\s*:?\s*\d{4,}|\b10\.\d{4,}/\S+", re.IGNORECASE)


def _accession(text: str) -> str:
    """An accession or DOI compared whole: case, spaces and the colon after the prefix do not count."""
    return re.sub(r"[\s:]", "", text).casefold().rstrip(".,;)")


def _attribute(sources: dict[str, dict[str, Any]], source_id: str, value: str, parts: list[str]) -> str | None:
    """The word by which the prose attributes value to the source, or None. Each part (evidence, a limitation, an
    uncertainty) is split into sentences, and each sentence into clauses at commas, semicolons and colons, on its
    own. In a clause holding the value, every mention of a source (an id, a file name from a location, a class
    word, a word such as 'authors' or 'Table' that refers to some source) must be a word that fits this source and
    no other; the nearest one must come before the value, with no negation, correction or coordinator ('and',
    'while', 'but') in between. 'PRIDE lists X while the publication is silent', 'PRIDE reports 33 runs (paper
    Table 1: 32)', 'PRIDE, unlike the paper, lists 32', 'the paper does not report 33' and 'Supplementary Table
    S2 gives 33 and the paper 32' give nothing to the paper."""
    owners: dict[str, set[str]] = {}
    for k, s in sources.items():
        for w in {k, *_aliases(s)}:
            if w.strip():
                for form in {_fold(w), _fold(w) + "s"} if w[-1:].isalpha() else {_fold(w)}:
                    owners.setdefault(form, set()).add(k)
    for w in (*OTHER_SOURCES, *REPOSITORIES):  # 'iProX reports 33' with no iProX source is still a source
        owners.setdefault(w, {"?"})
    own_ids = {_accession(a) for a in ACCESSION.findall(str(sources[source_id].get("location", "")))}

    def within(inner: tuple[int, int], outer: list[tuple[int, int]]) -> bool:
        return any(o[0] <= inner[0] and inner[1] <= o[1] and o != inner for o in outer)

    for part in parts:
        for sentence in _sentences(part):
            for clause in re.split(r"[,;:]\s", sentence + " "):
                folded = _fold(clause)
                values = _token_spans(value, folded)
                if not values:
                    continue
                if any(_accession(a) not in own_ids for a in ACCESSION.findall(clause)):
                    continue
                mentions = [(span, word) for word in owners for span in _token_spans(word, folded)]
                # 'header' inside 'raw header' is one mention, not two
                spans = [m for m, _ in mentions]
                mentions = [(m, w) for m, w in mentions if not within(m, spans)]
                inside = [w for m, w in mentions if any(v[0] <= m[0] and m[1] <= v[1] for v in values)]
                if any(owners[w] != {source_id} for w in inside):
                    continue  # the value itself names another source ('PRIDE lists 32')
                outside = [(m, w) for m, w in mentions if not any(v[0] <= m[0] and m[1] <= v[1] for v in values)]
                if not outside or any(owners[w] != {source_id} for _, w in outside):
                    continue
                for v_start, _ in values:
                    before = [(m, w) for m, w in outside if m[1] <= v_start]
                    if not before:
                        continue
                    _, word = max(before, key=lambda mw: mw[0][1])
                    # From the first mention on: 'the publication does not identify it in its Methods as X'
                    first_start, first_end = min(m for m, _ in before)
                    # ... and before it: 'No publication reports X'
                    if not NEGATION.search(folded[first_end:v_start]) \
                            and not SUBJECT_NEGATION.search(folded[:first_start]):
                        return word
    return None


def _names(text: str, columns: list[str]) -> bool:
    """Whether the text names one of the columns as a whole token (headers compared without inner spaces)."""
    return any(_token(_header(column), _header(text)) for column in columns if column.strip())


def manifest_files(paths: Iterable[str | Path]) -> list[Path]:
    found: list[Path] = []
    for path in map(Path, paths):
        found.extend(sorted(path.rglob("*.evidence.json")) if path.is_dir() else [path])
    return found


def _related(manifest: dict[str, Any], claim: dict[str, Any]) -> tuple[list[str], list[str]]:
    columns = _location_columns(claim)
    limitations = [t for t in _texts(manifest.get("limitations")) if _disagrees(t) and _names(t, columns)]
    uncertainties = [t for t in _texts(manifest.get("uncertainties")) if _disagrees(t) and _names(t, columns)]
    return limitations, uncertainties


def candidates(paths: Iterable[str | Path], warnings: list[str] | None = None) -> list[dict[str, Any]]:
    """One worklist item per claim whose disagreement is described only in prose. An unreadable manifest is
    skipped, with a line in `warnings`."""
    items: list[dict[str, Any]] = []
    for path in manifest_files(paths):
        try:
            manifest = _File(path).manifest
        except BackfillError as e:
            if warnings is not None:
                warnings.append(str(e))
            continue
        sources = list(_sources(manifest).values())
        for index, claim in enumerate(manifest["claims"]):
            if not isinstance(claim, dict) or "conflict" in claim or not isinstance(claim.get("location"), str):
                continue
            evidence = claim.get("evidence") if isinstance(claim.get("evidence"), str) else ""
            try:
                limitations, uncertainties = _related(manifest, claim)
                rules = {suggested_rule(column) for column in _location_columns(claim)} - {None}
            except (KeyError, TypeError, AttributeError) as e:
                if warnings is not None:
                    warnings.append(f"{path} claims[{index}]: malformed claim ({type(e).__name__}: {e})")
                continue
            if not (_disagrees(evidence) or limitations or uncertainties):
                continue
            items.append({
                "manifest": str(path),
                "dataset": manifest.get("dataset"),
                "claim_index": index,
                "claim_id": claim.get("id"),
                "location": claim["location"],
                "value": claim.get("value"),
                "source_ids": claim.get("source_ids"),
                "sources": [{k: s.get(k) for k in ("id", "kind", "location")} for s in sources],
                "evidence": evidence,
                "locators": claim.get("locators", {}),
                "limitations": limitations,
                "uncertainties": uncertainties,
                "suggested_rule": rules.pop() if len(rules) == 1 else None,
                "claim_sha256": claim_digest(claim),
            })
    return items


def claim_digest(claim: Any) -> str:
    """SHA-256 of the claim as the worklist saw it (canonical JSON), so apply can tell that it changed since."""
    import hashlib

    return hashlib.sha256(json.dumps(claim, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()


def _conflict_schema() -> dict[str, Any]:
    return load_schema("evidence-manifest")["properties"]["claims"]["items"]["properties"]["conflict"]


def _check(manifest: dict[str, Any], claim: dict[str, Any], conflict: dict[str, Any],
           attributed: dict[str, str] | None = None) -> tuple[str | None, list[str]]:
    """(reason to refuse, source ids to add to the claim). The conflict is checked on its own, so the checks
    run even when the manifest already fails validation for another reason. A source added because the prose
    describes it rather than naming it goes into attributed (source id -> the describing word)."""
    attributed = {} if attributed is None else attributed
    errors = schema_errors(_conflict_schema(), conflict, "conflict")
    if errors:
        return "; ".join(errors), []
    if not isinstance(claim.get("value"), str) or not isinstance(claim.get("source_ids"), list):
        return "the claim has no string value or no source_ids list", []
    observations = conflict["observations"]
    if len({_fold(o["value"]) for o in observations}) < 2:
        return "the observations do not disagree (fewer than 2 distinct values): decide 'none'", []
    sources = _sources(manifest)
    limitations, uncertainties = _related(manifest, claim)
    # The text an observation may come from: what the worklist showed for this claim.
    locators = claim.get("locators") if isinstance(claim.get("locators"), dict) else {}
    prose = " ".join([str(claim.get("evidence", "")), *(str(v) for v in locators.values()),
                      *limitations, *uncertainties])
    added: list[str] = []
    for i, observation in enumerate(conflict["observations"]):
        source_id, value = observation["source_id"], observation["value"]
        if source_id not in sources:
            return f"observations[{i}].source_id {source_id!a} is not in sources[].id", []
        winner = _fold(value) == _fold(claim["value"]) == _fold(conflict["chosen"])
        if not winner and not (_token(value, prose) and (len(_fold(value)) >= 2 or value.strip().isdigit())):
            return (f"observations[{i}].value {value!a} is not a whole token of the claim's evidence, locators or "
                    "the prose naming its column"), []
        if source_id not in claim["source_ids"]:
            named = [source_id, str(sources[source_id].get("location", ""))]
            if not any(_token(name, prose) for name in named if name.strip()):
                word = _attribute(sources, source_id, value,
                                  [str(claim.get("evidence", "")), *limitations, *uncertainties])
                if word is None:
                    return (f"observations[{i}] cites {source_id!a}, which the claim does not cite, and no sentence "
                            "of its text names it or describes it (by a word fitting no other source) next to the "
                            "value"), []
                attributed[source_id] = word
            if source_id not in added:
                added.append(source_id)
    patched = {**claim, "source_ids": [*claim["source_ids"], *added], "conflict": conflict}
    errors = _conflict_errors({"claims": [patched]})
    if errors:
        return "; ".join(e.replace("claims[0].", "") for e in errors), []
    if conflict.get("rule") not in CONFLICT_RULES:
        return f"rule {conflict.get('rule')!a} is not one of: {', '.join(CONFLICT_RULES)}", []
    rejected = {(r["source_id"], _fold(r["value"])) for r in conflict.get("rejected", [])}
    kept = [o for o in observations if (o["source_id"], _fold(o["value"])) not in rejected]
    if conflict["status"] == "resolved" and not kept:
        return "status resolved but every observation is rejected: no source gives the chosen value", []
    for o in kept:
        if conflict["status"] == "resolved" and o["source_id"] not in claim["source_ids"]:
            return (f"the kept observation from {o['source_id']!a} must come from a source the claim already cites "
                    "as supporting its value"), []
    return None, added


def _write(target: Path, data: bytes) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    temp = target.with_name(f".{target.name}.backfill.tmp")
    temp.write_bytes(data)
    temp.replace(target)


def apply(proposals: Iterable[dict[str, Any]], out_dir: str | Path | None = None, root: str | Path | None = None,
          in_place: bool = False, allow_reformat: bool = False, allow_invalid: bool = False) -> dict[str, Any]:
    """Apply proposals; return a report. Every manifest must be an *.evidence.json under root (default: the
    current directory). With out_dir, patched manifests are written under it at their path relative to root; with
    in_place, over the originals (through a temporary file). A hand-formatted manifest json.dumps cannot reproduce
    gets the new entries spliced into its text; one with mixed line endings is refused unless allow_reformat (it
    would be rewritten with indent 2). A manifest that already fails
    `manifest_errors` is refused unless allow_invalid: a pull request that touches it would fail the datasets
    repository's provenance gate, and the conflict warnings stay silent on it. Problems with one manifest or one
    proposal are refusals in the report; nothing aborts the batch."""
    if (out_dir is None) == (not in_place):
        raise BackfillError("give exactly one of out_dir or in_place")
    root_path = Path(root).resolve() if root else Path.cwd().resolve()
    if out_dir is not None and Path(out_dir).resolve() == root_path:
        raise BackfillError("--out-dir is the root itself: that overwrites the originals; use --in-place for that")
    report: dict[str, Any] = {"applied": [], "refused": [], "no_conflict": 0, "written": []}
    by_manifest: dict[Path, list[dict[str, Any]]] = {}
    for proposal in proposals:
        name = proposal.get("manifest")
        if not isinstance(name, str) or not name.endswith(".evidence.json"):
            report["refused"].append({"manifest": name, "claim_index": proposal.get("claim_index"),
                                      "reason": "manifest must be the path of an *.evidence.json file"})
            continue
        try:
            resolved = Path(name).resolve()
        except (OSError, ValueError) as e:
            report["refused"].append({"manifest": name, "claim_index": proposal.get("claim_index"),
                                      "reason": f"invalid manifest path: {e}"})
            continue
        by_manifest.setdefault(resolved, []).append(proposal)
    for path, items in sorted(by_manifest.items()):
        def refuse_all(reason: str, path: Path = path, items: list[dict[str, Any]] = items) -> None:
            report["refused"].extend({"manifest": str(path), "claim_index": p.get("claim_index"), "reason": reason}
                                     for p in items if p.get("decision") != "none")
            report["no_conflict"] += sum(1 for p in items if p.get("decision") == "none")

        if not path.is_relative_to(root_path):
            refuse_all(f"not under the root {root_path} (pass --root)")
            continue
        try:
            file = _File(path)
        except BackfillError as e:
            refuse_all(str(e))
            continue
        manifest = file.manifest
        before = set(manifest_errors(manifest))
        if before and not allow_invalid:
            refuse_all(f"the manifest already fails validation ({min(before)}"
                       + (f", and {len(before) - 1} more" if len(before) > 1 else "")
                       + "): fix it first, or pass --allow-invalid")
            continue
        changed: list[dict[str, Any]] = []
        for proposal in items:
            index = proposal.get("claim_index")
            where = {"manifest": str(path), "claim_index": index}
            if proposal.get("decision") == "none":
                report["no_conflict"] += 1
                continue

            def refuse(reason: str, where: dict[str, Any] = where) -> None:
                report["refused"].append({**where, "reason": reason})

            if proposal.get("decision") != "conflict" or not isinstance(proposal.get("conflict"), dict):
                refuse("decision must be 'none' or 'conflict' with a conflict object")
                continue
            if type(index) is not int or not 0 <= index < len(manifest["claims"]):
                refuse("claim_index is not a claim of this manifest")
                continue
            claim = manifest["claims"][index]
            if not isinstance(proposal.get("location"), str) or not isinstance(claim, dict) \
                    or claim.get("location") != proposal.get("location"):
                refuse("the claim at claim_index has another location: the manifest changed since the worklist")
                continue
            if "claim_sha256" in proposal and proposal["claim_sha256"] != claim_digest(claim):
                refuse("the claim changed since the worklist (claim_sha256 differs): write the proposal again")
                continue
            if "conflict" in claim:
                refuse("the claim already has a conflict (or two proposals name it)")
                continue
            attributed: dict[str, str] = {}
            try:
                reason, added = _check(manifest, claim, proposal["conflict"], attributed)
            except (KeyError, TypeError, AttributeError) as e:
                reason, added = f"malformed claim ({type(e).__name__}: {e})", []
            if reason:
                refuse(reason)
                continue
            patched = {**claim, "conflict": proposal["conflict"]}
            if added:
                patched["source_ids"] = [*claim["source_ids"], *added]
            trial = {**manifest, "claims": [*manifest["claims"][:index], patched, *manifest["claims"][index + 1:]]}
            new_errors = sorted(set(manifest_errors(trial)) - before)
            if new_errors:
                refuse("the patched manifest has new schema errors: " + "; ".join(new_errors))
                continue
            manifest = trial
            entry = {**where, "location": claim["location"], "rule": proposal["conflict"].get("rule"),
                     "status": proposal["conflict"].get("status")}
            if added:
                entry["added_source_ids"] = added
            if attributed:
                entry["attributed"] = attributed
            changed.append(entry)
        if not changed:
            continue
        warnings = [w for w in manifest_warnings(manifest)
                    if any(w.startswith(f"claims[{c['claim_index']}].conflict") for c in changed)]
        out_root = Path(out_dir).resolve() if out_dir is not None else None
        target = path if in_place else out_root / path.relative_to(root_path)
        try:
            if in_place and path.read_bytes() != file.raw:
                raise OSError("the file changed while the batch ran; nothing written, run apply again")
            if out_root is not None and not target.parent.resolve().is_relative_to(out_root):
                raise OSError(f"{target.parent} leads outside --out-dir (a linked directory?)")
            _write(target, file.dump(manifest, [c["claim_index"] for c in changed], reformat=allow_reformat))
        except (OSError, BackfillError) as e:
            report["refused"].extend({**{k: c[k] for k in ("manifest", "claim_index")},
                                      "reason": f"cannot write {target}: {e}"} for c in changed)
            continue
        report["applied"].extend(changed)
        report["written"].append({"path": str(target), "warnings": warnings})
        # Listed on their own: schema-check warns on an unresolved conflict only when its column is not flagged.
        report.setdefault("unresolved", []).extend(c for c in changed if c.get("status") == "unresolved")
    return report


def _read_jsonl(path: str) -> list[dict[str, Any]]:
    try:
        text = sys.stdin.read() if path == "-" else Path(path).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as e:
        raise BackfillError(f"cannot read {path}: {e}") from e
    items = []
    for number, line in enumerate(text.splitlines(), 1):
        if line.strip():
            try:
                item = json.loads(line)
            except ValueError as e:
                raise BackfillError(f"{path} line {number}: {e}") from e
            if not isinstance(item, dict):
                raise BackfillError(f"{path} line {number}: a proposal must be a JSON object")
            items.append(item)
    return items


def run_cli(argv: list[str] | None = None) -> int:
    """Exit 0: done; 1: some proposals were refused (the rest is written); 2: unusable input, nothing written."""
    import argparse

    parser = argparse.ArgumentParser(prog="sdrf-tools conflict-backfill", description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    c = sub.add_parser("candidates", help="Write the worklist (JSON lines) of claims with a disagreement in prose")
    c.add_argument("paths", nargs="+", help="Evidence manifests or directories to search")
    a = sub.add_parser("apply", help="Check proposals and write the patched manifests")
    a.add_argument("proposals", help="Proposals, JSON lines ('-' for stdin)")
    target = a.add_mutually_exclusive_group(required=True)
    target.add_argument("--out-dir", help="Write patched manifests here, at their path relative to --root")
    target.add_argument("--in-place", action="store_true", help="Overwrite the original manifests")
    a.add_argument("--root", default=None,
                   help="Only manifests under this directory are written; --out-dir mirrors paths from here "
                        "(default: the current directory)")
    a.add_argument("--allow-reformat", action="store_true",
                   help="Re-indent with 2 spaces a manifest the entries cannot be inserted into (mixed line endings)")
    a.add_argument("--allow-invalid", action="store_true",
                   help="Also write manifests that already fail validation (their PR would fail the provenance gate)")
    args = parser.parse_args(argv)
    if args.command == "candidates":
        warnings: list[str] = []
        for item in candidates(args.paths, warnings):
            print(json.dumps(item, ensure_ascii=False))
        for warning in warnings:
            print(f"warning: skipped {warning}", file=sys.stderr)
        return 1 if warnings else 0
    try:
        proposals = _read_jsonl(args.proposals)
        report = apply(proposals, out_dir=args.out_dir, root=args.root, in_place=args.in_place,
                       allow_reformat=args.allow_reformat, allow_invalid=args.allow_invalid)
    except BackfillError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    print(json.dumps({"applied": len(report["applied"]), "refused": len(report["refused"]),
                      "no_conflict": report["no_conflict"], "manifests_written": len(report["written"]),
                      "unresolved": len(report.get("unresolved", []))}))
    for item in report["refused"]:
        print(f"refused: {item['manifest']} claims[{item['claim_index']}]: {item['reason']}", file=sys.stderr)
    for item in report["written"]:
        for warning in item["warnings"]:
            print(f"warning: {item['path']}: {warning}", file=sys.stderr)
    for item in report["applied"]:
        for source_id, word in item.get("attributed", {}).items():
            print(f"attributed: {item['manifest']} claims[{item['claim_index']}]: {source_id!r} by the word "
                  f"{word!r} (spot-check this)", file=sys.stderr)
    for item in report.get("unresolved", []):
        print(f"unresolved: {item['manifest']} claims[{item['claim_index']}] {item['location']}: for a person or "
              "a re-annotation", file=sys.stderr)
    return 1 if report["refused"] else 0
