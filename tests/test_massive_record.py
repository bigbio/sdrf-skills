"""Tests for tools.massive_record and the MassIVE path of `sdrf-tools fetch` — no network."""

from __future__ import annotations

import json
from unittest.mock import MagicMock

import pytest
import requests

from tools import fetch_record, massive_record
from tools.fetch_record import run
from tools.massive_record import (
    MassIVEClient,
    MassIVEError,
    file_list,
    project_record,
    references,
)
from tools.services import PRIDEClient

ACC, MSV = "PXD000003", "MSV000000003"


def _term(accession, name, value=None):
    return {"accession": accession, "name": name, **({"value": value} if value is not None else {})}


RECORD = {
    "accession": [_term("MS:1002487", "MassIVE dataset identifier", MSV),
                  _term("MS:1001919", "ProteomeXchange accession number", ACC)],
    "title": " Kinase\tinhibitors in cells ",
    "summary": "Dose <b>series</b>.",
    "species": [[_term("MS:1001469", "taxonomy: scientific name", "Homo sapiens"),
                 _term("MS:1001467", "taxonomy: NCBI TaxID", "9606")]],
    "instruments": [_term("MS:1002732", "Orbitrap Fusion Lumos"), _term("MS:1002732", "Orbitrap Fusion Lumos")],
    "modifications": [_term("MS:1002864", "No PTMs are included in the dataset")],
    "keywords": [_term("MS:1001925", "submitter keyword", "kinase")],
    "contacts": [[_term("MS:1000586", "contact name", "A Person"),
                  _term("MS:1000589", "contact email", "person@example.org")]],
    "publications": [[_term("MS:1002853", "no associated published manuscript")]],
}
PAPER = [[_term("MS:1000879", "PubMed identifier", "12345678"), _term("MS:1002866", "Reference", "Doe J. Doses. 2020")]]
FILES = [("raw/a 1.raw", 100), ("raw/b.d/analysis.tdf", 7), ("raw/b.d/analysis.tdf_bin", 3), ("updates/a 1.raw", 100),
         ("peak/a 1.mzML", 50), ("ccms_peak/a 1.mzML", 50), ("metadata/map.xlsx", 9), ("other/map.xlsx", 8)]


def _reply(status, payload=None):
    r = requests.Response()
    r.status_code = status
    r._content = json.dumps(payload).encode()
    return r


def _get(record=RECORD, files=FILES, hits=None, identifiers=None, page=massive_record.PAGE):
    """A stand-in for requests.get over the four services, which keeps the calls."""
    hits = hits or {}

    def get(url, params=None, timeout=None, headers=None):
        get.calls.append((url, params))
        if "proteomecentral" in url:
            ids = identifiers if identifiers is not None else [_term("MS:1002487", "MassIVE dataset identifier", MSV)]
            return _reply(200, {"identifiers": [_term("MS:1001919", "ProteomeXchange accession number", ACC), *ids]})
        if "proxi" in url:
            return _reply(200, record) if record else _reply(404)
        if "datasetcache" in url:
            rows = sorted([f"mzspec:{MSV}:{path}", size] for path, size in files)
            return _reply(200, {"rows": [r for r in rows if r[0] > params["last"]][:page]})
        kind = "title" if params["query"].startswith("TITLE") else "accession"
        return _reply(200, {"resultList": {"result": hits.get(kind, [])}})

    get.calls = []
    return get


def _pride_404():
    response = requests.Response()
    response.status_code = 404
    pride = MagicMock(spec=PRIDEClient)
    pride.get_project_record.side_effect = requests.HTTPError("404 Client Error", response=response)
    return pride


@pytest.fixture(autouse=True)
def _offline(monkeypatch):
    monkeypatch.setattr(fetch_record.jpost_record.JPOSTClient, "get_dataset", lambda self, accession: None)


def test_resolve_needs_a_massive_identifier():
    assert MassIVEClient(get=_get()).resolve(ACC) == MSV
    assert MassIVEClient(get=_get()).resolve(MSV) == MSV
    other = [_term("MS:1002872", "Panorama Public dataset identifier", "x")]
    assert MassIVEClient(get=_get(identifiers=other)).get_dataset(ACC) is None


def test_resolve_asks_again_when_the_answer_is_for_another_dataset(monkeypatch):
    monkeypatch.setattr(massive_record.time, "sleep", lambda s: None)
    foreign = _reply(200, {"identifiers": [_term("", "", "PXD999999"), _term("", "", "MSV999999999")]})
    right = _reply(200, {"identifiers": [_term("", "", ACC), _term("", "", MSV)]})
    assert MassIVEClient(get=MagicMock(side_effect=[foreign, _reply(404), right])).resolve(ACC) == MSV
    assert MassIVEClient(get=MagicMock(side_effect=[_reply(404), foreign, _reply(404)])).resolve(ACC) is None
    with pytest.raises(MassIVEError, match="another dataset"):
        MassIVEClient(get=MagicMock(return_value=foreign)).resolve(ACC)


def test_a_missing_or_foreign_record_is_an_error():
    with pytest.raises(MassIVEError, match="no public record"):
        MassIVEClient(get=_get(record=None)).get_dataset(ACC)
    foreign = {**RECORD, "accession": [_term("", "", "PXD999999"), _term("", "", MSV)]}
    with pytest.raises(MassIVEError, match="belongs to"):
        MassIVEClient(get=_get(record=foreign)).get_dataset(ACC)


def test_a_refused_request_is_sent_again(monkeypatch):
    waits = []
    monkeypatch.setattr(massive_record.time, "sleep", waits.append)
    asked = _reply(429)
    asked.headers["Retry-After"] = "7"
    get = MagicMock(side_effect=[_reply(429), asked, _reply(200, {"title": "t"})])
    assert MassIVEClient(get=get)._json("u") == {"title": "t"}
    assert len(waits) == 2 and 5 <= waits[0] <= 7.5 and waits[1] == 7


def test_the_proteomecentral_copy_is_used_when_massive_keeps_refusing(monkeypatch):
    monkeypatch.setattr(massive_record.time, "sleep", lambda s: None)
    central = {"identifiers": [_term("MS:1002487", "MassIVE dataset identifier", MSV), _term("MS:1001919", "PXD", ACC)],
               "title": "Kinase inhibitors", "description": "Dose series.", "instruments": RECORD["instruments"],
               "species": [{"terms": RECORD["species"][0]}], "publications": [{"terms": PAPER[0]}]}

    def get(url, **kwargs):
        return _reply(200, central) if "proteomecentral" in url else _reply(429)

    record = MassIVEClient(get=get).get_dataset(ACC)
    project = project_record(record, references(record))
    assert (project["repositoryAccession"], project["projectDescription"]) == (MSV, "Dose series.")
    assert project["organisms"] == [{"name": "Homo sapiens", "accession": "NEWT:9606"}]
    assert project["references"][0]["pubmedID"] == 12345678
    with pytest.raises(requests.HTTPError):
        MassIVEClient(get=get).get_dataset(MSV)  # no copy to fall back on


def test_an_instrument_without_a_term_keeps_the_submitters_name():
    record = {**RECORD, "msv": MSV, "pxd": ACC, "instruments": [_term("MS:1000031", "instrument model", "SF-100"),
                                                              _term("MS:1000031", "instrument model")]}
    assert project_record(record, [])["instruments"] == [{"name": "SF-100", "accession": ""}]


def test_project_record_has_the_pride_shape_and_no_contacts():
    record = MassIVEClient(get=_get()).get_dataset(ACC)
    project = project_record(record, [])
    assert (project["accession"], project["repositoryAccession"], project["repository"]) == (ACC, MSV, "MassIVE")
    assert project["title"] == "Kinase inhibitors in cells"
    assert project["projectDescription"] == "Dose series ."
    assert project["organisms"] == [{"name": "Homo sapiens", "accession": "NEWT:9606"}]
    assert project["instruments"] == [{"name": "Orbitrap Fusion Lumos", "accession": "MS:1002732"}]
    assert project["identifiedPTMStrings"] == []
    assert project["keywords"] == ["kinase"]
    assert "person@example.org" not in json.dumps(project) and "A Person" not in json.dumps(project)


def test_the_file_list_is_read_page_by_page(monkeypatch):
    monkeypatch.setattr(massive_record, "PAGE", 3)
    get = _get(page=3)
    files = MassIVEClient(get=get).get_files(MSV)
    assert sorted(files) == sorted(f for f in FILES if not f[0].startswith("ccms_"))
    assert len(get.calls) == 3


def test_an_unreadable_file_list_is_an_error():
    client = MassIVEClient(get=lambda *a, **k: _reply(200, {"ok": False, "error": "interrupted"}))
    with pytest.raises(MassIVEError, match="interrupted"):
        client.get_files(MSV)


def test_file_list_names_runs_once_and_keeps_paths_of_other_files():
    items = {f["fileName"]: f for f in file_list(MSV, [f for f in FILES if not f[0].startswith("ccms_")])}
    assert set(items) == {"a 1.raw", "b.d", "a 1.mzML", "metadata/map.xlsx", "other/map.xlsx"}
    assert (items["a 1.raw"]["fileCategory"]["value"], items["a 1.raw"]["fileSizeBytes"]) == ("RAW", 100)
    assert items["a 1.raw"]["publicFileLocations"][0]["value"].endswith(f"?file=f.{MSV}/raw/a%201.raw&forceDownload=true")
    assert (items["b.d"]["fileCategory"]["value"], items["b.d"]["fileSizeBytes"]) == ("RAW", 10)
    assert items["b.d"]["publicFileLocations"] == []  # a folder has no single address
    assert items["a 1.mzML"]["fileCategory"]["value"] == "PEAK"


def test_an_archive_in_the_raw_collection_holds_runs():
    items = {f["fileName"]: f["fileCategory"]["value"] for f in file_list(MSV, [("raw/c.d.zip", 1), ("other/tables.zip", 1)])}
    assert items == {"c.d.zip": "RAW", "other/tables.zip": "OTHER"}


def test_references_come_from_the_record():
    assert references(RECORD) == []
    assert references({"publications": PAPER}) == [{"referenceLine": "Doe J. Doses. 2020", "pubmedID": 12345678, "doi": ""}]


def test_find_papers_prefers_the_title_and_says_how_it_was_found():
    record = MassIVEClient(get=_get()).get_dataset(ACC)
    same = {"title": "Kinase inhibitors in cells.", "pmid": "1", "doi": "10.1/a", "authorString": "Doe J.", "pubYear": "2020"}
    other = {"title": "Kinase inhibitors in cells and mice", "pmid": "2"}
    found = MassIVEClient(get=_get(hits={"title": [other, same]})).find_papers(record)
    assert [p["pubmedID"] for p in found] == [1] and "same title" in found[0]["referenceLine"]
    preprint = {"title": "P", "source": "PPR", "doi": "10.1101/x"}
    found = MassIVEClient(get=_get(hits={"title": [other], "accession": [preprint, other]})).find_papers(record)
    assert [p["pubmedID"] for p in found] == [2, 0] and "mentions the accession" in found[0]["referenceLine"]


def test_fetch_writes_the_massive_record(tmp_path):
    out = tmp_path / "evidence"
    get = _get()
    assert run(ACC, out, _pride_404(), paper=False, massive=MassIVEClient(get=get)) == 0
    assert json.loads((out / "pride.json").read_text())["repository"] == "MassIVE"
    files = json.loads((out / "files.json").read_text())
    assert sorted(files["files"]) == ["a 1.raw", "b.d"]
    assert "metadata/map.xlsx" in files["other_files"]
    assert not any("europepmc" in url for url, _ in get.calls)


def test_an_msv_accession_does_not_ask_pride(tmp_path):
    pride = _pride_404()
    record = {**RECORD, "accession": [_term("", "", MSV)]}
    assert run(MSV, tmp_path / "e", pride, paper=False, massive=MassIVEClient(get=_get(record=record))) == 0
    pride.get_project_record.assert_not_called()
    assert json.loads((tmp_path / "e" / "pride.json").read_text())["accession"] == MSV


def test_a_failed_lookup_writes_nothing(tmp_path, capsys):
    client = MassIVEClient(get=MagicMock(side_effect=requests.ConnectionError("down")))
    assert run(ACC, tmp_path / "e", _pride_404(), paper=False, massive=client) == 2
    assert not (tmp_path / "e").exists()
    assert "MassIVE lookup failed" in capsys.readouterr().err
