"""One line-break definition for every digest and SDRF read: CRLF and a lone CR fold to LF."""

from __future__ import annotations

import hashlib
import io
import json
import subprocess
from pathlib import Path

import pytest

from tools import line_endings, provenance
from tools.existing_annotation import _read as read_existing
from tools.line_endings import content_digest, fold_line_endings, stream_digest
from tools.manifest_scope import digest as scope_digest
from tools.provenance import append, check, diff_tables
from tools.review_gate import _ref_digest, artifact_digest
from tools.sdrf_parser import parse_sdrf

REPO = Path(__file__).resolve().parent.parent
HEADER = ["source name", "characteristics[organism]", "assay name", "comment[data file]"]
ROWS = [["S1", "Homo sapiens", "run 1", "r1.raw"], ["S2", "Homo sapiens", "run 2", "r2.raw"]]
AGENT = {"kind": "agent", "name": "sdrf-annotate", "model": "test-model", "role": "producer"}
REVIEWER = {"kind": "agent", "name": "sdrf-adversarial-review", "model": "unknown", "role": "reviewer"}
HUMAN = {"kind": "human", "name": "curator", "role": "maintainer"}


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def legacy_digest(data: bytes) -> str:
    """The digest before lone CRs were folded: only CRLF -> LF."""
    return sha(data.replace(b"\r\n", b"\n"))


def write_sdrf(path: Path, rows=ROWS, newline="\n") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = ["\t".join(HEADER)] + ["\t".join(row) for row in rows]
    path.write_bytes((newline.join(lines) + newline).encode())
    return path


def _times(monkeypatch):
    ticks = iter(f"2026-12-21T10:00:{s:02d}Z" for s in range(60))
    monkeypatch.setattr(provenance, "now_utc", lambda: next(ticks))


# --- the helper -----------------------------------------------------------------------------------

@pytest.mark.parametrize("raw, folded", [
    (b"a\tb\nc\td\n", b"a\tb\nc\td\n"),          # LF
    (b"a\tb\r\nc\td\r\n", b"a\tb\nc\td\n"),      # CRLF
    (b"a\tb\rc\td\r", b"a\tb\nc\td\n"),          # lone CR
    (b"a\r\nb\rc\nd", b"a\nb\nc\nd"),            # mixed
    (b"a\tb\nc\td\r", b"a\tb\nc\td\n"),          # CR at end of file
    (b"a\r\rb", b"a\n\nb"),                      # CR CR is two breaks
    (b"a\r\r\nb", b"a\n\nb"),                    # CR then CRLF is two breaks
    (b"a\n\rb", b"a\n\nb"),                      # LF CR is two breaks
    (b"\xef\xbb\xbfa\rb", b"\xef\xbb\xbfa\nb"),  # a BOM is left as it is
    (b"", b""),
])
def test_fold_line_endings(raw, folded):
    assert fold_line_endings(raw) == folded
    assert fold_line_endings(raw.decode("utf-8")) == folded.decode("utf-8")
    assert content_digest(raw) == sha(folded)
    for size in (1, 2, 3, 7, 1024):
        assert stream_digest(io.BytesIO(raw), size) == sha(folded), size


def test_stream_digest_cr_at_a_chunk_end(monkeypatch):
    # 4-byte chunks: "abc\r" | "\ndef" -> one break; "abc\r" | "def\r" | <eof> -> two breaks.
    assert stream_digest(io.BytesIO(b"abc\r\ndef"), 4) == sha(b"abc\ndef")
    assert stream_digest(io.BytesIO(b"abc\rdef\r"), 4) == sha(b"abc\ndef\n")
    assert stream_digest(io.BytesIO(b"abc\r\rdef"), 4) == sha(b"abc\n\ndef")
    assert stream_digest(io.BytesIO(b"abc\r\r\ndef"), 4) == sha(b"abc\n\ndef")
    monkeypatch.setattr(line_endings, "DIGEST_CHUNK_BYTES", 4)
    assert stream_digest(io.BytesIO(b"abc\r\ndef")) == sha(b"abc\ndef")


def test_artifact_digest_chunk_boundaries(tmp_path, monkeypatch):
    body_lf = b"\n".join(f"sample-{i}\trun-{i}".encode() for i in range(300)) + b"\n"
    lf = tmp_path / "lf.sdrf.tsv"
    lf.write_bytes(body_lf)
    expected = sha(body_lf)
    for size in (1, 2, 5, 8, 13):
        monkeypatch.setattr("tools.review_gate.DIGEST_CHUNK_BYTES", size)
        for name, body in (("crlf", body_lf.replace(b"\n", b"\r\n")), ("cr", body_lf.replace(b"\n", b"\r"))):
            path = tmp_path / f"{name}.sdrf.tsv"
            path.write_bytes(body)
            assert artifact_digest(path) == expected, (name, size)
        assert artifact_digest(lf) == expected


# --- review gate ----------------------------------------------------------------------------------

def test_artifact_digest_of_a_cr_only_file_equals_its_lf_conversion(tmp_path):
    lf = write_sdrf(tmp_path / "lf.sdrf.tsv")
    cr = write_sdrf(tmp_path / "cr.sdrf.tsv", newline="\r")
    crlf = write_sdrf(tmp_path / "crlf.sdrf.tsv", newline="\r\n")
    assert artifact_digest(cr) == artifact_digest(lf) == artifact_digest(crlf) == sha(lf.read_bytes())
    assert scope_digest(cr) == artifact_digest(lf)


def test_ref_digest_of_a_committed_cr_only_file(tmp_path):
    def git(*args):
        subprocess.run(["git", "-C", str(tmp_path), *args], check=True, capture_output=True)

    git("init", "-q")
    git("config", "user.email", "t@example.org")
    git("config", "user.name", "T")
    git("config", "core.autocrlf", "false")
    cr = write_sdrf(tmp_path / "data" / "PXD000001.sdrf.tsv", newline="\r")
    git("add", "data")
    git("commit", "-qm", "cr-only")
    blob = subprocess.run(["git", "-C", str(tmp_path), "show", "HEAD:data/PXD000001.sdrf.tsv"],
                          check=True, capture_output=True).stdout
    assert b"\r" in blob and b"\n" not in blob
    lf = write_sdrf(tmp_path / "lf.sdrf.tsv")
    assert _ref_digest(tmp_path, "data/PXD000001.sdrf.tsv", "HEAD") == artifact_digest(lf) == artifact_digest(cr)


# --- readers --------------------------------------------------------------------------------------

def test_cr_only_sdrf_reads_as_rows(tmp_path):
    cr = write_sdrf(tmp_path / "cr.sdrf.tsv", newline="\r")
    text = cr.read_bytes().decode()
    header, rows = read_existing(text)
    assert header == HEADER and rows == ROWS
    parsed = parse_sdrf(text)
    assert [c.raw_name for c in parsed.columns] == HEADER and len(parsed.rows) == 2
    assert diff_tables(cr, write_sdrf(tmp_path / "lf.sdrf.tsv"))["cells_changed"] == 0


# --- provenance -----------------------------------------------------------------------------------

def test_append_and_check_on_a_cr_only_sdrf(tmp_path, monkeypatch):
    _times(monkeypatch)
    sdrf = write_sdrf(tmp_path / "PXD000001" / "PXD000001.sdrf.tsv", newline="\r")
    _, first = append(sdrf, step="annotate", actor=AGENT)
    assert first["sha256_after"] == artifact_digest(write_sdrf(tmp_path / "lf.sdrf.tsv"))
    append(sdrf, step="review", actor=REVIEWER, verdict="PASS", independent=True)
    assert check(sdrf, require_review=True).problems == []
    # Saved again with LF or CRLF, the record still describes the file.
    for newline in ("\n", "\r\n"):
        write_sdrf(sdrf, newline=newline)
        assert check(sdrf, require_review=True).problems == []


def test_diff_from_a_cr_only_copy(tmp_path, monkeypatch):
    _times(monkeypatch)
    sdrf = write_sdrf(tmp_path / "PXD000001" / "PXD000001.sdrf.tsv", newline="\r")
    append(sdrf, step="annotate", actor=AGENT)
    before = tmp_path / "before.sdrf.tsv"
    before.write_bytes(sdrf.read_bytes())
    # The edit also converts the file to LF; only the edited cell counts as a change.
    write_sdrf(sdrf, [["S1", "Mus musculus", "run 1", "r1.raw"], ROWS[1]])
    _, edit = append(sdrf, step="manual-edit", actor=HUMAN, diff_from=before, note="organism")
    assert edit["sha256_before"] == artifact_digest(before)
    assert edit["changes"]["columns"] == ["characteristics[organism]"]
    assert edit["changes"]["cells_changed"] == 1
    assert check(sdrf).problems == []


def test_check_against_a_cr_only_published_sdrf_recorded_from_its_lf_conversion(tmp_path, monkeypatch):
    """The annotator converts a CR-only published SDRF to LF and records from that copy; the
    dataset CI checks against the published CR-only file."""
    _times(monkeypatch)
    published = write_sdrf(tmp_path / "upstream" / "PXD000001.sdrf.tsv", newline="\r")
    converted = tmp_path / "work" / "base.sdrf.tsv"
    converted.parent.mkdir(parents=True)
    converted.write_bytes(fold_line_endings(published.read_bytes()))
    sdrf = tmp_path / "pr" / "PXD000001" / "PXD000001.sdrf.tsv"
    sdrf.parent.mkdir(parents=True)
    sdrf.write_bytes(converted.read_bytes())
    write_sdrf(sdrf, [["S1", "Mus musculus", "run 1", "r1.raw"], ROWS[1]])
    _, first = append(sdrf, step="annotate", actor=AGENT, base_sdrf=converted)
    append(sdrf, step="review", actor=REVIEWER, verdict="PASS", independent=True)
    assert first["sha256_before"] == artifact_digest(published)
    report = check(sdrf, base_sdrf=published, require_review=True)
    assert report.problems == [] and report.exit_code == 0


def test_manual_edit_moves_the_digest_of_a_cr_only_manifest(tmp_path, monkeypatch):
    _times(monkeypatch)
    sdrf = write_sdrf(tmp_path / "PXD000001.sdrf.tsv", newline="\r")
    old = artifact_digest(sdrf)
    evidence = sdrf.with_name("PXD000001.evidence.json")
    manifest = {"schema_version": 1, "artifact": sdrf.name, "artifact_sha256": old, "dataset": "PXD000001",
                "sources": [{"id": "pride", "kind": "repository", "location": "https://example.org"}],
                "claims": [{"location": "characteristics[organism]", "value": "Homo sapiens",
                            "source_ids": ["pride"], "evidence": "record"}]}
    evidence.write_bytes((json.dumps(manifest, indent=2) + "\n").replace("\n", "\r").encode())
    append(sdrf, step="annotate", actor=AGENT)
    before = tmp_path / "before.sdrf.tsv"
    before.write_bytes(sdrf.read_bytes())
    write_sdrf(sdrf, [["S1", "Mus musculus", "run 1", "r1.raw"], ROWS[1]], newline="\r")
    _, edit = append(sdrf, step="manual-edit", actor=HUMAN, diff_from=before, note="n")
    new = artifact_digest(sdrf)
    assert evidence.read_bytes() == (json.dumps({**manifest, "artifact_sha256": new}, indent=2) + "\n") \
        .replace("\n", "\r").encode()
    assert edit["evidence_sha256"] == artifact_digest(evidence)
    assert check(sdrf, evidence=evidence).problems == []


def test_rewritten_cr_only_manifest_keeps_its_indent_and_final_line_ending():
    digest = "a" * 64
    # The field is found twice, so the manifest is written again rather than patched in place.
    manifest = {"artifact_sha256": digest, "earlier": {"artifact_sha256": digest}}
    raw = json.dumps(manifest, indent=4).replace("\n", "\r").encode() + b"\r"
    out = provenance._manifest_with_digest(raw, manifest, "b" * 64)
    expected = json.dumps({**manifest, "artifact_sha256": "b" * 64}, indent=4)
    # As for a CRLF manifest, the rewritten JSON uses LF inside and keeps the final line ending.
    assert out == (expected + "\r").encode()
    assert content_digest(out) == sha((expected + "\n").encode())


# --- compatibility --------------------------------------------------------------------------------

def _tracked_text_files() -> list[Path]:
    try:
        listed = subprocess.run(["git", "-C", str(REPO), "ls-files", "-z"], check=True,
                                capture_output=True).stdout.decode().split("\0")
    except (OSError, subprocess.CalledProcessError):
        pytest.skip("not a git checkout")
    suffixes = (".tsv", ".sdrf", ".json", ".csv")
    return [REPO / name for name in listed if name.endswith(suffixes) and (REPO / name).is_file()]


def test_digests_of_files_without_a_lone_cr_are_unchanged(monkeypatch):
    files = _tracked_text_files()
    sdrfs = [p for p in files if p.name.endswith((".sdrf.tsv", ".sdrf"))]
    assert len(sdrfs) >= 10
    assert any(b"\r\n" in p.read_bytes() for p in sdrfs), "expected a vendored CRLF SDRF"
    checked = 0
    for path in files:
        raw = path.read_bytes()
        if b"\r" in raw.replace(b"\r\n", b""):
            continue
        assert artifact_digest(path) == legacy_digest(raw), path
        checked += 1
    monkeypatch.setattr("tools.review_gate.DIGEST_CHUNK_BYTES", 7)
    for path in sdrfs[:10]:
        assert artifact_digest(path) == legacy_digest(path.read_bytes()), path
    assert checked >= len(sdrfs)
