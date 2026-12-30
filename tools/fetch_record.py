"""Fetch a PRIDE project record into the evidence/ layout that offline annotation reads.

For agents that have network access but no MCP server. Writes:

- ``pride.json``      the PRIDE ``/projects/{acc}`` record, unmodified
- ``files.json``      ``{"files": [vendor raw names], "other_files": [...], "urls": {name: url}}``;
                      ``sdrf-tools build --files`` reads its ``files`` key. When a deposit holds no
                      vendor raw file, ``files`` lists its mzML/mzXML files and ``note`` says so.
- ``manuscript.txt``  one section per linked publication: Europe PMC open-access full text
                      when there is one, else the text at NCBI PMC (author manuscripts), else the abstract. Absent when PRIDE links no paper.

A dataset that PRIDE does not have but jPOST hosts is read from its jPOST record (tools/jpost_record.py):
``pride.json`` then holds that record in the PRIDE shape (``repository: jPOST``) and ``jpost_profiles.tsv``
the submitter's sample and MS profile of every file and channel. One hosted at MassIVE is read from its MassIVE
record and file list (tools/massive_record.py, ``repository: MassIVE``); an MSV accession works as well.

A dataset that PRIDE does not have but jPOST hosts is read from its jPOST record (tools/jpost_record.py):
``pride.json`` then holds that record in the PRIDE shape (``repository: jPOST``) and ``jpost_profiles.tsv``
the submitter's sample and MS profile of every file and channel.

Nothing is written unless every lookup succeeded, so a failed fetch never leaves an
``evidence/`` directory that looks complete. An existing non-empty output directory is
refused unless ``force`` is set, and then replaced as a whole.
"""

from __future__ import annotations

import importlib.util
import json
import os
import re
import shutil
import sys
import tempfile
import urllib.error
import urllib.parse
from functools import lru_cache
from pathlib import Path
from types import ModuleType

import requests

from tools import jpost_record, massive_record
from tools.massive_raw_files import VENDOR_RAW_SUFFIXES
from tools.services import PRIDEClient

EUROPEPMC_SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "europepmc_fulltext.py"
NCBI_PMC_URL = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi?db=pmc&id={number}&rettype=xml"
_ARCHIVE_SUFFIXES = (".zip", ".gz", ".tar", ".rar", ".7z", ".bz2")
_PEAK_LIST_SUFFIXES = (".mzml", ".mzxml")
_RETRY_HINT = ("Retry once; if it fails again, gather the record per "
               "skills/sdrf-annotate/references/gather-context.md using the PRIDE and Europe PMC REST endpoints.")


class FetchError(Exception):
    """A lookup failed; the evidence would be incomplete, so nothing is written."""


@lru_cache(maxsize=1)
def europepmc() -> ModuleType:
    """Load the bundled Europe PMC full-text helper (scripts/ is not an installed package)."""
    if not EUROPEPMC_SCRIPT.exists():
        raise FetchError(f"{EUROPEPMC_SCRIPT} is missing; run sdrf-tools from an sdrf-skills checkout")
    spec = importlib.util.spec_from_file_location("europepmc_fulltext", EUROPEPMC_SCRIPT)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module  # dataclasses resolve their module through sys.modules
    spec.loader.exec_module(module)
    return module


def _unarchived(name: str) -> str:
    lower = name.lower()
    while lower.endswith(_ARCHIVE_SUFFIXES):
        lower = lower.rsplit(".", 1)[0]
    return lower


def is_vendor_raw(name: str, category: str) -> bool:
    """A run file for comment[data file]; a Sciex .wiff.scan is the .wiff's companion, not a run."""
    lower = _unarchived(name)
    if lower.endswith(".wiff.scan"):
        return False
    return category.upper() == "RAW" or lower.endswith(VENDOR_RAW_SUFFIXES)


def _https(url: str) -> str:
    return "https://" + url[len("ftp://"):] if url.startswith("ftp://") else url


def file_evidence(accession: str, files: list[dict]) -> dict:
    raw, other, urls, sizes = [], [], {}, {}
    for f in files:
        name = f.get("fileName") or ""
        if not name:
            continue
        owners = f.get("projectAccessions")
        if owners and accession not in owners:
            raise FetchError(f"PRIDE file list for {accession} contains '{name}' of {owners}")
        category = (f.get("fileCategory") or {}).get("value", "")
        (raw if is_vendor_raw(name, category) else other).append(name)
        size = f.get("fileSizeBytes")
        if isinstance(size, int) and not isinstance(size, bool) and size >= 0:
            sizes[name] = size
        for loc in f.get("publicFileLocations") or []:
            if loc.get("name") == "FTP Protocol" and loc.get("value"):
                urls[name] = _https(loc["value"])
    if not raw and not other:
        raise FetchError(
            f"PRIDE lists no files for {accession}. A dataset hosted at MassIVE, iProX or PanoramaPublic "
            f"has an empty PRIDE file list: try `sdrf-tools massive-files {accession}` or "
            f"`sdrf-tools iprox-files {accession}`"
        )
    evidence = {"accession": accession, "files": sorted(raw), "other_files": sorted(other), "urls": urls,
                "sizes": sizes}
    if not raw:
        peaks = sorted(n for n in other if _unarchived(n).endswith(_PEAK_LIST_SUFFIXES))
        if not peaks:
            raise FetchError(f"PRIDE lists no vendor raw or mzML/mzXML file for {accession}; {len(other)} other "
                             "files found. Find the run files per gather-context.md 1.2 before annotating.")
        evidence["files"] = peaks
        evidence["other_files"] = sorted(set(other) - set(peaks))
        evidence["note"] = "no vendor raw file deposited: files are the open-format peak lists"
    return evidence


def _plain(html: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html or "")).strip()


def _epmc_record(epmc: ModuleType, identifier: str, id_type: str) -> dict | None:
    query = epmc.search_query_for_identifier(identifier, id_type)
    params = urllib.parse.urlencode({"query": query, "format": "json", "resultType": "core", "pageSize": 1})
    results = epmc.fetch_json(f"{epmc.EUROPE_PMC_BASE}/search?{params}").get("resultList", {}).get("result", [])
    return results[0] if results else None


def _manuscript_xml(epmc: ModuleType, pmcid: str) -> str | None:
    """The article from NCBI's PMC, which also serves author manuscripts; None unless it is this article with its text."""
    try:
        xml_text = epmc.fetch_text(NCBI_PMC_URL.format(number=pmcid.removeprefix("PMC")))
        root = epmc._safe_fromstring(xml_text)
    except (OSError, ValueError, SyntaxError):
        return None
    ids = {(i.text or "").strip().removeprefix("PMC") for i in root.iter("article-id")
           if i.get("pub-id-type") in ("pmc", "pmcid")}
    return xml_text if pmcid.removeprefix("PMC") in ids and root.find(".//body") is not None else None


def publication_text(reference: dict) -> str:
    """One manuscript.txt section for a PRIDE reference: full text, else abstract, else the citation."""
    epmc = europepmc()
    line = reference.get("referenceLine") or ""
    pmid = str(reference.get("pubmedID") or "").strip()
    pmid = "" if pmid == "0" else pmid
    doi = epmc.normalize_doi(reference.get("doi") or "")
    head = f"=== PUBLICATION: {line or pmid or doi}"

    record = None
    for identifier, id_type in ((pmid, "pmid"), (doi, "doi")):
        if identifier and record is None:
            record = _epmc_record(epmc, identifier, id_type)
    if record is None:
        return f"{head}\nNOT IN EUROPE PMC: no text retrieved (pmid={pmid or '-'}, doi={doi or '-'})\n"

    pmcid = epmc.normalize_pmcid(str(record.get("pmcid") or record.get("fullTextId") or ""))
    if pmcid:
        source = "Europe PMC open-access XML"
        try:
            xml_text = epmc.fetch_text(f"{epmc.EUROPE_PMC_BASE}/{pmcid}/fullTextXML")
        except urllib.error.HTTPError as exc:
            # Europe PMC answers 404, or 500 every time, for an article it holds but may not serve as XML
            if exc.code != 404 and not (exc.code == 500 and record.get("isOpenAccess") == "N"):
                raise
            source, xml_text = "NCBI PMC XML", _manuscript_xml(epmc, pmcid)
        if xml_text:
            record["resolvedPmcid"] = pmcid
            payload = epmc.build_payload(epmc._safe_fromstring(xml_text), record)
            text = epmc.render_text(payload, None, True)
            return f"{head}\nFULL TEXT: {source} ({pmcid})\n\n{text}\n"

    meta = [
        f"title: {record.get('title', '')}",
        f"journal: {(record.get('journalInfo') or {}).get('journal', {}).get('title', '')}",
        f"authors: {record.get('authorString', '')}",
        f"pmid: {record.get('pmid', '')}",
        f"doi: {record.get('doi', '')}",
    ]
    return (f"{head}\nABSTRACT ONLY: Europe PMC holds no open full text for this article\n\n"
            + "\n".join(meta) + f"\n\nABSTRACT\n{_plain(record.get('abstractText', ''))}\n")


def _jpost_dataset(accession: str, client: jpost_record.JPOSTClient) -> tuple[dict, list[dict], dict[str, str]] | None:
    """Record, file list and extra evidence files of a jPOST dataset; None when jPOST does not host it."""
    try:
        root = client.get_dataset(accession)
    except (requests.RequestException, ValueError, jpost_record.JPOSTError) as exc:
        raise FetchError(f"PRIDE has no project {accession} and the jPOST lookup failed: {exc}. {_RETRY_HINT}") from exc
    if root is None:
        return None
    return (jpost_record.project_record(root), jpost_record.file_list(root),
            {"jpost_profiles.tsv": jpost_record.profiles_tsv(root)})


def _massive_dataset(accession: str, client: massive_record.MassIVEClient,
                     paper: bool) -> tuple[dict, list[dict], dict[str, str]] | None:
    """Record and file list of a MassIVE dataset; None when MassIVE does not host it."""
    try:
        record = client.get_dataset(accession)
        if record is None:
            return None
        papers = massive_record.references(record) or (client.find_papers(record) if paper else [])
        files = massive_record.file_list(record["msv"], client.get_files(record["msv"]))
    except (requests.RequestException, ValueError, massive_record.MassIVEError) as exc:
        raise FetchError(f"PRIDE has no project {accession} and the MassIVE lookup failed: {exc}. {_RETRY_HINT}") from exc
    return massive_record.project_record(record, papers), files, {}


def fetch(accession: str, pride: PRIDEClient | None = None, paper: bool = True,
          jpost: jpost_record.JPOSTClient | None = None,
          massive: massive_record.MassIVEClient | None = None) -> dict[str, str]:
    """Gather the evidence files' contents; raises FetchError on any failed lookup.

    paper=False skips Europe PMC: only pride.json and files.json, for run-coverage checks that do not read the paper."""
    pride = pride or PRIDEClient()
    massive = massive or massive_record.MassIVEClient()
    hosted = _massive_dataset(accession, massive, paper) if accession.startswith("MSV") else None
    try:
        project = {} if hosted else pride.get_project_record(accession)
    except requests.HTTPError as exc:
        status = exc.response.status_code if exc.response is not None else None
        if status != 404:
            raise FetchError(f"PRIDE project lookup failed: {exc}. {_RETRY_HINT}") from exc
        hosted = (_jpost_dataset(accession, jpost or jpost_record.JPOSTClient())
                  or _massive_dataset(accession, massive, paper))
        if hosted is None:
            raise FetchError(
                f"PRIDE has no project {accession} (HTTP 404), and neither jPOST nor MassIVE hosts it. "
                f"iProX-hosted datasets 404 in PRIDE: try `sdrf-tools iprox-files {accession}`"
            ) from exc
    except (requests.RequestException, ValueError) as exc:
        raise FetchError(f"PRIDE project lookup failed: {exc}. {_RETRY_HINT}") from exc

    extra: dict[str, str] = {}
    if hosted:
        project, listed, extra = hosted
    else:
        try:
            listed = pride.get_all_files(accession)
        except (requests.RequestException, ValueError) as exc:
            raise FetchError(f"PRIDE file list lookup failed: {exc}. {_RETRY_HINT}") from exc
    files = file_evidence(accession, listed)

    out = {
        "pride.json": json.dumps(project, indent=2, ensure_ascii=False) + "\n",
        "files.json": json.dumps(files, indent=2, ensure_ascii=False) + "\n",
        **extra,
    }
    references = (project.get("references") or []) if paper else []
    if references:
        try:
            out["manuscript.txt"] = "\n".join(publication_text(r) for r in references)
        except (OSError, ValueError, SyntaxError) as exc:  # urllib errors are OSErrors; XML ParseError is a SyntaxError
            raise FetchError(f"Europe PMC lookup failed: {exc}. {_RETRY_HINT}") from exc
    return out


def write_evidence(out_dir: Path, contents: dict[str, str]) -> None:
    """Write into a temporary sibling directory, then swap it in, so the output is never half old."""
    out_dir.parent.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix=f".{out_dir.name}.", dir=out_dir.parent))
    umask = os.umask(0)
    os.umask(umask)
    tmp.chmod(0o777 & ~umask)  # mkdtemp makes it 0700; give it the mode a plain mkdir would
    try:
        for name, text in contents.items():
            (tmp / name).write_text(text, encoding="utf-8")
        if out_dir.exists():
            old = out_dir.with_name(f"{tmp.name}.old")
            out_dir.rename(old)
            tmp.rename(out_dir)
            shutil.rmtree(old)
        else:
            tmp.rename(out_dir)
    finally:
        if tmp.exists():
            shutil.rmtree(tmp)


def run(accession: str, out_dir: str | Path, pride: PRIDEClient | None = None, force: bool = False,
        paper: bool = True, jpost: jpost_record.JPOSTClient | None = None,
        massive: massive_record.MassIVEClient | None = None) -> int:
    accession = accession.strip().upper()
    out = Path(out_dir)
    if out.exists() and (not out.is_dir() or any(out.iterdir())) and not force:
        print(f"fetch refused: {out} already exists; remove it or pass --force", file=sys.stderr)
        return 2
    try:
        contents = fetch(accession, pride, paper, jpost, massive)
        write_evidence(out, contents)
    except FetchError as exc:
        print(f"fetch failed: {exc}\nNothing was written to {out}; do not treat it as offline evidence.",
              file=sys.stderr)
        return 2
    except Exception as exc:  # noqa: BLE001 - any other failure must still be a clear exit 2
        print(f"fetch failed: unexpected {type(exc).__name__}: {exc}\n{_RETRY_HINT}\n"
              f"Do not treat {out} as offline evidence.", file=sys.stderr)
        return 2
    files = json.loads(contents["files.json"])
    print(f"wrote {out / 'pride.json'}")
    print(f"wrote {out / 'files.json'}: {len(files['files'])} run files, {len(files['other_files'])} other files")
    if "jpost_profiles.tsv" in contents:
        print(f"wrote {out / 'jpost_profiles.tsv'}: the jPOST sample and MS profile of every file (not a PRIDE dataset)")
    if "note" in files:
        print(f"warning: {files['note']}")
    if "manuscript.txt" in contents:
        kinds = re.findall(r"^(FULL TEXT|ABSTRACT ONLY|NOT IN EUROPE PMC)", contents["manuscript.txt"], re.MULTILINE)
        print(f"wrote {out / 'manuscript.txt'}: {', '.join(k.lower() for k in kinds)}")
    elif not paper:
        print("manuscript.txt not written (--no-paper)")
    else:
        print("no publication linked in the record: manuscript.txt not written")
    return 0
