"""Tests for tools.unimod_obo, the UNIMOD fallback for accessions OLS lacks."""

from __future__ import annotations

from tools.unimod_obo import UnimodObo

OBO = """format-version: 1.4

[Term]
id: UNIMOD:1
name: Acetyl
def: "Acetylation." []

[Term]
id: UNIMOD:2114
name: Lactylation
xref: delta_mono_mass "72.021129"
"""


def test_names_are_read_by_accession():
    u = UnimodObo.from_text(OBO)
    assert u.name("UNIMOD:2114") == "Lactylation"
    assert u.name("unimod:1") == "Acetyl"


def test_unknown_accession_is_none():
    assert UnimodObo.from_text(OBO).name("UNIMOD:99999") is None


def test_download_is_cached(tmp_path, monkeypatch):
    calls = []

    def fetch(url, timeout):
        calls.append(url)
        return OBO
    cache = tmp_path / "unimod.obo"
    monkeypatch.setattr("tools.unimod_obo._fetch", fetch)
    assert UnimodObo(cache_path=cache).name("UNIMOD:2114") == "Lactylation"
    assert UnimodObo(cache_path=cache).name("UNIMOD:2114") == "Lactylation"
    assert len(calls) == 1 and cache.exists()
