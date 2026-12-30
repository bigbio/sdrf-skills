"""Read a MassIVE dataset into the evidence layout that ``sdrf-tools fetch`` writes for a PRIDE project.

PRIDE answers 404 for a dataset deposited at MassIVE. MassIVE publishes a PROXI record per dataset (title,
summary, species, instruments, modifications, publications), and the GNPS2 dataset cache lists its files. This
module turns them into:

- a record with the fields of the PRIDE ``/projects/{acc}`` one, so every reader of ``pride.json`` works on it
- the deposited files as the PRIDE file API lists them, with https urls

MassIVE's own conversions (``ccms_*`` folders) are left out. A Bruker ``.d`` or Waters ``.raw`` folder is one run.
The download server ignores byte ranges: a reader must stop reading, not ask for a range.

MassIVE refuses requests (429) from an address that many people share, so a refused request is sent again after a
growing wait. When the record stays unreachable, ProteomeCentral's copy of it is used.

Most records name no paper. Then Europe PMC is searched for an article with the title of the dataset, and for
articles that mention its accessions; ``note`` says how each one was found.
"""

from __future__ import annotations

import random
import re
import time
import urllib.parse
from collections.abc import Callable, Iterable

import requests

from tools.massive_raw_files import VENDOR_RAW_SUFFIXES

PROTEOMECENTRAL_URL = "https://proteomecentral.proteomexchange.org/api/proxi/v0.1/datasets/{accession}"
RECORD_URL = "https://massive.ucsd.edu/ProteoSAFe/proxi/v0.1/datasets/{msv}"
FILE_LIST_URL = "https://datasetcache.gnps2.org/datasette/database.json"
DOWNLOAD_URL = "https://massive.ucsd.edu/ProteoSAFe/DownloadResultFile?file=f.{path}&forceDownload=true"
EUROPE_PMC_URL = "https://www.ebi.ac.uk/europepmc/webservices/rest/search"
USER_AGENT = "sdrf-skills/massive-record"
PAGE = 1000  # the most rows the file list serves per query
RESOLVE_TRIES = 4
BUSY = (429, 500, 502, 503, 504)
WAITS = (5, 10, 20, 40, 60)  # seconds before a request is sent again
MAX_MENTIONS = 3  # articles that mention the accession; more than that are mostly reuse
_MSV = re.compile(r"MSV\d{9}")
_ARCHIVES = (".zip", ".tar", ".tar.gz", ".tgz", ".7z", ".rar")
_PEAKS = (".mzml", ".mzxml", ".mgf", ".mzml.gz", ".mzxml.gz", ".mgf.gz")
_PUBMED, _DOI, _REFERENCE = "MS:1000879", "MS:1001922", "MS:1002866"


class MassIVEError(Exception):
    """The dataset is at MassIVE but its record or file list could not be read."""


def _clean(text: str | None) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", text or "")).strip()


def _letters(text: str | None) -> str:
    return re.sub(r"[^a-z0-9]+", "", _clean(text).lower())


def _flat(items: object) -> Iterable[dict]:
    """PROXI terms, whether a record nests them in lists or not."""
    if isinstance(items, dict) and "terms" in items:
        yield from _flat(items["terms"])
    elif isinstance(items, dict):
        yield items
    elif isinstance(items, list):
        for item in items:
            yield from _flat(item)


class MassIVEClient:
    def __init__(self, timeout: int = 90, get: Callable | None = None):
        self.timeout = timeout
        self.central: dict | None = None
        self._get = get or requests.get

    def _json(self, url: str, params: dict | None = None) -> dict | None:
        for wait in (*WAITS, None):
            response = self._get(url, params=params, timeout=self.timeout, headers={"User-Agent": USER_AGENT})
            if response.status_code not in BUSY or wait is None:
                break
            asked = response.headers.get("Retry-After") or ""
            time.sleep(min(int(asked), 120) if asked.isdigit() else wait + random.uniform(0, wait / 2))
        if response.status_code == 404:
            return None
        response.raise_for_status()
        return response.json()

    def resolve(self, accession: str) -> str | None:
        """The MSV id of an accession, from ProteomeCentral; None when MassIVE does not host the dataset."""
        self.central = None
        if _MSV.fullmatch(accession):
            return accession
        # ProteomeCentral has answered with the record of another dataset, so an answer counts only when it names
        # the accession, and "not found" only when it is given twice.
        not_found = 0
        for attempt in range(RESOLVE_TRIES):
            if attempt:
                time.sleep(2 * attempt)
            record = self._json(PROTEOMECENTRAL_URL.format(accession=accession))
            if record is None:
                not_found += 1
                if not_found == 2:
                    return None
                continue
            identifiers = {str(term.get("value")) for term in _flat(record.get("identifiers"))}
            if accession in identifiers:
                self.central = record
                return next((i for i in sorted(identifiers) if _MSV.fullmatch(i)), None)
        raise MassIVEError(f"ProteomeCentral answered for another dataset than {accession}")

    def get_dataset(self, accession: str) -> dict | None:
        """The PROXI record; None when MassIVE does not host the dataset.

        Raises requests.RequestException when a lookup fails and MassIVEError when the record is missing or wrong."""
        msv = self.resolve(accession)
        if msv is None:
            return None
        try:
            record = self._json(RECORD_URL.format(msv=msv))
        except requests.RequestException:
            if self.central is None:
                raise
            record = {**self.central, "accession": self.central.get("identifiers"), "summary": self.central.get("description")}
        if not record or not record.get("title"):
            raise MassIVEError(f"MassIVE has no public record of {msv}")
        ids = {str(t.get("value")) for t in _flat(record.get("accession")) if t.get("value")}
        if accession not in ids or msv not in ids:
            raise MassIVEError(f"the record of {msv} belongs to {', '.join(sorted(ids)) or 'no accession'}")
        return {**record, "msv": msv, "pxd": next((i for i in sorted(ids) if i.startswith("PXD")), "")}

    def get_files(self, msv: str) -> list[tuple[str, int]]:
        """(path inside the dataset, bytes) of every deposited file, without MassIVE's own conversions."""
        out, last, prefix = [], f"mzspec:{msv}:", f"mzspec:{msv}:"
        while True:
            page = self._json(FILE_LIST_URL, {
                "_shape": "arrays",
                "sql": "select usi, size from filename where usi > :last and usi < :end order by usi limit :n",
                "last": last, "end": f"mzspec:{msv};", "n": PAGE})
            rows = (page or {}).get("rows")
            if rows is None:
                raise MassIVEError(f"the file list of {msv} could not be read: {(page or {}).get('error')}")
            out += [(usi[len(prefix):], int(size or 0)) for usi, size in rows]
            if len(rows) < PAGE:
                break
            last = rows[-1][0]
        return [(path, size) for path, size in out if not re.search(r"(^|/)ccms_", path)]

    def find_papers(self, record: dict) -> list[dict]:
        """References for a record that names none: the article with its title, else articles that mention it."""
        title = _clean(record["title"])
        names = " OR ".join(f'"{i}"' for i in (record["pxd"], record["msv"]) if i)
        found = []
        for query, how in ((f'TITLE:"{title}"'.replace("\\", " "), "same title as the dataset"),
                           (f"({names})", "its text mentions the accession")):
            page = self._json(EUROPE_PMC_URL, {"query": query, "format": "json", "resultType": "lite",
                                               "pageSize": 10}) or {}
            for hit in (page.get("resultList") or {}).get("result") or []:
                if how.startswith("same") and _letters(hit.get("title")) != _letters(title):
                    continue
                found.append((hit, how))
            if found:
                break
        found.sort(key=lambda x: (x[0].get("source") == "PPR", x[0].get("firstPublicationDate") or ""))
        out = []
        for hit, how in found[:MAX_MENTIONS]:
            line = ". ".join(filter(None, (_clean(hit.get("authorString")).rstrip("."), _clean(hit.get("title")).rstrip("."),
                                           hit.get("journalTitle"), hit.get("pubYear"))))
            pmid = str(hit.get("pmid") or "")
            out.append({"referenceLine": f"{line} [found by search, {how}: check that it describes this deposit]",
                        "pubmedID": int(pmid) if pmid.isdigit() else 0, "doi": hit.get("doi") or ""})
        return out


def _named(items: object) -> list[dict]:
    seen: dict[str, dict] = {}
    for term in _flat(items):
        name = _clean(term.get("name"))
        if term.get("accession") == "MS:1000031":  # "instrument model": the submitter's own name is the value
            term, name = {}, _clean(str(term.get("value") or ""))
        if name and term.get("accession") != "MS:1002864":  # "No PTMs are included in the dataset"
            seen.setdefault(name, {"name": name, "accession": term.get("accession") or ""})
    return list(seen.values())


def references(record: dict) -> list[dict]:
    """The publications that the record itself names."""
    out = []
    groups = record.get("publications") or []
    for group in groups if any(isinstance(g, list) or "terms" in g for g in groups) else [groups]:
        values = {t.get("accession"): _clean(str(t.get("value") or "")) for t in _flat(group)}
        pmid = re.sub(r"\D", "", values.get(_PUBMED, ""))
        doi = re.search(r"10\.\d{4,9}/\S+", values.get(_DOI, ""))
        if pmid or doi:
            out.append({"referenceLine": values.get(_REFERENCE, ""), "pubmedID": int(pmid) if pmid else 0,
                        "doi": doi.group(0) if doi else ""})
    return out


def project_record(record: dict, papers: list[dict]) -> dict:
    """The MassIVE record in the shape of a PRIDE /projects/{acc} record (contact details are left out)."""
    organisms = []
    for group in record.get("species") or []:
        values = {t.get("accession"): _clean(str(t.get("value") or "")) for t in _flat(group)}
        name, taxon = values.get("MS:1001469", ""), values.get("MS:1001467", "")
        if name or taxon:
            organisms.append({"name": name, "accession": f"NEWT:{taxon}" if taxon else ""})
    return {
        "accession": record["pxd"] or record["msv"],
        "repository": "MassIVE",
        "repositoryAccession": record["msv"],
        "source": RECORD_URL.format(msv=record["msv"]),
        "note": "A MassIVE record in the shape of a PRIDE project record. MassIVE has no sample or data processing "
                "protocol: read the paper, and the tables under metadata/, other/ and search/ in files.json, which "
                "often hold the run or channel map.",
        "title": _clean(record["title"]),
        "projectDescription": _clean(record.get("summary")),
        "sampleProcessingProtocol": "",
        "dataProcessingProtocol": "",
        "keywords": list(dict.fromkeys(k for k in (_clean(str(t.get("value") or "")) for t in _flat(record.get("keywords"))) if k)),
        "organisms": organisms,
        "organismParts": [],
        "diseases": [],
        "instruments": _named(record.get("instruments")),
        "identifiedPTMStrings": _named(record.get("modifications")),
        "quantificationMethods": [],
        "references": papers,
    }


def file_list(msv: str, files: list[tuple[str, int]]) -> list[dict]:
    """The deposited files with the keys of the PRIDE file API: runs by their name, other files by their path."""
    out: dict[str, dict] = {}
    for path, size in files:
        folder = re.match(r"(?i)(.*?[^/]\.(?:d|raw))/", path)
        run = folder.group(1) if folder else path
        # runs deposited as an archive, one or many per file, are in the raw collection
        vendor = run.lower().endswith(VENDOR_RAW_SUFFIXES) or (
            run.lower().startswith("raw/") and run.lower().endswith(_ARCHIVES))
        name = run.rsplit("/", 1)[-1] if vendor or run.lower().endswith(_PEAKS) else run
        item = out.setdefault(name, {
            "fileName": name, "fileCategory": {"value": "RAW" if vendor else "PEAK" if run.lower().endswith(_PEAKS) else "OTHER"},
            "publicFileLocations": [], "fileSizeBytes": 0, "paths": set()})
        item["paths"].add(run)
        if len(item["paths"]) > 1:  # the same run deposited twice: the first copy counts
            continue
        item["fileSizeBytes"] += size
        if not folder:
            url = DOWNLOAD_URL.format(path=urllib.parse.quote(f"{msv}/{path}"))
            item["publicFileLocations"] = [{"name": "FTP Protocol", "value": url}]
    for item in out.values():
        del item["paths"]
    return list(out.values())
