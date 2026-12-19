"""UNIMOD names read from unimod.org, for accessions OLS does not carry.

OLS loads UNIMOD from an older release, so recent accessions (UNIMOD:2114
Lactylation, for example) are missing there although they are correct. The
hallucination check consults this file before calling such an accession
invented. The file is downloaded once and cached; a failed download raises
``requests.RequestException`` so callers can report the term as unverified.
"""

from __future__ import annotations

import os
import re
import time
from pathlib import Path

import requests

UNIMOD_OBO_URL = "https://www.unimod.org/obo/unimod.obo"
_MAX_AGE_S = 30 * 24 * 3600
_TERM = re.compile(r"^id:\s*(UNIMOD:\d+)\s*$\n^name:\s*(.+?)\s*$", re.M)


def _default_cache() -> Path:
    env = os.environ.get("SDRF_UNIMOD_OBO")
    if env:
        return Path(env)
    base = os.environ.get("XDG_CACHE_HOME") or str(Path.home() / ".cache")
    return Path(base) / "sdrf-skills" / "unimod.obo"


def _fetch(url: str, timeout: int) -> str:
    resp = requests.get(url, timeout=timeout)
    resp.raise_for_status()
    return resp.text


class UnimodObo:
    """Accession -> name map from unimod.obo, loaded on first use."""

    def __init__(self, cache_path: str | Path | None = None, timeout: int = 60):
        self.cache_path = Path(cache_path) if cache_path else _default_cache()
        self.timeout = timeout
        self._names: dict[str, str] | None = None

    @classmethod
    def from_text(cls, text: str) -> "UnimodObo":
        u = cls(cache_path=os.devnull)
        u._names = cls._parse(text)
        return u

    @staticmethod
    def _parse(text: str) -> dict[str, str]:
        return {ac.upper(): name for ac, name in _TERM.findall(text)}

    def _load(self) -> dict[str, str]:
        if self._names is not None:
            return self._names
        p = self.cache_path
        fresh = p.is_file() and time.time() - p.stat().st_mtime < _MAX_AGE_S
        if fresh:
            text = p.read_text(encoding="utf-8")
        else:
            text = _fetch(UNIMOD_OBO_URL, self.timeout)
            try:
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text(text, encoding="utf-8")
            except OSError:
                pass  # a read-only home still gets this run's lookups
        self._names = self._parse(text)
        return self._names

    def name(self, accession: str) -> str | None:
        """The UNIMOD name for ``accession``, or None if UNIMOD has no such id."""
        return self._load().get(accession.strip().upper())
