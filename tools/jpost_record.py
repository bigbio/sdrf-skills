"""Read a jPOST dataset into the evidence layout that ``sdrf-tools fetch`` writes for a PRIDE project.

PRIDE answers 404 for a dataset deposited at jPOST. jPOST publishes one XML record per dataset,
``https://repository.jpostdb.org/xml/<JPST id>.<revision>.xml``, in which every deposited file names its
sample, fractionation, digest and MS profile (one profile per channel of a multiplexed run), and the result
files name their search settings. This module turns that record into:

- a record with the fields of the PRIDE ``/projects/{acc}`` one, so every reader of ``pride.json`` works on it
- the deposited files as the PRIDE file API lists them, with https urls that serve byte ranges
- ``jpost_profiles.tsv``: one row per file and channel, with the submitter's sample and MS profile

Only the current revision of a record is served; earlier revision numbers answer 404.
"""

from __future__ import annotations

import csv
import html
import io
import re
import time
import urllib.parse
import xml.etree.ElementTree as ET
from collections.abc import Callable, Iterable

import requests

PROTEOMECENTRAL_URL = "https://proteomecentral.proteomexchange.org/cgi/GetDataset"
RECORD_URL = "https://repository.jpostdb.org/xml/{jpst}.{revision}.xml"
STORAGE_URL = "https://storage.jpostdb.org/{jpst}/{name}"
MAX_REVISION = 15
RESOLVE_TRIES = 4
MAX_BLOCKS = 40  # distinct profiles written into a protocol field; jpost_profiles.tsv has them all
_JPST = re.compile(r"JPST\d{6}")
_PLACEHOLDERS = {"", "(none)", "tissue not applicable to dataset"}
# Files deposited as "raw" that are no run: a companion of the run file, a search result or a document
_NOT_RUNS = (".wiff.scan", ".tdf_bin", ".index", ".msf", ".pdresult",
             ".txt", ".csv", ".tsv", ".xls", ".xlsx", ".doc", ".docx", ".pdf", ".xml")

PROFILE_COLUMNS = {
    "sample_id": "Sample@id", "sample": "Sample/title", "species": "Sample/species", "tissue": "Sample/tissue",
    "cell_type": "Sample/celltype", "disease": "Sample/disease", "sample_note": "Sample/note",
    "fractionation": "Fractionation/title", "subcellular": "Fractionation/subcellular",
    "protein_fractionation": "Fractionation/protein", "peptide_fractionation": "Fractionation/peptide",
    "fractionation_note": "Fractionation/note",
    "digest": "Enzyme_Mod/title", "enzyme": "Enzyme_Mod/enzyme", "fixed_modifications": "Enzyme_Mod/fixedModification",
    "variable_modifications": "Enzyme_Mod/variableModification", "digest_note": "Enzyme_Mod/note",
    "ms_mode": "MS_mode/title", "instrument": "MS_mode/instrument", "acquisition": "MS_mode/instrumentMode",
    "purpose": "MS_mode/purpose", "quantification": "MS_mode/quantificationPlatform", "plex": "MS_mode/plex",
    "label": "MS_mode/label", "ms_note": "MS_mode/note",
}


class JPOSTError(Exception):
    """The dataset is at jPOST but its record could not be read."""


def _clean(text: str | None) -> str:
    """One line of text without markup escapes; '' for a value that states nothing."""
    text = re.sub(r"\s+", " ", html.unescape(text or "")).strip()
    return "" if text.lower() in _PLACEHOLDERS else text


def _distinct(values: Iterable) -> list:
    return list(dict.fromkeys(v for v in values if v))


class JPOSTClient:
    def __init__(self, timeout: int = 60, get: Callable | None = None):
        self.timeout = timeout
        self._get = get or requests.get

    def resolve(self, accession: str) -> str | None:
        """The JPST id of a PXD accession, from ProteomeCentral; None when jPOST does not host the dataset."""
        if _JPST.fullmatch(accession):
            return accession
        # ProteomeCentral has answered with the record of another dataset, so an answer counts only when it names
        # the accession, and "not found" only when it is given twice.
        not_found = 0
        for attempt in range(RESOLVE_TRIES):
            if attempt:
                time.sleep(2 * attempt)
            response = self._get(PROTEOMECENTRAL_URL, params={"ID": accession, "outputMode": "json"}, timeout=self.timeout)
            if response.status_code == 404:
                not_found += 1
                if not_found == 2:
                    return None
                continue
            response.raise_for_status()
            identifiers = {str(i.get("value")) for i in response.json().get("identifiers") or []}
            if accession in identifiers:
                return next((i for i in identifiers if _JPST.fullmatch(i)), None)
        raise JPOSTError(f"ProteomeCentral answered for another dataset than {accession}")

    def get_dataset(self, accession: str) -> ET.Element | None:
        """The current record of a dataset; None when jPOST does not host it.

        Raises requests.RequestException when a lookup fails and JPOSTError when the record is missing or wrong."""
        jpst = self.resolve(accession)
        if jpst is None:
            return None
        for revision in range(MAX_REVISION + 1):
            response = self._get(RECORD_URL.format(jpst=jpst, revision=revision), timeout=self.timeout)
            if response.status_code == 404:
                continue
            response.raise_for_status()
            try:
                root = ET.fromstring(response.content)
            except ET.ParseError as exc:
                raise JPOSTError(f"the record of {jpst} is not valid XML: {exc}") from exc
            project = root.find("Project")
            ids = {root.get("id"), project.get("pxid")} if project is not None else {root.get("id")}
            if accession not in ids:
                raise JPOSTError(f"the record of {jpst} belongs to {', '.join(sorted(i for i in ids if i))}")
            return root
        raise JPOSTError(f"{jpst} has no public record (revisions 0 to {MAX_REVISION} answer 404)")


def _files(root: ET.Element) -> list[ET.Element]:
    return root.findall("FileList/File")


def _profiles(root: ET.Element) -> list[tuple[ET.Element, ET.Element]]:
    return [(f, p) for f in _files(root) for p in f.findall("Profile") if len(p)]


def _terms(elements: Iterable[ET.Element]) -> list[dict]:
    """Distinct {name, accession} of elements such as <tissue id="BTO:0000142">brain</tissue>."""
    pairs = _distinct((_clean(e.text), e.get("id") or "") if _clean(e.text) else None for e in elements)
    return [{"name": name, "accession": acc} for name, acc in pairs]


def _presets(root: ET.Element, kind: str, prefix: str = "") -> list[dict]:
    return [{"name": _clean(e.get("value")), "accession": prefix + (e.get("id") or "") if e.get("id") else ""}
            for e in root.findall(f"presetSummary/{kind}/PresetElement") if _clean(e.get("value"))]


def _values(profile: ET.Element, path: str) -> str:
    if path.endswith("@id"):
        element = profile.find(path[:-3])
        return (element.get("id") or "") if element is not None else ""
    return ", ".join(_distinct(_clean(e.text) for e in profile.findall(path)))


def _described(profile: ET.Element, columns: dict[str, str], lead: str) -> str:
    parts = [f"{label}: {value}" for label, path in columns.items() if (value := _values(profile, path))]
    return f"{lead} {'; '.join(parts)}." if parts else ""


def _blocks(texts: Iterable[str]) -> str:
    """Distinct texts with the number of file profiles that share each, most used first."""
    counts: dict[str, int] = {}
    for text in texts:
        if text:
            counts[text] = counts.get(text, 0) + 1
    ordered = sorted(counts.items(), key=lambda kv: -kv[1])
    lines = [f"{text} [{n} file profiles]" for text, n in ordered[:MAX_BLOCKS]]
    if len(ordered) > MAX_BLOCKS:
        lines.append(f"[{len(ordered) - MAX_BLOCKS} more in jpost_profiles.tsv]")
    return "\n".join(lines)


_SAMPLE = {"title": "Sample/title", "species": "Sample/species", "tissue": "Sample/tissue",
           "cell type": "Sample/celltype", "disease": "Sample/disease", "note": "Sample/note"}
_FRACTIONATION = {"title": "Fractionation/title", "subcellular": "Fractionation/subcellular",
                  "protein": "Fractionation/protein", "peptide": "Fractionation/peptide", "note": "Fractionation/note"}
_DIGEST = {"title": "Enzyme_Mod/title", "fixed": "Enzyme_Mod/fixedModification",
           "variable": "Enzyme_Mod/variableModification", "note": "Enzyme_Mod/note"}
_MS = {"title": "MS_mode/title", "instrument": "MS_mode/instrument", "acquisition": "MS_mode/instrumentMode",
       "purpose": "MS_mode/purpose", "quantification": "MS_mode/quantificationPlatform", "plex": "MS_mode/plex",
       "note": "MS_mode/note"}


def _digest(profile: ET.Element) -> str:
    enzymes = _distinct(_clean(e.text) for e in profile.findall("Enzyme_Mod/enzyme"))
    lead = f"Digested with {' and '.join(enzymes)}." if enzymes else ""
    return f"{lead} {_described(profile, _DIGEST, 'Digest profile:')}".strip()


def _search_settings(file: ET.Element) -> str:
    setting = file.find("Software_setting/Setting")
    if setting is None:
        return ""
    one = lambda tag: _clean(setting.findtext(tag))  # noqa: E731
    many = lambda tag: ", ".join(_distinct(_clean(e.text) for e in setting.findall(tag)))  # noqa: E731
    parts = [
        f"software {_clean(file.findtext('Software'))}" if _clean(file.findtext("Software")) else "",
        f"database {one('database')}" if one("database") else "",
        f"enzyme {many('enzyme')}" if many("enzyme") else "",
        f"missed cleavages {one('allowUpTo')}" if one("allowUpTo") else "",
        f"precursor tolerance {one('tol')} {one('tol_unit')}".strip() if one("tol") else "",
        f"fragment tolerance {one('itol')} {one('itol_unit')}".strip() if one("itol") else "",
        f"fixed: {many('fixedModification')}" if many("fixedModification") else "",
        f"variable: {many('variableModification')}" if many("variableModification") else "",
    ]
    parts = [p for p in parts if p]
    return f"Search settings of the result files: {'; '.join(parts)}." if parts else ""


def project_record(root: ET.Element) -> dict:
    """The jPOST record in the shape of a PRIDE /projects/{acc} record (contact details are left out)."""
    project = root.find("Project")
    jpst = root.get("id") or ""
    profiles = [p for _, p in _profiles(root)]
    labels = _distinct(_values(p, "MS_mode/label") for p in profiles)
    note = _clean(project.findtext("Note"))
    description = _clean(project.findtext("Description"))
    references = []
    for pubmed in root.findall("Relation/PubMed"):
        line = _clean(pubmed.findtext("PubMedInfo"))
        ids = re.findall(r"\d{6,9}", pubmed.findtext("PubMedId") or "")
        doi = re.search(r"\b10\.\d{4,9}/\S+", line)
        references += [{"referenceLine": line, "pubmedID": int(i), "doi": ""} for i in ids]
        if not ids and doi:
            references.append({"referenceLine": line, "pubmedID": 0, "doi": doi.group(0).rstrip(".,;")})
    data_blocks = [_blocks(_described(p, _MS, "MS profile:") for p in profiles),
                   f"Labels: {', '.join(labels)}." if labels else "",
                   _blocks(_search_settings(f) for f in _files(root))]
    return {
        "accession": project.get("pxid") or jpst,
        "repository": "jPOST",
        "repositoryAccession": jpst,
        "source": RECORD_URL.format(jpst=jpst, revision=project.get("jpostRevision") or 0),
        "note": "A jPOST record in the shape of a PRIDE project record. The two protocol fields are the submitter's "
                "file profiles and search settings, not prose. jpost_profiles.tsv has the profile of every file and "
                "channel: use it to map runs and channels to samples.",
        "title": _clean(project.findtext("Title")),
        "projectDescription": f"{description}\nSubmitter note: {note}" if note else description,
        "sampleProcessingProtocol": "\n".join(filter(None, [
            _blocks(_described(p, _SAMPLE, "Sample profile:") for p in profiles),
            _blocks(_described(p, _FRACTIONATION, "Fractionation profile:") for p in profiles),
            _blocks(_digest(p) for p in profiles)])),
        "dataProcessingProtocol": "\n".join(filter(None, data_blocks)),
        "keywords": [k for k in map(_clean, (root.findtext("Relation/Keywords") or "").split(",")) if k],
        "submissionDate": project.get("createdDate") or "",
        "publicationDate": _clean(project.findtext("AnnouncementDate")),
        "organisms": _presets(root, "Species", "NEWT:"),
        "organismParts": _terms(e for p in profiles for e in p.findall("Sample/tissue")),
        "diseases": _terms(e for p in profiles for e in p.findall("Sample/disease")),
        "instruments": _presets(root, "Instrument"),
        "identifiedPTMStrings": _presets(root, "Modification"),
        "quantificationMethods": _terms(e for p in profiles for e in p.findall("MS_mode/quantificationPlatform")),
        "references": references,
    }


def file_list(root: ET.Element) -> list[dict]:
    """The deposited files with the keys of the PRIDE file API."""
    jpst, out = root.get("id") or "", []
    for f in _files(root):
        name = (f.findtext("Name") or "").strip()
        if not name:
            continue
        kind = (f.findtext("Type") or "other").strip().upper()
        item = {
            "fileName": name,
            "fileCategory": {"value": "OTHER" if kind == "RAW" and name.lower().endswith(_NOT_RUNS) else kind},
            "publicFileLocations": [
                {"name": "FTP Protocol", "value": STORAGE_URL.format(jpst=jpst, name=urllib.parse.quote(name))}],
        }
        size = (f.findtext("Size") or "").strip()
        if size.isdigit():
            item["fileSizeBytes"] = int(size)
        out.append(item)
    return out


def profiles_tsv(root: ET.Element) -> str:
    """One row per deposited file and channel with the submitter's profile."""
    buffer = io.StringIO()
    writer = csv.writer(buffer, delimiter="\t", lineterminator="\n")
    writer.writerow(["file", "channel", *PROFILE_COLUMNS])
    for f, p in _profiles(root):
        writer.writerow([(f.findtext("Name") or "").strip(), p.get("plex") or "",
                         *(_values(p, path) for path in PROFILE_COLUMNS.values())])
    return buffer.getvalue()
