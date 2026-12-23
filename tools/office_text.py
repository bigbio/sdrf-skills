"""Plain text of Excel (.xlsx) and Word (.docx) supplements, with the standard library and defusedxml only.

Papers often put the sample table in a spreadsheet. The text is tab-separated, one line per row, so a quote can be
checked against it like any other source.
"""

from __future__ import annotations

import io
import re
import zipfile

from defusedxml.ElementTree import fromstring, iterparse

OFFICE_SUFFIXES = (".xlsx", ".xlsm", ".docx")
MAX_PART = 60_000_000  # uncompressed bytes of one XML part; a larger part is skipped, not read
MAX_ROWS = 200_000     # rows read per sheet; sheets are streamed, so their XML size does not matter
MAX_SHEET = 100_000    # characters kept per sheet, so that a large matrix cannot hide the sheets after it
CUT = "\n[sheet cut here]"
_REL = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _text(node) -> str:
    """The text runs below ``node``, without phonetic hints (``rPh``)."""
    if _local(node.tag) == "rPh":
        return ""
    if _local(node.tag) == "t":
        return node.text or ""
    return "".join(_text(child) for child in node)


def _read(z: zipfile.ZipFile, name: str) -> bytes | None:
    try:
        info = z.getinfo(name)
    except KeyError:
        return None
    return z.read(info) if info.file_size <= MAX_PART else None


def _column(ref: str) -> int:
    n = 0
    for ch in re.match(r"[A-Z]*", ref).group():
        n = n * 26 + ord(ch) - 64
    return n - 1


def _sheet_text(z: zipfile.ZipFile, name: str, shared: list[str] | None) -> str:
    try:
        info = z.getinfo(name)
    except KeyError:
        return ""
    lines: list[str] = []
    used = rows = 0
    with z.open(info) as stream:
        for _, row in iterparse(stream):
            if _local(row.tag) != "row":
                continue
            rows += 1
            if rows > MAX_ROWS:
                lines.append("[sheet cut here]")
                break
            cells: dict[int, str] = {}
            for c in row:
                if _local(c.tag) != "c":
                    continue
                kind = c.get("t")
                value = next((v.text or "" for v in c if _local(v.tag) == "v"), "")
                if kind == "s":
                    if shared is None:
                        value = "[text not read]"
                    else:
                        value = shared[int(value)] if value.isdigit() and int(value) < len(shared) else ""
                elif kind == "inlineStr":
                    value = _text(c)
                col = _column(c.get("r") or "")
                cells[col if col >= 0 else len(cells)] = re.sub(r"\s+", " ", value).strip()
            filled = [i for i, v in cells.items() if v]
            row.clear()
            if not filled:
                continue
            last = min(max(filled), 1000)
            line = "\t".join(cells.get(i, "") for i in range(last + 1))
            if used + len(line) > MAX_SHEET:
                lines.append("[sheet cut here]")
                break
            lines.append(line)
            used += len(line) + 1
    return "\n".join(lines)


def _share(sheets: list[str], limit: int) -> list[str]:
    """Cut the largest sheets until all fit in ``limit`` characters; a small sheet stays whole, wherever it stands."""
    left, fair = limit - len(sheets), 0  # one line break per sheet
    for n, size in enumerate(sorted(map(len, sheets))):
        fair = max(0, left) // (len(sheets) - n)
        if size > fair:
            break
        left -= size
    else:
        return sheets
    room = max(0, fair - len(CUT))
    return [t if len(t) <= fair else t[:room] + CUT for t in sheets]


def _xlsx(z: zipfile.ZipFile, limit: int | None = None) -> str:
    book, rels = _read(z, "xl/workbook.xml"), _read(z, "xl/_rels/workbook.xml.rels")
    if not book or not rels:
        return ""
    target = {r.get("Id"): r.get("Target", "") for r in fromstring(rels)}
    raw = _read(z, "xl/sharedStrings.xml")
    if raw is not None:
        shared = [_text(si) for si in fromstring(raw)]
    else:  # absent: the workbook has no shared text; too large: say so in the cells
        shared = None if "xl/sharedStrings.xml" in z.namelist() else []
    out = []
    for sheet in (s for s in fromstring(book).iter() if _local(s.tag) == "sheet"):
        path = target.get(sheet.get(_REL), "")
        path = path.lstrip("/") if path.startswith("/") else f"xl/{path}"
        out.append(f"## sheet: {sheet.get('name')}\n{_sheet_text(z, path, shared)}")
    return "\n".join(_share(out, limit) if limit is not None else out)


def _docx(z: zipfile.ZipFile) -> str:
    raw = _read(z, "word/document.xml")
    if not raw:
        return ""

    def blocks(node) -> list[str]:
        out: list[str] = []
        for child in node:
            tag = _local(child.tag)
            if tag == "p":
                out.append(_text(child).strip())
            elif tag == "tr":
                out.append("\t".join(" ".join(blocks(c)).strip() for c in child if _local(c.tag) == "tc"))
            else:
                out.extend(blocks(child))
        return out

    return "\n".join(line for line in blocks(fromstring(raw)) if line.strip())


def office_text(name: str, data: bytes, limit: int | None = None) -> str:
    """The text of one .xlsx or .docx file; empty when the file cannot be read. ``limit``: at most so many characters,
    shared among the sheets of a workbook so that no sheet is dropped for the ones before it."""
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            return _docx(z)[:limit] if name.lower().endswith(".docx") else _xlsx(z, limit)
    except Exception:  # a damaged or hostile supplement must not stop the gathering
        return ""
