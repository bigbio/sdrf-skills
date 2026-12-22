"""One definition of a line break for everything sdrf-tools reads or digests.

CRLF and a lone CR each count as one line break, the same as LF: CRLF is folded to LF first,
then any CR that is left is folded to LF (so CR LF is one break, CR CR is two). A UTF-8 byte
order mark is not touched here. The content digest of an SDRF, evidence manifest or review
report (``artifact_sha256``, receipts, provenance ``sha256_*`` and ``evidence_sha256``) is the
SHA-256 of the bytes after this folding, so a file digests the same whichever of the three
line endings it was saved with.
"""

from __future__ import annotations

import hashlib
from typing import BinaryIO, TypeVar

AnyStr = TypeVar("AnyStr", str, bytes)

#: Bytes read per chunk when digesting a file.
DIGEST_CHUNK_BYTES = 1024 * 1024


def fold_line_endings(data: AnyStr) -> AnyStr:
    """`data` with CRLF and then every lone CR replaced by LF."""
    if isinstance(data, bytes):
        return data.replace(b"\r\n", b"\n").replace(b"\r", b"\n")
    return data.replace("\r\n", "\n").replace("\r", "\n")


def content_digest(data: bytes) -> str:
    """SHA-256 hex digest of `data` with its line endings folded."""
    return hashlib.sha256(fold_line_endings(data)).hexdigest()


def stream_digest(handle: BinaryIO, chunk_bytes: int | None = None) -> str:
    """`content_digest` of everything `handle` yields, read in chunks.

    A CR at the end of a chunk is held back until the next chunk shows whether an LF follows
    (one break, CR LF) or not (a break of its own); a CR at the end of the stream is a break."""
    size = chunk_bytes or DIGEST_CHUNK_BYTES
    digest = hashlib.sha256()
    pending_cr = b""
    for chunk in iter(lambda: handle.read(size), b""):
        chunk = pending_cr + chunk
        pending_cr = b""
        if chunk.endswith(b"\r"):
            chunk, pending_cr = chunk[:-1], b"\r"
        digest.update(fold_line_endings(chunk))
    digest.update(fold_line_endings(pending_cr))
    return digest.hexdigest()
