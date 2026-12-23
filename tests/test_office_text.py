"""Tests for tools.office_text - no network."""

from __future__ import annotations

import io
import zipfile
from xml.sax.saxutils import escape

from tools import office_text as ot

MAIN = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
WORD = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'


def _pack(parts: dict[str, str]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for name, text in parts.items():
            z.writestr(name, text)
    return buf.getvalue()


def xlsx(sheets: dict[str, list[list]]) -> bytes:
    """A small workbook: text as shared strings, numbers as values, ``None`` as a missing cell."""
    shared: list[str] = []
    parts, entries, rels = {}, "", ""
    for n, (name, rows) in enumerate(sheets.items(), 1):
        body = ""
        for r, row in enumerate(rows, 1):
            body += f'<row r="{r}">'
            for c, value in enumerate(row):
                ref = f"{chr(65 + c)}{r}"
                if isinstance(value, str):
                    shared.append(value)
                    body += f'<c r="{ref}" t="s"><v>{len(shared) - 1}</v></c>'
                elif value is not None:
                    body += f'<c r="{ref}"><v>{value}</v></c>'
            body += "</row>"
        parts[f"xl/worksheets/sheet{n}.xml"] = f"<worksheet {MAIN}><sheetData>{body}</sheetData></worksheet>"
        entries += f'<sheet name="{escape(name)}" sheetId="{n}" r:id="rId{n}"/>'
        rels += f'<Relationship Id="rId{n}" Target="worksheets/sheet{n}.xml"/>'
    parts["xl/workbook.xml"] = f'<workbook {MAIN} xmlns:r="{REL}"><sheets>{entries}</sheets></workbook>'
    parts["xl/_rels/workbook.xml.rels"] = f"<Relationships>{rels}</Relationships>"
    parts["xl/sharedStrings.xml"] = (
        f"<sst {MAIN}>" + "".join(f"<si><t>{escape(s)}</t></si>" for s in shared) + "</sst>")
    return _pack(parts)


def test_every_sheet_is_read_and_an_empty_cell_keeps_its_column():
    text = ot.office_text("S1.xlsx", xlsx({"Legend": [["Table S1"]], "Patients": [["ID", "Age", "Sex"], ["P1", None, "F"], ["P2", 61, "M"]]}))
    assert text.split("\n") == ["## sheet: Legend", "Table S1", "## sheet: Patients", "ID\tAge\tSex", "P1\t\tF", "P2\t61\tM"]


def test_a_limit_is_shared_so_that_a_small_last_sheet_stays_whole():
    sheets = {f"Matrix{n}": [["protein", i] for i in range(200)] for n in range(4)}
    text = ot.office_text("S1.xlsx", xlsx(sheets | {"Samples": [["TMT126", "patient 7"]]}), limit=1000)
    assert len(text) <= 1000 and text.count("[sheet cut here]") == 4
    assert text.endswith("## sheet: Samples\nTMT126\tpatient 7")


def test_a_large_sheet_does_not_hide_the_next_one(monkeypatch):
    monkeypatch.setattr(ot, "MAX_SHEET", 50)
    text = ot.office_text("S1.xlsx", xlsx({"Matrix": [["protein", i] for i in range(100)], "Samples": [["P1", "tumor"]]}))
    assert "[sheet cut here]" in text and "P1\ttumor" in text


def test_shared_text_that_is_too_large_is_reported_and_not_shown_as_a_number(monkeypatch):
    book = xlsx({"S": [["x" * 5000]]})
    monkeypatch.setattr(ot, "MAX_PART", 2000)
    assert "[text not read]" in ot.office_text("S1.xlsx", book)


def test_word_tables_become_tab_separated_rows():
    def p(t):
        return f"<w:p><w:r><w:t>{t}</w:t></w:r></w:p>"
    doc = (f"<w:document {WORD}><w:body>{p('Table S2')}<w:tbl><w:tr><w:tc>{p('Donor')}</w:tc><w:tc>{p('Age')}</w:tc></w:tr>"
           f"<w:tr><w:tc>{p('D1')}</w:tc><w:tc>{p('54')}</w:tc></w:tr></w:tbl></w:body></w:document>")
    assert ot.office_text("SI.docx", _pack({"word/document.xml": doc})) == "Table S2\nDonor\tAge\nD1\t54"


def test_a_damaged_file_gives_no_text():
    assert ot.office_text("S1.xlsx", b"PK not a zip") == ""
