"""Tests for tools.jpost_record and the jPOST path of `sdrf-tools fetch` — no network."""

from __future__ import annotations

import csv
import io
import json
from unittest.mock import MagicMock

import pytest
import requests

from tools import fetch_record, jpost_record
from tools.fetch_record import run
from tools.jpost_record import JPOSTClient, JPOSTError, file_list, profiles_tsv, project_record
from tools.services import PRIDEClient

ACC, JPST = "PXD000002", "JPST000001"


def _profile(plex, label, tissue='<tissue id="BTO:0000142">brain</tissue>'):
    return f"""<Profile{plex}>
      <Sample id="S1"><title>Brain lysate</title><species id="9606">Homo sapiens (Human)</species>{tissue}
        <celltype id="">(none)</celltype><disease id="DOID:14330">Parkinson&apos;s disease</disease><note>3 patients</note></Sample>
      <Fractionation id="F1"><title>High pH</title><subcellular>Whole</subcellular><protein/><peptide>Fe-IMAC</peptide><note/></Fractionation>
      <Enzyme_Mod id="E1"><enzyme id="MS:1001251">Trypsin</enzyme><enzyme id="MS:1001309">Lys-C</enzyme>
        <fixedModification id="MOD:01060" name="S-carboxamidomethyl-L-cysteine">Carbamidomethyl (C)</fixedModification>
        <variableModification id="MOD:00719" name="L-methionine sulfoxide">Oxidation (M)</variableModification>
        <title>Digest</title><note>4 h at 37 C</note></Enzyme_Mod>
      <MS_mode id="M1"><title>TMT</title><instrument id="MS:1001911">Q Exactive</instrument><instrumentMode>DDA-high res.</instrumentMode>
        <purpose>Relative quantification</purpose><quantificationPlatform>Product ion (reporter quantification)</quantificationPlatform>
        <plex>2</plex><note/><label id="1">{label}</label></MS_mode></Profile>"""


XML = f"""<?xml version="1.0" encoding="UTF-8"?>
<jPostDataset id="{JPST}" formatVersion="1.0">
  <Project id="{JPST}" pxid="{ACC}" createdDate="2020-05-27" jpostRevision="2">
    <Title>&#9;Brain &amp;#9;phospho</Title><Description>We measured brains.</Description>
    <AnnouncementDate>2020-11-17</AnnouncementDate><Note>a1 is patient 1</Note></Project>
  <presetSummary><Species><PresetElement id="9606" value="Homo sapiens (Human)"/></Species>
    <Instrument><PresetElement id="MS:1001911" value="Q Exactive"/></Instrument>
    <Modification><PresetElement id="MOD:01717" value="TMT6plex (K)"/></Modification></presetSummary>
  <Contact><Name>A Person</Name><Email>person@example.org</Email></Contact>
  <Relation><Keywords>brain, phospho</Keywords><PubMed><PubMedId>12345678</PubMedId><PubMedInfo>Doe J. Brains. 2020</PubMedInfo></PubMed></Relation>
  <FileList>
    <File id="f1"><Name>a 1.raw</Name><Type>raw</Type><Size>100</Size>{_profile(' plex="126"', "TMT 126")}{_profile(' plex="127N"', "TMT 127N")}</File>
    <File id="f2"><Name>b.wiff.scan</Name><Type>raw</Type><Size>5</Size><Profile/></File>
    <File id="f3"><Name>c.pdResult</Name><Type>raw</Type><Size>6</Size><Profile/></File>
    <File id="f4"><Name>out.mzTab</Name><Type>result</Type><Size>7</Size><Profile/><Format>mzTab</Format><Software>Mascot</Software>
      <Software_setting><Setting><database>Uniprot</database><enzyme>Trypsin</enzyme><allowUpTo>2</allowUpTo><tol>10</tol><tol_unit>ppm</tol_unit>
        <itol>0.02</itol><itol_unit>Da</itol_unit><fixedModification>Carbamidomethyl (C)</fixedModification><variableModification>Oxidation (M)</variableModification>
        <variableModification>Phospho (S)</variableModification><fdr_psm>1</fdr_psm></Setting></Software_setting></File>
    <File id="f5"><Name>samples.xlsx</Name><Type>other</Type><Size>8</Size><Profile/></File>
  </FileList>
  <FileLinkageList><FileLinkage><File id="f1"/></FileLinkage></FileLinkageList>
</jPostDataset>"""


def _response(status, text="", payload=None):
    r = requests.Response()
    r.status_code = status
    r._content = (json.dumps(payload) if payload is not None else text).encode()
    r.encoding = "utf-8"
    return r


def _px(accession=ACC, jpst=JPST):
    ids = [{"name": "ProteomeXchange accession number", "value": accession}]
    return _response(200, payload={"identifiers": ids + ([{"name": "jPOST dataset identifier", "value": jpst}] if jpst else [])})


def _get(revision=2, px=None, xml=XML):
    """requests.get of a jPOST dataset whose only live record is `revision`; `px` are the ProteomeCentral answers."""
    answers = list(px or [])
    calls = []

    def get(url, params=None, timeout=None):
        calls.append(url)
        if "GetDataset" in url:
            return (answers.pop(0) if len(answers) > 1 else answers[0]) if answers else _px()
        return _response(200, xml) if url.endswith(f"/{JPST}.{revision}.xml") else _response(404, "<html>")
    get.calls = calls
    return get


@pytest.fixture
def no_wait(monkeypatch):
    monkeypatch.setattr(jpost_record.time, "sleep", lambda seconds: None)


@pytest.fixture
def root():
    return JPOSTClient(get=_get()).get_dataset(ACC)


def _pride_404():
    pride = MagicMock(spec=PRIDEClient)
    pride.get_project_record.side_effect = requests.HTTPError("404", response=_response(404))
    return pride


def test_the_live_revision_is_found():
    get = _get(revision=3)
    assert JPOSTClient(get=get).get_dataset(ACC).get("id") == JPST
    assert [u.rsplit("/", 1)[-1] for u in get.calls[1:]] == [f"{JPST}.{n}.xml" for n in range(4)]


def test_a_jpst_accession_needs_no_proteomecentral_lookup():
    get = _get()
    assert JPOSTClient(get=get).get_dataset(JPST) is not None
    assert not any("GetDataset" in u for u in get.calls)


def test_a_dataset_of_another_repository_is_none():
    assert JPOSTClient(get=_get(px=[_px(jpst=None)])).get_dataset(ACC) is None


def test_an_accession_unknown_to_proteomecentral_is_none(no_wait):
    assert JPOSTClient(get=lambda *a, **k: _response(404, "{}")).get_dataset(ACC) is None


def test_an_answer_for_another_dataset_is_asked_again(no_wait):
    get = _get(px=[_px("PXD999999", "JPST999999"), _px("PXD888888", None), _px()])
    assert JPOSTClient(get=get).get_dataset(ACC).get("id") == JPST


def test_answers_for_another_dataset_only_are_an_error(no_wait):
    with pytest.raises(JPOSTError, match="another dataset"):
        JPOSTClient(get=_get(px=[_px("PXD999999", None)])).get_dataset(ACC)


def test_a_single_not_found_is_asked_again(no_wait):
    get = _get(px=[_response(404, "{}"), _px()])
    assert JPOSTClient(get=get).get_dataset(ACC).get("id") == JPST


def test_a_jpost_dataset_without_a_record_is_an_error():
    with pytest.raises(JPOSTError, match="no public record"):
        JPOSTClient(get=_get(revision=99)).get_dataset(ACC)


def test_a_record_of_another_dataset_is_refused():
    with pytest.raises(JPOSTError, match="PXD999999"):
        JPOSTClient(get=_get(xml=XML.replace(ACC, "PXD999999"))).get_dataset(ACC)


def test_the_record_has_the_pride_shape(root):
    r = project_record(root)
    assert (r["accession"], r["repository"], r["title"]) == (ACC, "jPOST", "Brain phospho")
    assert r["source"] == f"https://repository.jpostdb.org/xml/{JPST}.2.xml"
    assert "a1 is patient 1" in r["projectDescription"]
    assert r["organisms"] == [{"name": "Homo sapiens (Human)", "accession": "NEWT:9606"}]
    assert r["organismParts"] == [{"name": "brain", "accession": "BTO:0000142"}]
    assert r["diseases"] == [{"name": "Parkinson's disease", "accession": "DOID:14330"}]
    assert r["instruments"] == [{"name": "Q Exactive", "accession": "MS:1001911"}]
    assert r["identifiedPTMStrings"] == [{"name": "TMT6plex (K)", "accession": "MOD:01717"}]
    assert r["quantificationMethods"] == [{"name": "Product ion (reporter quantification)", "accession": ""}]
    assert r["references"] == [{"referenceLine": "Doe J. Brains. 2020", "pubmedID": 12345678, "doi": ""}]
    assert "person@example.org" not in json.dumps(r)


def test_the_protocols_carry_the_profiles_and_the_search_settings(root):
    from tools.record_reconcile import proteases_in_record
    r = project_record(root)
    assert proteases_in_record(r) == ["Trypsin", "Lys-C"]
    assert "3 patients" in r["sampleProcessingProtocol"] and "Fe-IMAC" in r["sampleProcessingProtocol"]
    assert "(none)" not in r["sampleProcessingProtocol"]
    data = r["dataProcessingProtocol"]
    assert "DDA-high res." in data and "TMT 126" in data
    assert "precursor tolerance 10 ppm" in data and "fragment tolerance 0.02 Da" in data and "missed cleavages 2" in data
    assert "variable: Oxidation (M), Phospho (S)" in data


@pytest.mark.parametrize("tissue", ["<tissue/>", '<tissue id="">(none)</tissue>',
                                    '<tissue id="PRIDE:0000442">Tissue not applicable to dataset</tissue>'])
def test_a_placeholder_tissue_is_no_organism_part(tissue):
    xml = XML.replace('<tissue id="BTO:0000142">brain</tissue>', tissue)
    assert project_record(JPOSTClient(get=_get(xml=xml)).get_dataset(ACC))["organismParts"] == []


def test_files_are_classified_and_downloadable(root):
    ev = fetch_record.file_evidence(ACC, file_list(root))
    assert ev["files"] == ["a 1.raw"]
    assert ev["other_files"] == ["b.wiff.scan", "c.pdResult", "out.mzTab", "samples.xlsx"]
    assert ev["urls"]["a 1.raw"] == f"https://storage.jpostdb.org/{JPST}/a%201.raw"
    assert ev["sizes"]["a 1.raw"] == 100


def _raw_files(*names):
    files = "".join(f"<File><Name>{n}</Name><Type>raw</Type><Size>1</Size><Profile/></File>" for n in names)
    xml = XML[:XML.index("<FileList>")] + f"<FileList>{files}</FileList></jPostDataset>"
    return file_list(JPOSTClient(get=_get(xml=xml)).get_dataset(ACC))


def test_an_index_beside_a_raw_file_is_no_run():  # as in PXD047181
    ev = fetch_record.file_evidence(ACC, _raw_files("a.raw", "a.index"))
    assert (ev["files"], ev["other_files"]) == (["a.raw"], ["a.index"])


@pytest.mark.parametrize("name", ["Raw Data.xlsx", "rawfiles.txt"])  # as in PXD054403 and JPST001703
def test_a_document_as_the_only_raw_file_is_no_run(name):
    with pytest.raises(fetch_record.FetchError, match="no vendor raw"):
        fetch_record.file_evidence(ACC, _raw_files(name))


def test_profiles_table_has_one_row_per_file_and_channel(root):
    rows = list(csv.DictReader(io.StringIO(profiles_tsv(root)), delimiter="\t"))
    assert [(r["file"], r["channel"], r["label"], r["tissue"], r["enzyme"]) for r in rows] == [
        ("a 1.raw", "126", "TMT 126", "brain", "Trypsin, Lys-C"), ("a 1.raw", "127N", "TMT 127N", "brain", "Trypsin, Lys-C")]
    assert rows[0]["cell_type"] == ""


def test_fetch_falls_back_to_jpost(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(fetch_record, "publication_text", lambda ref: f"=== PUBLICATION: {ref['pubmedID']}\nFULL TEXT: x\n")
    out = tmp_path / "evidence"
    assert run(ACC, out, _pride_404(), jpost=JPOSTClient(get=_get())) == 0
    assert sorted(p.name for p in out.iterdir()) == ["files.json", "jpost_profiles.tsv", "manuscript.txt", "pride.json"]
    assert "jpost_profiles.tsv" in json.loads((out / "pride.json").read_text())["note"]
    assert "jPOST" in capsys.readouterr().out


def test_fetch_from_jpost_without_paper(tmp_path):
    out = tmp_path / "evidence"
    assert run(ACC, out, _pride_404(), paper=False, jpost=JPOSTClient(get=_get())) == 0
    assert not (out / "manuscript.txt").exists()


@pytest.mark.parametrize("failure", [requests.ConnectionError("down"), None])
def test_a_failed_jpost_lookup_writes_nothing(tmp_path, capsys, failure):
    def get(*a, **k):
        if failure:
            raise failure
        return _response(503, "busy")
    out = tmp_path / "evidence"
    assert run(ACC, out, _pride_404(), jpost=JPOSTClient(get=get)) == 2
    assert not out.exists()
    assert "jPOST lookup failed" in capsys.readouterr().err


def test_max_revision_covers_the_known_records():
    assert jpost_record.MAX_REVISION >= 9
