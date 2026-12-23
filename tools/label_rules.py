"""Labelling of an SDRF against the sources that can contradict it.

Moved from sdrf-agentic-annotator (bin/sdrf_label.py) so that the annotation skills and the pipeline share one check;
label_findings() returns it as tools.findings.Finding entries for `sdrf-tools rules`.

A study measured with TMT, iTRAQ or SILAC needs one row per file and channel and a labelling value
that names the reagent; writing `label free sample` for it collapses the design. Three sources can
contradict a label-free SDRF without reading the paper:
  modification  a TMT, iTRAQ or SILAC modification is listed in the SDRF itself;
  record        the PRIDE record's `quantificationMethods` or `identifiedPTMStrings` name the reagent;
  params        a deposited search-parameter file (MaxQuant mqpar.xml) sets isobaric labels or a
                SILAC multiplicity.
Free text of the record is not used: a method is often mentioned only to be contrasted. Dimethyl is a
label only where the source names a quantification method (the record's `quantificationMethods`, MaxQuant
`DimethLys`/`DimethNter` labels): in a modification list it is nearly always the methylation PTM. A generic
label such as `isotope labeling` is labelled without naming a reagent and is never compared.
The modification columns are also checked for cells a search engine misreads: a labelling reagent declared on the
protein N-terminus only (the reagents label every peptide after digestion), a protein terminus in both TA= and PP=,
and a channel term (AC=PRIDE:...) written as a modification.
The script never fails.
"""
import csv
import json
import re
import xml.etree.ElementTree as ET
from pathlib import Path

from tools.findings import BLOCKER, WARNING, Finding

SENTINELS = {"not available", "not applicable"}
CLASSES = (
    ("tmt", re.compile(r"tmt|tandem mass tag", re.I)),
    ("itraq", re.compile(r"itraq", re.I)),
    ("silac", re.compile(r"silac|label:(?:13c|15n|2h)|\b(?:lys|arg)\s?(?:4|6|8|10)\b", re.I)),
)
NAMES = {"tmt": "TMT", "itraq": "iTRAQ", "silac": "SILAC", "dimethyl": "dimethyl"}
DIMETHYL = re.compile(r"dimeth", re.I)
REAGENT = re.compile(r"tmt|itraq", re.I)
# a SILAC heavy or medium channel that does not name its isotopes (the converter then guesses them)
# a position (Protein/Any N-/C-term) written in TA= instead of PP=
TA_POSITION = re.compile(r"\b(protein|any) ([nc])-term", re.I)
BARE_SILAC = re.compile(r"^(?:NT=)?\s*SILAC (heavy|medium)\s*(?:;|$)", re.I)
LIMIT = 10
CHECK_IDS = frozenset({"label.channel-term", "label.reagent-protein-nterm", "label.reagent-position", "label.terminus-both",
                       "label.terminus-in-ta", "label.bare-silac", "label.label-free-but-labelled"})


def label_classes(text):
    return {name for name, rx in CLASSES if rx.search(text or "")}


def is_label_free(cell):
    v = (cell or "").strip().lower()
    return not v or "label free" in v or "label-free" in v or v in SENTINELS


def record_classes(record):
    """Labelling classes in the structured fields of a PRIDE record (a path or a dict)."""
    try:
        rec = json.loads(Path(record).read_text()) if not isinstance(record, dict) else record
        methods = [str(q.get("name", "")) if isinstance(q, dict) else str(q) for q in rec.get("quantificationMethods") or []]
        names = methods + [str(p.get("name", p)) if isinstance(p, dict) else str(p) for p in rec.get("identifiedPTMStrings") or []]
    except Exception:  # noqa: BLE001 - an unreadable record states nothing
        return set()
    # dimethyl only as a quantification method: as an identified PTM it is the methylation
    return label_classes(" ".join(names)) | ({"dimethyl"} if DIMETHYL.search(" ".join(methods)) else set())


def mqpar_classes(xml_bytes):
    """Labelling classes set in a MaxQuant mqpar.xml: isobaric labels (`IsobaricLabelInfo` of MaxQuant 1.6+, or strings),
    or SILAC or dimethyl states (`labelMods`, older `labels`) or a multiplicity above 1."""
    try:
        root = ET.fromstring(xml_bytes)
    except (ET.ParseError, LookupError):  # LookupError: an encoding Python does not know
        return set()
    found = set()
    for group in root.iter("parameterGroup"):
        iso = [s.text for s in group.findall("./isobaricLabels/string") if s.text and s.text.strip()]
        iso += [t.text for info in group.findall("./isobaricLabels/IsobaricLabelInfo")
                for t in (info.find("internalLabel"), info.find("terminalLabel")) if t is not None and t.text and t.text.strip()]
        if iso:
            found |= label_classes(" ".join(iso)) or {"tmt"}
        labels = [s.text for tag in ("labels", "labelMods") for s in group.findall(f"./{tag}/string") if s.text and s.text.strip()]
        mult = (group.findtext("multiplicity") or "1").strip()
        if any(DIMETHYL.search(x) for x in labels):
            found.add("dimethyl")
        elif labels or (mult.isdigit() and int(mult) > 1):
            found.add("silac")
    return found


MAX_PARAM_BYTES = 3_000_000
MQPAR = re.compile(r"(^|/)mqpar\.xml$", re.I)


def fetch_url(url):
    import urllib.request  # noqa: PLC0415 - only the network path needs it

    with urllib.request.urlopen(url.replace("ftp://", "http://"), timeout=60) as r:
        return r.read(MAX_PARAM_BYTES + 1)


def params_classes(files_json, fetch=fetch_url, limit=2):
    """Labelling classes set in the deposit's MaxQuant parameter files, read from evidence/files.json `urls`.

    At most `limit` files, each under 3 MB; a file that cannot be read states nothing."""
    try:
        urls = json.loads(Path(files_json).read_text()).get("urls") or {}
    except Exception:  # noqa: BLE001
        return set()
    found = set()
    for name, url in [(k, v) for k, v in urls.items() if MQPAR.search(k)][:limit]:
        try:
            data = fetch(url)
        except Exception:  # noqa: BLE001
            continue
        if len(data) <= MAX_PARAM_BYTES:
            found |= mqpar_classes(data)
    return found


def residues(ta):
    """The amino-acid sites of a TA= value, without the Unimod sites N-term/C-term or positions."""
    return [t.strip() for t in ta.split(",") if t.strip() and not re.search(r"[nc]-?term", t, re.I)]


def _read(sdrf):
    with open(sdrf, newline="", encoding="utf-8-sig", errors="replace") as fh:
        rows = list(csv.reader(fh, delimiter="\t"))
    head = [h.strip().lower() for h in rows[0]] if rows else []
    return head, rows[1:]


def problems(sdrf, record=None, params=None):
    """[(source, text)] where source is modification, record or params, for a label-free SDRF."""
    head, rows = _read(sdrf)
    li = [i for i, h in enumerate(head) if h == "comment[label]"]
    if not li or not rows:
        return []
    cells = [r[i] for r in rows for i in li if i < len(r)]
    if not all(is_label_free(c) for c in cells):
        return []
    mi = [i for i, h in enumerate(head) if h == "comment[modification parameters]"]
    mods = label_classes(" ".join(r[i] for r in rows for i in mi if i < len(r)))
    # characteristics columns about labelling, e.g. characteristics[stable isotope labeling] = SILAC heavy ...
    ci = [i for i, h in enumerate(head) if h.startswith("characteristics[") and ("label" in h or "isotope" in h)]
    text = " ".join(r[i] for r in rows for i in ci if i < len(r) and r[i].strip().lower() not in SENTINELS)
    chars = label_classes(text) | ({"dimethyl"} if DIMETHYL.search(text) else set())
    out = []
    for kind, found, where in (("modification", mods, "the SDRF lists a"),
                               ("characteristics", chars, "a labelling characteristics column of the SDRF states"), ("record", record_classes(record) if record else set(), "the PRIDE record states"),
                               ("params", set(params or ()), "a deposited search-parameter file sets")):
        if found:
            out.append((kind, f"{where} {', '.join(NAMES[c] for c in sorted(found))} labelling"))
    return out


def position_problems(sdrf):
    """The messages of position_findings(), one per finding."""
    return [text for _, text in position_findings(sdrf)]


def position_findings(sdrf):
    """[(check id, message)] for modification cells written in a way the search engines misread, one message each:
    a reagent (TMT and iTRAQ always, dimethyl with dimethyl channels) on the protein N-terminus only, in TA= or PP=;
    a reagent on residues with PP=Any N-term in one cell (read as N-term K, not lysines plus N-termini; dimethyl only with dimethyl channels);
    a protein terminus in both TA= and PP=; a channel term (AC=PRIDE:...) written as a modification;
    a SILAC heavy or medium channel without any Label: modification (the conversion then assumes Arg10/Arg6).
    a position written in TA= (TA=Protein N-term, TA=Any N-term), which the specification puts in PP=.
    TA= with residues or the Unimod site N-term/C-term, and the position in PP=, pass."""
    head, rows = _read(sdrf)
    li = [i for i, h in enumerate(head) if h == "comment[label]"]
    mi = [i for i, h in enumerate(head) if h == "comment[modification parameters]"]
    dimethyl_channels = any(DIMETHYL.search(r[i]) for r in rows for i in li if i < len(r))
    out = []
    for cell in sorted({r[i] for r in rows for i in mi if i < len(r)}):
        keys = {k.strip().upper(): v.strip() for k, v in (kv.split("=", 1) for kv in cell.split(";") if "=" in kv)}
        name, ta, pp = keys.get("NT", ""), keys.get("TA", ""), keys.get("PP", "").lower()
        if keys.get("AC", "").upper().startswith("PRIDE:"):
            out.append(("label.channel-term", f"`{cell}` is a channel or method term, not a modification: it belongs in comment[label]; "
                                              "declare the reagent's UNIMOD modification here instead"))
        elif (pp == "protein n-term" or "protein n-term" in ta.lower()) and (
                REAGENT.search(name) or (dimethyl_channels and DIMETHYL.search(name))):
            out.append(("label.reagent-protein-nterm", f"`{cell}`: {name} labels every peptide N-terminus after digestion, but this declares the "
                                                       "protein N-terminus only; declare PP=Any N-term (TA=K as its own column)"))
        elif pp == "any n-term" and residues(ta) and (REAGENT.search(name) or (dimethyl_channels and DIMETHYL.search(name))):
            sites = ",".join(residues(ta))
            out.append(("label.reagent-position", f"`{cell}`: {name} labels every {sites} residue and every peptide N-terminus, but TA={ta} with "
                                                  f"PP=Any N-term declares {sites} only at a peptide N-terminus (the conversion reads N-term {sites}); "
                                                  f"declare the sites apart: TA={sites} in one column and PP=Any N-term without TA= in another, "
                                                  f"or TA={sites},N-term"))
        elif pp and re.search(r"protein [nc]-term", ta, re.I):
            out.append(("label.terminus-both", f"`{cell}`: the terminus is in both TA= and PP=, which converts to an unknown modification "
                                               "name; keep TA= for amino acids (or N-term/C-term) and the position in PP="))
        elif TA_POSITION.search(ta):
            where, end = TA_POSITION.search(ta).groups()
            out.append(("label.terminus-in-ta", f"`{cell}`: the position is written in TA=; the specification puts residues (or the Unimod site "
                                                f"N-term/C-term) in TA= and the position in PP=: write PP={where.capitalize()} {end.upper()}-term, "
                                                "with TA= only for a residue (one column per position)"))
    channels = {m.group(1).lower() for r in rows for i in li if i < len(r) for m in [BARE_SILAC.search(r[i])] if m}
    if channels and not any(re.search(r"NT=Label:", r[i], re.I) for r in rows for i in mi if i < len(r)):
        out.append(("label.bare-silac", f"SILAC {' and '.join(sorted(channels))} channels are used, but no Label: modification is declared, so "
                                        "the conversion assumes Arg10 (heavy) and Arg6 (medium); declare each heavy or medium label as its own "
                                        "column, e.g. NT=Label:13C(6)15N(2);AC=UNIMOD:259;TA=K;MT=Variable for Lys8 or "
                                        "NT=Label:13C(6)15N(4);AC=UNIMOD:267;TA=R;MT=Variable for Arg10, as the methods state"))
    return out



BLOCKER_TEXT = ("Every row says label free, but a source names a labelling reagent. A multiplexed study needs one row "
                "per channel of each file, with the reagent in comment[label]. Check the study's methods: rebuild the "
                "label and channel rows if the samples were labelled; keep label free only if the methods show the "
                "labelling was not applied to these runs, and say so with the evidence.")


def label_findings(sdrf, record=None, params=None):
    """The label checks as findings: a contradicted label-free SDRF is one blocker, each misread modification a warning."""
    found = problems(sdrf, record, params)
    out = []
    if found:
        sources = "; ".join(f"{kind}: {text}" for kind, text in found)
        out.append(Finding("label", BLOCKER, f"{BLOCKER_TEXT} ({sources})", column="comment[label]"))
    out += [Finding("label", WARNING, text, column="comment[modification parameters]") for text in position_problems(sdrf)]
    return out
