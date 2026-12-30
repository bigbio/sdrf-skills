"""Unified CLI entry point for sdrf-skills tools.

Usage:
  python -m tools check <file.sdrf.tsv>          # hallucination check
  python -m tools rules <file.sdrf.tsv>           # curation rules: organism part, label
  python -m tools structure <file.sdrf.tsv>       # structural invariants
  python -m tools score <file.sdrf.tsv>           # quality scoring
  python -m tools completeness <sdrf...> [--json]  # distance from template completeness (completeness/1)
  python -m tools qc <sdrf> [--manifest M] [--json] # QC metrics (qc/1) for a provenance entry
  python -m tools survival <agent> <curated> [--json] # share of an agent's values a curator kept (survival/1)
  python -m tools fix <file.sdrf.tsv> [-o out]    # auto-fix
  python -m tools benchmark <PXD1> <file2> ...    # benchmark suite
  python -m tools verify <ACCESSION> [--label L]   # verify single term
  python -m tools ols <query> [--ontology ONT]      # search OLS for a term
  python -m tools fetch <PXD> [--out evidence]      # PRIDE record, file list, paper -> evidence/
  python -m tools cellline lookup <name>           # curated cell line lookup
  python -m tools massive-files <PXD|MSV|task>     # MassIVE raw/acquisition file resolver
  python -m tools iprox-files <PXD|IPX>            # iProX raw file resolver
  python -m tools review-gate <command>             # independent-review receipt gate
  python -m tools conflict-backfill candidates|apply # structured conflicts for prose disagreements
  python -m tools schema-check <file.json>          # evidence manifest / review report vs. its JSON Schema
  python -m tools manifest-coverage <sdrf> <manifest> # columns with values but no evidence claim
  python -m tools unavailable <manifest|dir ...>    # sources a manifest could not read; re-run candidates
  python -m tools blockers <manifest|dir ...>       # why datasets are blocked, counted by reason
  python -m tools manifest-scope <sdrf> <manifest>  # cells each scoped claim resolves to, and value mismatches
  python -m tools digest <file.sdrf.tsv>            # content SHA-256 (CRLF and lone CR folded to LF)
  python -m tools provenance append|check|summary|errors   # the SDRF's provenance record (<stem>.provenance.json)
  python -m tools audit-existing <file.sdrf.tsv>    # audit an already-annotated dataset
  python -m tools audit-corpus --root <bigbio> [--accessions list.txt]  # campaign/corpus triage
  python -m tools bruker-dia <url|path>             # DIA windows from Bruker analysis.tdf
  python -m tools search-params <path> [--json]     # extract search parameters from engine config
  python -m tools npx-to-sdrf <file.parquet>        # Olink NPX parquet → SDRF AP
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path


def cmd_check(args: argparse.Namespace) -> int:
    from tools.hallucination import detect_hallucinations
    report = detect_hallucinations(
        args.sdrf_file,
        verify_online=not args.offline,
        spec_path=args.spec,
    )
    print(report.summary())

    if report.unimod_swaps:
        print("\nUNIMOD Swaps:")
        for s in report.unimod_swaps:
            print(f"  Row(s) {s.rows}: {s.wrong_accession} -> {s.correct_accession} ({s.correct_name})")

    if report.hallucinated:
        print("\nHallucinated:")
        for h in report.hallucinated:
            print(f"  Row(s) {h.rows}: '{h.label}' in {h.column}")

    if report.mismatched:
        print("\nMismatched:")
        for m in report.mismatched:
            print(f"  Row(s) {m.rows}: expected '{m.expected_label}', got '{m.actual_label}'")

    for title, notes in (("Cellosaurus only (no ontology term)", report.cellosaurus_only),
                         ("Unverified", report.unverified)):
        if notes:
            print(f"\n{title}:")
            for n in notes:
                print(f"  Row(s) {n.rows}: '{n.label}' in {n.column} - {n.reason}")

    return 0 if report.is_clean else 1


def cmd_structure(args: argparse.Namespace) -> int:
    from tools.structure import check_structure
    findings = check_structure(args.sdrf_file)
    if not findings:
        print("Structure OK: acquisition, template declaration and column order are consistent.")
        return 0
    print(f"{len(findings)} structural problem(s):")
    for finding in findings:
        print(f"  {finding}")
    return 1


def cmd_contract(args: argparse.Namespace) -> int:
    from tools.contract import render_json, render_text, template_contract
    try:
        c = template_contract(args.templates, args.terms)
    except ValueError as e:
        print(f"error: {e}")
        return 2
    print(render_json(c) if args.json else render_text(c))
    return 0


def cmd_build(args: argparse.Namespace) -> int:
    from tools.build import BuildError, build
    try:
        return build(args.samples, args.technical, args.files, args.templates, args.output,
                     args.runs)
    except (BuildError, ValueError) as e:
        print(f"build refused: {e}")
        return 2


def cmd_doctor(args: argparse.Namespace) -> int:
    """Is everything the skills need installed? One line per dependency, exit 1 if the validator is missing."""
    import importlib.util
    import shutil

    from tools.column_ontology_map import resolve_terms_tsv
    rows = []
    ok = shutil.which("parse_sdrf") is not None
    rows.append((ok, "parse_sdrf (sdrf-pipelines)", "pip install 'sdrf-pipelines[ontology]'"))
    rows.append((importlib.util.find_spec("sdrf_pipelines") is not None, "sdrf_pipelines importable by this interpreter",
                 "install sdrf-pipelines into the interpreter that runs sdrf-tools"))
    rows.append((shutil.which("sdrf-tools") is not None, "sdrf-tools on PATH", "pip install -e <sdrf-skills checkout>"))
    rows.append((resolve_terms_tsv(args.terms) is not None, "spec TERMS.tsv", "git submodule update --init --recursive"))
    rows.append((shutil.which("prideqc") is not None, "prideqc (optional: raw-file verification)",
                 "uv tool install prideQC  (its own environment: it pins sdrf-pipelines<0.2)"))
    for good, what, fix in rows:
        print(f"  {'ok ' if good else 'MISSING'}  {what}" + ("" if good else f"  ->  {fix}"))
    return 0 if rows[0][0] else 1


def cmd_score(args: argparse.Namespace) -> int:
    from tools.completeness import score_sdrf
    report = score_sdrf(args.sdrf_file)
    print(report.summary())
    return 0


def cmd_rules(args: argparse.Namespace) -> int:
    from tools.sample_rules import main as rules_main
    return rules_main(args.sdrf_file, record=args.record, files=args.files, offline=args.offline, as_json=args.json)


def cmd_completeness(args: argparse.Namespace) -> int:
    from tools.template_completeness import main as completeness_main
    return completeness_main(args.sdrf_files, args.templates, args.json)


def cmd_qc(args: argparse.Namespace) -> int:
    from tools.qc import main as qc_main
    return qc_main(args.sdrf_file, args.templates, args.manifest, ols=args.ols, parse_sdrf=not args.no_parse_sdrf,
                   as_json=args.json, out=args.out)


def cmd_survival(args: argparse.Namespace) -> int:
    from tools.qc import survival_main
    return survival_main(args.agent_sdrf, args.curated_sdrf, as_json=args.json)


def cmd_fix(args: argparse.Namespace) -> int:
    from pathlib import Path

    from tools.sdrf_fixer import fix_sdrf
    fixed, report = fix_sdrf(args.sdrf_file)
    print(report.changelog())
    if args.output:
        Path(args.output).write_text(fixed)
        print(f"\nFixed SDRF written to: {args.output}")
    return 0


def cmd_benchmark(args: argparse.Namespace) -> int:
    from tools.benchmark import BenchmarkSuite
    pxd = [s for s in args.sources if s.upper().startswith("PXD")]
    local = [s for s in args.sources if not s.upper().startswith("PXD")]
    suite = BenchmarkSuite(verify_online=args.online)
    report = suite.run(pxd_accessions=pxd, local_files=local)
    print(report.summary())
    return 0


def cmd_verify(args: argparse.Namespace) -> int:
    import requests
    try:
        return _verify(args)
    except requests.RequestException as e:
        print(f"OLS lookup failed: {e}", file=sys.stderr)
        return 2


def _verify(args: argparse.Namespace) -> int:
    from tools.ols_client import OLSClient
    client = OLSClient()
    if args.label:
        result = client.verify_accession(args.accession, args.label)
        print(f"Accession: {result.accession}")
        print(f"Exists: {result.exists}")
        print(f"Label match: {result.label_match}")
        if result.resolved_term:
            print(f"OLS label: {result.resolved_term.label}")
            print(f"Ontology: {result.resolved_term.ontology_name}")
        if result.message:
            print(f"Message: {result.message}")
        return 0 if result.exists and result.label_match else 1
    else:
        term = client.resolve_accession(args.accession)
        if term:
            print(f"Accession: {term.short_form}")
            print(f"Label: {term.label}")
            print(f"Ontology: {term.ontology_name}")
            print(f"Description: {term.description}")
            if term.synonyms:
                print(f"Synonyms: {', '.join(term.synonyms[:5])}")
        else:
            print(f"Accession {args.accession} not found in OLS")
            return 1
    return 0


def cmd_ols(args: argparse.Namespace) -> int:
    import requests

    from tools.ols_client import OLSClient
    ontology = ",".join(args.ontology) if args.ontology else None
    try:
        terms = OLSClient().search_term(args.query, ontology_id=ontology, exact=args.exact, rows=args.rows)
    except requests.RequestException as e:
        print(f"OLS search failed: {e}", file=sys.stderr)
        return 2
    if not terms:
        print(f"no OLS match for '{args.query}'" + (f" in {ontology}" if ontology else ""))
        return 1
    for t in terms:
        obsolete = "\tOBSOLETE" if t.is_obsolete else ""
        print(f"{t.short_form.replace('_', ':', 1)}\t{t.label}\t{t.ontology_name}{obsolete}")
    return 0


def cmd_fetch(args: argparse.Namespace) -> int:
    from tools.fetch_record import run
    return run(args.accession, args.out, force=args.force, paper=not args.no_paper)


def cmd_channel_evidence(args: argparse.Namespace) -> int:
    from tools.channel_evidence import run
    return run(args.accession, args.out, model=args.model, answer=args.answer)


def cmd_massive_files(args: argparse.Namespace) -> int:
    from tools.massive_raw_files import run_cli

    argv = [args.accession]
    if args.mode:
        argv.extend(["--mode", args.mode])
    if args.format:
        argv.extend(["--format", args.format])
    if args.ftp_url:
        argv.extend(["--ftp-url", args.ftp_url])
    if args.summary_only:
        argv.append("--summary-only")
    return run_cli(argv)


def bundle_version(root: Path | None = None) -> str | None:
    """The sdrf-skills bundle the skills ran from: the plugin version, plus the commit when the bundle itself is a
    git checkout (e.g. '0.3.0+g1a2b3c4'; '.dirty' when skills/ has uncommitted changes, '.unchecked' when that
    could not be determined). None outside a bundle (no .claude-plugin/plugin.json next to tools/, as in a
    non-editable install), so the commit of a repository that merely contains the install is never reported.

    An agent following an sdrf-* skill gets this as its actor.version, so a recorded change can be tied to the
    skill text that produced it, not only to the model."""
    import json
    import os
    import subprocess

    root = (root or Path(__file__).resolve().parent.parent).resolve()
    try:
        version = json.loads((root / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8")).get("version")
    except (OSError, ValueError):
        return None
    if not isinstance(version, str) or not version.strip():
        return None
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}

    def git(*args: str) -> str | None:
        try:
            out = subprocess.run(["git", "-C", str(root), *args], capture_output=True, check=False, text=True,
                                 timeout=5, env=env)
        except (OSError, subprocess.SubprocessError):
            return None
        return out.stdout.strip() if out.returncode == 0 else None

    top = git("rev-parse", "--show-toplevel")
    if not top or Path(top).resolve() != root:
        return version
    commit = git("rev-parse", "--short", "HEAD")
    if not commit:
        return version
    status = git("status", "--porcelain", "--untracked-files=no", "--", "skills")
    suffix = ".unchecked" if status is None else (".dirty" if status else "")
    return f"{version}+g{commit}{suffix}"


def cmd_schema_check(args: argparse.Namespace) -> int:
    import json

    from tools.json_schema import SCHEMAS, manifest_errors
    if args.print_schema:
        if args.file:
            print("error: --print-schema takes no file; run it on its own")
            return 2
        print(SCHEMAS[args.print_schema].read_text(encoding="utf-8"), end="")
        return 0
    if not args.file:
        print("error: give a JSON file to check, or --print-schema <name>")
        return 2
    try:
        document = json.loads(Path(args.file).read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError) as e:
        print(f"error: cannot read {args.file}: {e}")
        return 2
    schema = args.schema
    if schema is None:
        if isinstance(document, dict) and isinstance(document.get("entries"), list):
            schema = "provenance-record"
        elif isinstance(document, dict) and str(document.get("metric_version", "")).startswith("qc/"):
            schema = "qc-report"
        elif isinstance(document, dict) and str(document.get("metric_version", "")).startswith("survival/"):
            schema = "survival-report"
        elif isinstance(document, dict) and str(document.get("metric_version", "")).startswith("unavailable/"):
            schema = "unavailable-report"
        elif isinstance(document, dict) and "metric_version" in document:
            schema = "template-completeness"
        elif isinstance(document, dict) and "verdict" in document:
            schema = "review-report"
        else:
            schema = "evidence-manifest"
    if schema == "provenance-record":
        from tools.provenance import record_errors
        errors = record_errors(document)
    elif schema == "review-report":
        from tools.review_gate import ReviewGateError, report_schema_errors
        try:
            errors = report_schema_errors(document)
        except ReviewGateError as e:
            print(f"error: {e}")
            return 2
    elif schema in ("template-completeness", "qc-report", "survival-report", "unavailable-report"):
        from tools.json_schema import load_schema, schema_errors
        errors = schema_errors(load_schema(schema), document)
    else:
        errors = manifest_errors(document)
    if schema == "evidence-manifest":
        from tools.json_schema import manifest_warnings
        for warning in manifest_warnings(document):
            print(f"warning: {warning}")
    if schema == "review-report" and not errors:
        from tools.json_schema import report_warnings
        for warning in report_warnings(document):
            print(f"warning: {warning}")
    if not errors:
        print(f"{args.file}: valid {schema}")
        if schema == "evidence-manifest":
            from tools.json_schema import (
                blocker_summary,
                conflict_summary,
                observation_summary,
                unavailable_summary,
            )
            print(conflict_summary(document))
            for line in (observation_summary(document), unavailable_summary(document), blocker_summary(document)):
                if line:
                    print(line)
        return 0
    print(f"{args.file}: {len(errors)} problem(s) against the {schema} schema:")
    for error in errors:
        print(f"  - {error}")
    return 1


def cmd_iprox_files(args: argparse.Namespace) -> int:
    from tools.iprox_raw_files import run_cli

    argv = [args.accession]
    if args.mode:
        argv.extend(["--mode", args.mode])
    if args.format:
        argv.extend(["--format", args.format])
    if args.subproject:
        for sub in args.subproject:
            argv.extend(["--subproject", sub])
    if args.record:
        argv.extend(["--record", args.record])
    if args.px_xml:
        argv.extend(["--px-xml", args.px_xml])
    if args.timeout:
        argv.extend(["--timeout", str(args.timeout)])
    return run_cli(argv)


def cmd_cellline(args: argparse.Namespace) -> int:
    from pathlib import Path

    from tools.cellline_db import CellLineDatabase, annotate_sdrf_celllines, organism_part_line, suggestion_text

    if args.cellline_command == "lookup":
        db = CellLineDatabase()
        db.load(args.db)
        result = db.find(args.name)
        if result.entry:
            e = result.entry
            print(f"Cell line: {e.cell_line}")
            print(f"Match: {result.match_type} (confidence: {result.confidence:.2f})")
            print(f"Cellosaurus: {e.cellosaurus_name} ({e.cellosaurus_accession})")
            print(f"Organism: {e.organism}")
            print(f"Disease: {e.disease}")
            print(f"Organism part: {organism_part_line(e)}")
            print(f"Sampling site: {e.sampling_site}")
            print(f"Cell type: {e.cell_type}")
            print(f"Age: {e.age}, Sex: {e.sex}")
            if e.synonyms:
                print(f"Synonyms: {'; '.join(e.synonyms[:10])}")
        else:
            print(f"'{args.name}' not found in database" + suggestion_text(result))
            return 1

    elif args.cellline_command == "annotate":
        enriched, report = annotate_sdrf_celllines(args.sdrf_file, db_path=args.db)
        print(report.summary())
        if args.output:
            Path(args.output).write_text(enriched)
            print(f"\nEnriched SDRF written to: {args.output}")

    elif args.cellline_command == "stats":
        db = CellLineDatabase()
        db.load(args.db)
        print(f"Cell Line Database: {db.size} entries, {len(db._index)} indexed names")

    return 0

def cmd_review_gate(args: argparse.Namespace) -> int:
    from tools.review_gate import run_cli

    return run_cli(args.review_gate_args)


def cmd_conflict_backfill(args: argparse.Namespace) -> int:
    from tools.conflict_backfill import run_cli

    return run_cli(args.conflict_backfill_args)


def cmd_manifest_coverage(args: argparse.Namespace) -> int:
    import json

    from tools.manifest_coverage import check_coverage

    try:
        report = check_coverage(args.sdrf_file, args.manifest)
    except (OSError, ValueError) as e:
        print(f"error: {e}")
        return 2
    print(json.dumps(report.to_dict(), indent=2) if args.json else report.render())
    return 0 if report.is_covered else 1


def cmd_blockers(args: argparse.Namespace) -> int:
    from tools.blockers import main as blockers_main
    return blockers_main(args.paths, reasons=args.reason, as_json=args.json)


def cmd_unavailable(args: argparse.Namespace) -> int:
    from tools.unavailable import main as unavailable_main
    return unavailable_main(args.paths, as_json=args.json)


def cmd_manifest_scope(args: argparse.Namespace) -> int:
    import json

    from tools.manifest_scope import check_scope

    report = check_scope(args.sdrf_file, args.manifest)
    print(json.dumps(report.to_dict(), indent=2) if args.json else report.render())
    return report.exit_code


def cmd_digest(args: argparse.Namespace) -> int:
    from tools.manifest_scope import ScopeInputError, digest

    try:
        print(digest(args.file))
    except ScopeInputError as e:
        # stderr, so `sha=$(sdrf-tools digest f)` never captures the message as a digest
        print(f"error: {e}", file=sys.stderr)
        return 2
    return 0


def cmd_provenance(args: argparse.Namespace) -> int:
    import json

    from tools.provenance import (
        ProvenanceInputError,
        append,
        check,
        load_reasons,
        parse_address,
        parse_reason,
        parse_reason_rule,
        reasons_template,
        summarise,
    )

    try:
        if args.provenance_command == "check":
            report = check(args.sdrf_file, record_path=args.record, evidence=args.evidence,
                           base_sdrf=args.base_sdrf, base_record=args.base_record,
                           require_review=args.require_review, diff_from=args.diff_from,
                           require_reasons=args.require_reasons)
            print(json.dumps(report.to_dict(), indent=2) if args.json else report.render())
            return report.exit_code
        if args.provenance_command == "summary":
            corpus = summarise(args.paths, trail=args.trail)
            print(json.dumps(corpus.to_dict(), indent=2) if args.json else corpus.render())
            return corpus.exit_code
        if args.provenance_command == "errors":
            from tools.error_stats import collect
            stats = collect(args.paths)
            print(json.dumps(stats.to_dict(args.model, args.min_files), indent=2, ensure_ascii=False) if args.json
                  else stats.render(args.model, args.min_files, args.top))
            return stats.exit_code
        if args.reasons_template:
            if not args.diff_from:
                print("error: --reasons-template needs --diff-from <the SDRF before the step>", file=sys.stderr)
                return 2
            print(json.dumps(reasons_template(args.diff_from, args.sdrf_file), indent=2, ensure_ascii=False))
            return 0
        if args.independent and args.verdict is None:
            print("error: --independent goes with --verdict", file=sys.stderr)
            return 2
        changes = None
        if args.columns is not None or args.cells_changed is not None or args.runs:
            if args.columns is None or args.cells_changed is None:
                print("error: --columns and --cells-changed go together", file=sys.stderr)
                return 2
            changes = {"columns": args.columns, "cells_changed": args.cells_changed}
            if args.runs:
                changes["runs"] = args.runs
        cost = {k: v for k, v in (("input_tokens", args.input_tokens), ("output_tokens", args.output_tokens),
                                  ("usd", args.usd)) if v is not None}
        version = args.version
        if version is None and args.actor_kind == "agent" and args.actor_name.startswith("sdrf-"):
            version = bundle_version()
        actor = {"kind": args.actor_kind, "name": args.actor_name, "version": version,
                 "model": args.model, "effort": args.effort, "role": args.role}
        messages: list[str] = []
        path, entry = append(
            args.sdrf_file, step=args.step, actor=actor, record_path=args.record, base_sdrf=args.base_sdrf,
            dataset=args.dataset, review_report=args.review_report, verdict=args.verdict,
            independent=args.independent, findings=args.findings, changes=changes, diff_from=args.diff_from,
            addresses=[parse_address(a) for a in args.addresses or []], evidence=args.evidence,
            cost=cost or None, note=args.note, recorded_at=args.recorded_at,
            keep_evidence_digest=args.keep_evidence_digest,
            reasons=(load_reasons(args.reasons) if args.reasons else [])
            + [parse_reason_rule(r) for r in args.reason or []],
            reason_default=parse_reason(args.reason_default) if args.reason_default else None,
            qc=args.qc,
            messages=messages,
        )
    except ProvenanceInputError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    for message in messages:
        print(message, file=sys.stderr)
    print(f"{path}: entries[{entry['index']}] {entry['step']} by {entry['actor']['name']} "
          f"({entry['actor']['role']}), sha256 {entry['sha256_after'][:12]}")
    return 0


def cmd_audit_existing(args: argparse.Namespace) -> int:
    """Audit an SDRF that already exists for a dataset, before re-annotating it."""
    import json
    from pathlib import Path

    from tools.existing_annotation import audit

    runs = None
    if args.runs:
        runs_text = Path(args.runs).read_text(encoding="utf-8-sig")
        if runs_text.lstrip().startswith("{"):
            # files.json from `sdrf-tools fetch`: the run names are under "files"
            runs = list(json.loads(runs_text)["files"])
        else:
            runs = [ln.strip() for ln in runs_text.splitlines() if ln.strip()]
    organisms = args.organism or None

    report = audit(
        Path(args.sdrf_file).read_text(encoding="utf-8-sig"),
        deposited_runs=runs,
        pride_organisms=organisms,
        accession=args.accession or "",
    )
    if args.json:
        print(json.dumps(report.to_dict(), indent=1))
        return 1 if report.blockers else 0
    print(report.render())
    print(f"\nsuggested action: {report.recommendation}")
    if not args.runs or not organisms:
        skipped = [n for n, v in (("--runs", args.runs), ("--organism", organisms)) if not v]
        print(f"note: {', '.join(skipped)} not supplied, so those checks were SKIPPED (not passed)")
    # Exit non-zero only for blockers, so this can gate a workflow without
    # blocking on convention drift.
    return 1 if report.blockers else 0


def cmd_audit_corpus(args: argparse.Namespace) -> int:
    """Triage a campaign accession list (or whole BigBio checkout) vs datasets/sandbox/local."""
    import json
    from pathlib import Path

    from tools.corpus_audit import (
        audit_corpus,
        discover_all_accessions,
        load_accessions,
    )

    root = Path(args.root)
    if not root.is_dir():
        print(f"error: --root not a directory: {root}")
        return 2

    if args.accessions:
        accessions = load_accessions(Path(args.accessions))
        if not accessions:
            print(f"error: no accessions found in {args.accessions}")
            return 2
    else:
        accessions = discover_all_accessions(root)

    if args.limit is not None:
        accessions = accessions[: max(0, args.limit)]

    local = Path(args.local_annotations) if args.local_annotations else None
    if local is not None and not local.is_dir():
        print(f"error: --local-annotations not a directory: {local}")
        return 2

    report = audit_corpus(
        root,
        accessions,
        local_annotations=local,
        deep=bool(args.deep),
        check_review=not args.no_review_gate,
    )

    if args.output:
        out = Path(args.output)
        out.parent.mkdir(parents=True, exist_ok=True)
        if args.json or out.suffix.lower() == ".json":
            out.write_text(json.dumps(report.to_dict(), indent=2) + "\n")
        elif out.suffix.lower() == ".tsv":
            out.write_text(report.render_tsv())
        else:
            out.write_text(report.render_text(max_rows=args.max_rows))
        print(f"wrote {out}")

    if args.json and not args.output:
        print(json.dumps(report.to_dict(), indent=2))
    elif args.tsv and not args.output:
        print(report.render_tsv(), end="")
    else:
        print(report.render_text(max_rows=args.max_rows), end="")

    # Non-zero when any blocker-severity finding exists (showcase gate).
    blockers = sum(1 for r in report.records if r.severity == "blocker")
    return 1 if blockers else 0


def cmd_curated(args: argparse.Namespace) -> int:
    """Summarise the community-curated SDRFs for accessions, as JSON."""
    import json

    from tools.existing_annotation import curated_files, fetch_curated, summarize

    try:
        found = curated_files(args.accessions)
        out = {acc: [{"file": p, **summarize(fetch_curated(p))} for p in paths]
               for acc, paths in found.items()}
    except Exception as e:  # noqa: BLE001 — any failure means "unknown", never "not curated"
        print(f"curated lookup failed: {e}", file=sys.stderr)
        return 2
    print(json.dumps(out, indent=1))
    return 0


def cmd_bruker_dia(args: argparse.Namespace) -> int:
    """Read DIA isolation windows out of a Bruker .d archive without downloading it."""
    import json

    from tools.bruker_tdf import (
        ZipRangeError,
        analyze,
        describe_isolation_window,
        render,
    )

    try:
        acq = analyze(args.source)
    except ZipRangeError as exc:
        print(f"error: {exc}")
        return 2
    if args.json:
        print(json.dumps({
            "source": acq.source,
            "instrument": acq.properties.get("InstrumentName"),
            "windows": [vars(w) for w in acq.windows],
            "isolation_window": describe_isolation_window(acq),
        }, indent=2))
    else:
        print(render(acq))
    return 0


def cmd_reconcile(args: argparse.Namespace) -> int:
    """Reconcile an SDRF's values against the archive record they came from."""
    import json
    from pathlib import Path

    from tools.record_reconcile import reconcile

    record = json.loads(Path(args.record).read_text(encoding="utf-8-sig"))
    # PRIDE's /projects/{acc} endpoint nests the fields under a "project" key; the search
    # endpoint returns them flat. Accept either.
    if "project" in record and isinstance(record["project"], dict):
        record = record["project"]

    text = Path(args.sdrf_file).read_text(encoding="utf-8-sig")
    lines = text.splitlines()
    if not lines:
        print("empty SDRF")
        return 1
    header = [h.strip() for h in lines[0].split("\t")]
    rows = []
    for line in lines[1:]:
        if not line.strip():
            continue
        cells = line.split("\t")
        row: dict[str, str] = {}
        for name, value in zip(header, cells):
            # A repeated column (cleavage agent, modification parameters) must not be
            # collapsed to its last value the way csv.DictReader would.
            row[name] = value if name not in row else f"{row[name]}|{value}"
        rows.append(row)

    report = reconcile(record, rows, accession=args.accession or "")
    print(report.render())
    return 1 if report.blockers else 0


def cmd_search_params(args: argparse.Namespace) -> int:
    """Extract search parameters from a deposited search-engine config file."""
    import sqlite3

    from tools.search_params import extract, render_json, render_text

    try:
        params = extract(args.path)
    except (OSError, ValueError, SyntaxError, sqlite3.DatabaseError) as e:  # SyntaxError: XML ParseError
        print(f"error: {e}")
        return 2
    print(render_json(params) if args.json else render_text(params))
    return 0


def cmd_npx_to_sdrf(args: argparse.Namespace) -> int:
    from tools.NPXtoSDRF import run_cli

    argv = [args.npx_file]
    if args.output:
        argv.extend(["-o", args.output])
    for template in args.template or []:
        argv.extend(["--template", template])
    if args.organism:
        argv.extend(["--organism", args.organism])
    if args.organism_part:
        argv.extend(["--organism-part", args.organism_part])
    if args.disease:
        argv.extend(["--disease", args.disease])
    if args.sample_matrix:
        argv.extend(["--sample-matrix", args.sample_matrix])
    if args.age:
        argv.extend(["--age", args.age])
    if args.sex:
        argv.extend(["--sex", args.sex])
    if args.platform:
        argv.extend(["--platform", args.platform])
    if args.data_file:
        argv.extend(["--data-file", args.data_file])
    if args.sample_metadata:
        argv.extend(["--sample-metadata", args.sample_metadata])
    if args.templates_dir:
        argv.extend(["--templates-dir", str(args.templates_dir)])
    if args.inspect:
        argv.append("--inspect")
    if args.no_clinical:
        argv.append("--no-clinical")
    if args.quiet:
        argv.append("-q")
    return run_cli(argv)


def _count(text: str) -> int:
    value = int(text)
    if value < 0:
        raise argparse.ArgumentTypeError("must be 0 or more")
    return value


def main() -> None:
    # Commands that parse their own arguments: argparse.REMAINDER does not take a leading option such as --help.
    passthrough = {"review-gate": "tools.review_gate", "conflict-backfill": "tools.conflict_backfill"}
    if len(sys.argv) > 1 and sys.argv[1] in passthrough:
        import importlib

        sys.exit(importlib.import_module(passthrough[sys.argv[1]]).run_cli(sys.argv[2:]))
    parser = argparse.ArgumentParser(
        prog="python -m tools",
        description="SDRF annotation tools — hallucination detection, quality scoring, auto-fixing",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    # check
    p = subparsers.add_parser("check", help="Check SDRF for ontology hallucinations")
    p.add_argument("sdrf_file")
    p.add_argument("--offline", action="store_true")
    p.add_argument("--spec", default=None)

    # rules
    p = subparsers.add_parser(
        "rules", help="Curation rules of sdrf-annotated-datasets: organism part and label (exit 1 on a blocker)"
    )
    p.add_argument("sdrf_file")
    p.add_argument("--record", default=None, help="PRIDE project JSON (quantificationMethods, identifiedPTMStrings)")
    p.add_argument("--files", default=None, help="evidence/files.json; its mqpar.xml urls are read")
    p.add_argument("--offline", action="store_true", help="Classify organisms from the offline table only")
    p.add_argument("--json", action="store_true")

    # structure
    p = subparsers.add_parser(
        "structure", help="Check SDRF structural invariants (acquisition, templates, column order)"
    )
    p.add_argument("sdrf_file")

    # contract
    p = subparsers.add_parser(
        "contract",
        help="Print the column contract (order, requirement, value form, reserved words) for a template union",
    )
    p.add_argument("-t", "--template", dest="templates", action="append", required=True,
                   help="Template name, optionally pinned as name@version; repeat for a union (e.g. -t ms-proteomics@2.0.0 -t human)")
    p.add_argument("--terms", default=None, help="Path to TERMS.tsv (default: bundled spec)")
    p.add_argument("--json", action="store_true", help="Machine-readable output")

    # build
    p = subparsers.add_parser(
        "build",
        help="Expand samples.tsv + technical.tsv into a structurally valid SDRF (never guesses a channel map)",
    )
    p.add_argument("--samples", required=True, help="One row per source: source name, files, label, characteristics...")
    p.add_argument("--technical", default=None, help="Two columns 'column','value'; '|' separates multiple values")
    p.add_argument("--runs", default=None,
                   help="Optional per-data-file overrides: a 'data file' column plus comment[...] columns "
                        "whose non-empty cells replace that run's value (e.g. collision energy per run)")
    p.add_argument("--files", required=True, help="files.json: the raw file names in scope")
    p.add_argument("-t", "--template", dest="templates", action="append", required=True)
    p.add_argument("-o", "--output", required=True)

    # doctor
    p = subparsers.add_parser("doctor", help="Check that parse_sdrf, sdrf-tools, the spec and prideqc are available")
    p.add_argument("--terms", default=None, help="Path to TERMS.tsv (default: bundled spec)")

    # score
    p = subparsers.add_parser("score", help="Score SDRF quality (0-100)")
    p.add_argument("sdrf_file")

    # completeness
    p = subparsers.add_parser(
        "completeness",
        help="How far an SDRF is from complete for its templates: per-column fill, missing columns, "
             "one 0..1 score (metric completeness/1)",
    )
    p.add_argument("sdrf_files", nargs="+", metavar="sdrf")
    p.add_argument("-t", "--template", dest="templates", action="append", default=None,
                   help="Score against this template (name or name@version) instead of the file's "
                        "comment[sdrf template] declaration; repeat for a union")
    p.add_argument("--json", action="store_true",
                   help="Machine-readable output (schema: tools/schemas/template-completeness.schema.json)")

    # qc
    p = subparsers.add_parser(
        "qc",
        help="QC metrics of one SDRF (metric qc/1): completeness by class, reanalysis readiness, validation, "
             "ontology, design checks, evidence coverage; for `provenance append --qc`",
    )
    p.add_argument("sdrf_file", metavar="sdrf")
    p.add_argument("-t", "--template", dest="templates", action="append", default=None,
                   help="Score against this template (name or name@version) instead of the file's "
                        "comment[sdrf template] declaration; repeat for a union")
    p.add_argument("--manifest", default=None,
                   help="Evidence manifest for the evidence metrics (default: <stem>.evidence.json next to the "
                        "SDRF, when it exists)")
    p.add_argument("--ols", action="store_true",
                   help="Check ontology values against OLS (network) instead of the offline structural check, "
                        "and let parse_sdrf validate ontology terms. Like `sdrf-tools check` online, this sends "
                        "cell values to OLS, UNIMOD and, for cell lines OLS lacks, Cellosaurus")
    p.add_argument("--no-parse-sdrf", action="store_true",
                   help="Do not run parse_sdrf even when it is installed (validation records it as not run)")
    p.add_argument("--json", action="store_true",
                   help="Machine-readable output (schema: tools/schemas/qc-report.schema.json)")
    p.add_argument("-o", "--out", default=None, help="Also write the JSON report to this file")

    # survival
    p = subparsers.add_parser(
        "survival",
        help="Share of the values of an agent's SDRF version that a later curated version kept (survival/1)",
    )
    p.add_argument("agent_sdrf", metavar="agent-sdrf", help="The SDRF as the agent left it")
    p.add_argument("curated_sdrf", metavar="curated-sdrf", help="A later version a curator corrected")
    p.add_argument("--json", action="store_true",
                   help="Machine-readable output (schema: tools/schemas/survival-report.schema.json)")

    # fix
    p = subparsers.add_parser("fix", help="Auto-fix common SDRF errors")
    p.add_argument("sdrf_file")
    p.add_argument("-o", "--output")

    # benchmark
    p = subparsers.add_parser("benchmark", help="Benchmark SDRF quality across datasets")
    p.add_argument("sources", nargs="+")
    p.add_argument("--online", action="store_true")

    # massive-files
    p = subparsers.add_parser(
        "massive-files",
        help="Resolve/list MassIVE raw or acquisition files for a PXD/MSV accession",
    )
    p.add_argument("accession", help="PXD accession, MassIVE MSV accession, or MassIVE task id")
    p.add_argument(
        "--mode",
        choices=("raw", "acquisition", "all"),
        default="raw",
    )
    p.add_argument(
        "--format",
        choices=("text", "tsv", "json"),
        default="text",
    )
    p.add_argument("--ftp-url")
    p.add_argument("--summary-only", action="store_true")

    # iprox-files
    p = subparsers.add_parser(
        "iprox-files",
        help="Resolve/list iProX raw or deposited files for an IPX project or PXD accession",
    )
    p.add_argument("accession", help="iProX project/subproject id (IPX##########) or PXD accession")
    p.add_argument(
        "--mode",
        choices=("raw", "all"),
        default="raw",
    )
    p.add_argument(
        "--format",
        choices=("text", "tsv", "json"),
        default="text",
    )
    p.add_argument("--subproject", action="append", default=None,
                   help="only emit files of this subproject id (repeatable)")
    p.add_argument("--record", default=None,
                   help="also write a reconcile-compatible record JSON to this path")
    p.add_argument("--px-xml", default=None,
                   help="PX XML to parse (path, URL, or 'auto' for the canonical location)")
    p.add_argument("--timeout", type=int, default=None)

    # verify
    p = subparsers.add_parser("verify", help="Verify a single ontology accession")
    p.add_argument("accession", help="e.g. UNIMOD:1, MS:1001911")
    p.add_argument("--label", help="Expected label to verify against")

    # ols
    p = subparsers.add_parser("ols", help="Search OLS for an ontology term (label -> accession)")
    p.add_argument("query", help="e.g. 'breast carcinoma', 'Q Exactive HF-X'")
    p.add_argument("--ontology", action="append", default=None,
                   help="Restrict to an ontology id (repeatable), e.g. --ontology mondo --ontology efo")
    p.add_argument("--exact", action="store_true", help="Exact label/synonym match only")
    p.add_argument("--rows", type=int, default=10)

    # fetch
    p = subparsers.add_parser(
        "fetch",
        help="Fetch a PRIDE (or jPOST, MassIVE) project record, raw file list and linked paper into evidence/ "
             "(exit 2 = refused or a lookup failed; nothing was written)",
    )
    p.add_argument("accession", help="PXD accession (or JPST for a jPOST dataset, MSV for a MassIVE one)")
    p.add_argument("--out", default="evidence", help="Output directory (default: evidence)")
    p.add_argument("--force", action="store_true", help="Replace an existing non-empty output directory")
    p.add_argument("--no-paper", action="store_true",
                   help="Skip Europe PMC: write only pride.json and files.json (enough for run coverage)")

    # channel-evidence
    p = subparsers.add_parser(
        "channel-evidence",
        help="Gather the paper, its supplementary tables and the deposit's design files for a multiplexed study, "
             "write the question for a model, and keep only answer entries whose quote is in the named source",
    )
    p.add_argument("accession", help="PXD accession")
    p.add_argument("--out", default="evidence", help="Output directory (default: evidence)")
    p.add_argument("--model", help="Model id on an OpenAI-compatible gateway (URL in SDRF_LLM_BASE_URL, https; key in LITELLM_API_KEY)")
    p.add_argument("--answer", help="JSON answer an agent wrote from channel_bundle.txt; verified instead of calling a model")

    # cellline
    p = subparsers.add_parser("cellline", help="Cell line metadata lookup and annotation (curated subset)")
    cl_sub = p.add_subparsers(dest="cellline_command", required=True)
    cl_lookup = cl_sub.add_parser("lookup", help="Look up a cell line")
    cl_lookup.add_argument("name", help="Cell line name (e.g. HeLa, MCF-7)")
    cl_lookup.add_argument("--db", default=None)
    cl_annotate = cl_sub.add_parser("annotate", help="Annotate SDRF with cell line metadata")
    cl_annotate.add_argument("sdrf_file")
    cl_annotate.add_argument("-o", "--output")
    cl_annotate.add_argument("--db", default=None)
    cl_stats = cl_sub.add_parser("stats", help="Database statistics")
    cl_stats.add_argument("--db", default=None)

    # review-gate
    p = subparsers.add_parser(
        "review-gate",
        help="Track hash-bound independent review receipts for changed SDRFs",
        add_help=False,
    )
    p.add_argument("review_gate_args", nargs=argparse.REMAINDER)

    # conflict-backfill
    p = subparsers.add_parser(
        "conflict-backfill",
        help="List evidence-manifest claims with a source disagreement in prose, and apply checked conflict entries",
        add_help=False,
    )
    p.add_argument("conflict_backfill_args", nargs=argparse.REMAINDER)

    # schema-check
    p = subparsers.add_parser(
        "schema-check",
        help="Check an evidence manifest or a review report against its JSON Schema (tools/schemas/)",
    )
    p.add_argument("file", nargs="?", help="JSON file to check")
    from tools.blockers import BLOCKER_REASONS
    schema_names = ["evidence-manifest", "provenance-record", "qc-report", "review-report", "survival-report",
                    "template-completeness", "unavailable-report"]
    p.add_argument("--schema", choices=schema_names, default=None,
                   help="Schema to check against (default: provenance-record if the file has an entries list, "
                        "qc-report if its metric_version starts with qc/, survival-report if with survival/, "
                        "unavailable-report if with unavailable/, "
                        "template-completeness if it has "
                        "another metric_version, review-report if it has a verdict, else evidence-manifest)")
    p.add_argument("--print-schema", choices=schema_names, default=None,
                   help="Print this schema instead of checking a file")

    # manifest-coverage
    p = subparsers.add_parser(
        "manifest-coverage",
        help="List SDRF columns with non-reserved values that no evidence-manifest claim covers",
    )
    p.add_argument("sdrf_file")
    p.add_argument("manifest", help="Evidence manifest JSON (sdrf-adversarial-review contract)")
    p.add_argument("--json", action="store_true", help="Machine-readable output")

    # unavailable
    p = subparsers.add_parser(
        "unavailable",
        help="List the sources evidence manifests record as unavailable, by reason and transience, and the "
             "manifests worth a re-run (exit 1: an invalid manifest or a directory with none; 2: an unreadable file)",
    )
    p.add_argument("paths", nargs="+", help="Evidence manifests, or directories searched for *.evidence.json")
    p.add_argument("--json", action="store_true", help="Machine-readable output (unavailable/1)")

    # blockers
    p = subparsers.add_parser(
        "blockers",
        help="List why datasets are blocked (`blockers` in evidence manifests), counted by reason and by who can "
             "resolve it (exit 1: an invalid manifest or a directory with none; 2: an unreadable file)",
    )
    p.add_argument("paths", nargs="+", help="Evidence manifests, or directories searched for *.evidence.json")
    p.add_argument("--reason", action="append", choices=BLOCKER_REASONS, default=None,
                   help="Only manifests with this reason (repeatable)")
    p.add_argument("--json", action="store_true", help="Machine-readable output")

    # manifest-scope
    p = subparsers.add_parser(
        "manifest-scope",
        help="Resolve each scoped evidence claim to SDRF cells and compare its value with them "
             "(exit 1: stale digest or a problem; 2: unreadable input or invalid manifest)",
    )
    p.add_argument("sdrf_file")
    p.add_argument("manifest", help="Evidence manifest JSON with artifact_sha256 and claims[].scope")
    p.add_argument("--json", action="store_true", help="Machine-readable output")

    # digest
    p = subparsers.add_parser(
        "digest",
        help="Print an SDRF's content SHA-256 with CRLF and lone CR folded to LF, as artifact_sha256 and "
             "review receipts use",
    )
    p.add_argument("file")

    # provenance
    p = subparsers.add_parser(
        "provenance",
        help="Append to, check or summarise an SDRF's provenance record (<stem>.provenance.json)",
    )
    prov_sub = p.add_subparsers(dest="provenance_command", required=True)
    pa = prov_sub.add_parser(
        "append",
        help="Append one entry for the SDRF's current content, creating the record if needed "
             "(exit 2 and nothing written if the entry would be invalid)",
    )
    pa.add_argument("sdrf_file")
    pa.add_argument("--step", required=True,
                    choices=["annotate", "review", "revise", "stamp", "manual-edit", "import", "bulk-update"])
    pa.add_argument("--actor-kind", required=True, choices=["agent", "human", "pipeline"])
    pa.add_argument("--actor-name", required=True)
    pa.add_argument("--role", required=True, choices=["producer", "reviewer", "maintainer"])
    pa.add_argument("--model", default=None,
                    help="Model ID as the runtime reports it, or 'unknown' (required for --actor-kind agent)")
    pa.add_argument("--effort", default=None, help="Reasoning effort, where the runtime has one")
    pa.add_argument("--version", default=None,
                    help="Version of the agent or pipeline (default for an agent named sdrf-*: the sdrf-skills "
                         "bundle version, plus its git commit when it is a checkout)")
    pa.add_argument("--review-report", default=None,
                    help="Review report JSON: copies verdict, independence and findings (resolution open); "
                         "its artifact_sha256 must be the SDRF's current digest")
    pa.add_argument("--verdict", choices=["PASS", "FAIL"], default=None,
                    help="Verdict of a review without a report file")
    pa.add_argument("--independent", action="store_true", help="With --verdict: the reviewer was independent")
    pa.add_argument("--findings", default=None,
                    help="JSON list of findings (severity, category, location, optional error_class; resolution "
                         "defaults to open). With --review-report it replaces the report's findings, classes included")
    pa.add_argument("--columns", nargs="+", default=None, help="Columns this step changed")
    pa.add_argument("--cells-changed", type=int, default=None, help="Number of cells this step changed")
    pa.add_argument("--runs", nargs="+", default=None, help="Data files of the changed rows")
    pa.add_argument("--diff-from", default=None,
                    help="The SDRF as the last entry recorded it (for a new record: the published SDRF, which "
                         "the record then starts from): compute columns, cells and runs changed")
    pa.add_argument("--addresses", nargs="+", default=None, metavar="ENTRY:FINDING[=RESOLUTION]",
                    help="Findings of earlier review entries this step acts on (FINDING: position, id, "
                         "or id:ID for an all-digit id)")
    pa.add_argument("--evidence", default=None,
                    help="Evidence manifest to digest (default: <stem>.evidence.json if it exists)")
    pa.add_argument("--keep-evidence-digest", action="store_true",
                    help="manual-edit / bulk-update: leave the manifest's artifact_sha256 as it is (by default it "
                         "moves to the new digest when it described the version just edited)")
    pa.add_argument("--reason", action="append", default=None, metavar="COLUMN=SPEC",
                    help="Why the column's values changed (repeatable). SPEC: finding:ENTRY:FINDING, claim:ID, "
                         "rule:ID, note:TEXT, joined with + (note: takes the rest), e.g. "
                         "'characteristics[age]=finding:1:0+claim:age-1'. A finding must also be in --addresses, a "
                         "claim must be an id in the evidence manifest")
    pa.add_argument("--reasons", default=None, metavar="FILE",
                    help="JSON list of {column, occurrence?, from?, to?, reason}: the most specific item that matches "
                         "a changed value gives its reason ((column, from, to), then (column, to), then column)")
    pa.add_argument("--reason-default", default=None, metavar="SPEC",
                    help="The reason of every changed value without one (changes.reason). revise, bulk-update and "
                         "manual-edit need a reason for every changed value; this alone is enough")
    pa.add_argument("--qc", default=None, metavar="REPORT",
                    help="Store the metric values of this `sdrf-tools qc --json` report in the entry (qc block); "
                         "the report must describe the SDRF as it is now (its artifact_sha256)")
    pa.add_argument("--reasons-template", action="store_true",
                    help="With --diff-from: print the changed values as a reasons file to fill in, and write nothing")
    pa.add_argument("--input-tokens", type=int, default=None)
    pa.add_argument("--output-tokens", type=int, default=None)
    pa.add_argument("--usd", type=float, default=None)
    pa.add_argument("--note", default=None,
                    help="What changed and why. Required for a person's manual-edit (--actor-kind human); for "
                         "the first one of a published SDRF without an evidence manifest, append writes a minimal "
                         "manifest whose claims quote it")
    pa.add_argument("--dataset", default=None, help="Dataset accession for a new record (default: from the name)")
    pa.add_argument("--base-sdrf", default=None,
                    help="For a new record of an existing file: the published SDRF this one starts from "
                         "(default: --diff-from)")
    pa.add_argument("--record", default=None, help="Record path (default: <stem>.provenance.json)")
    pa.add_argument("--recorded-at", default=None,
                    help="UTC time to record, YYYY-MM-DDTHH:MM:SSZ (default: now, or $SDRF_PROVENANCE_NOW)")
    pc = prov_sub.add_parser(
        "check",
        help="Check the record against the SDRF (exit 1: problems; 2: unreadable input)",
    )
    pc.add_argument("sdrf_file")
    pc.add_argument("--record", default=None, help="Record path (default: <stem>.provenance.json)")
    pc.add_argument("--evidence", default=None,
                    help="Evidence manifest to check (default with --require-review: <stem>.evidence.json if present)")
    pc.add_argument("--base-sdrf", default=None, help="The published SDRF this file replaces")
    pc.add_argument("--base-record", default=None,
                    help="The published record (with --base-sdrf): the new record must start with its entries")
    pc.add_argument("--diff-from", default=None,
                    help="The SDRF before an entry: compare that entry's recorded values with the real diff")
    pc.add_argument("--require-review", action="store_true",
                    help="Require an independent PASS review of the final content (a person's manual-edit entries "
                         "may follow it, and may be all an update adds to the published file) and no open "
                         "blocking finding")
    pc.add_argument("--require-reasons", action="store_true",
                    help="A revise, bulk-update or manual-edit by an agent that records no reason for its changes "
                         "is a problem (exit 1), not a remark")
    pc.add_argument("--json", action="store_true", help="Machine-readable output")
    ps = prov_sub.add_parser(
        "summary",
        help="Counts per record and for a corpus: rounds, models per role, verdicts, findings, cells changed "
             "and the reasons recorded for them",
    )
    ps.add_argument("paths", nargs="+", help="Records, or directories searched for *.provenance.json")
    ps.add_argument("--trail", action="store_true",
                    help="Also list every changed-value group: entry, actor, column, from -> to, cells, reason")
    ps.add_argument("--json", action="store_true", help="Machine-readable output")
    pe = prov_sub.add_parser(
        "errors",
        help="Which model makes which errors: findings that led to a fix and values corrected later, per producing "
             "model, column and error class",
    )
    pe.add_argument("paths", nargs="+", help="Records, or directories searched for *.provenance.json")
    pe.add_argument("--model", help="Only models whose name contains this text")
    pe.add_argument("--min-files", type=_count, default=0, help="Only models that wrote at least this many files")
    pe.add_argument("--top", type=_count, default=10, help="Columns and values per model in the text output (default 10)")
    pe.add_argument("--json", action="store_true", help="Machine-readable output, not shortened")

    # reconcile
    p = subparsers.add_parser(
        "reconcile",
        help="Check an SDRF's values against the deposit record's prose and run names",
    )
    p.add_argument("sdrf_file")
    p.add_argument("--record", required=True,
                   help="JSON project record from the archive (PRIDE /projects/{acc} or search)")
    p.add_argument("--accession", default=None)

    # audit-existing
    p = subparsers.add_parser(
        "audit-existing",
        help="Audit an SDRF that already exists for a dataset, before re-annotating",
    )
    p.add_argument("sdrf_file", help="the EXISTING SDRF (e.g. from the community repo)")
    p.add_argument("--accession", default=None, help="PXD accession, enables convention checks")
    p.add_argument("--runs", default=None,
                   help="file with one deposited run filename per line, or the files.json that "
                        "`sdrf-tools fetch` writes; omitted = coverage check skipped")
    p.add_argument("--organism", action="append", default=None,
                   help="organism registered in PRIDE (repeatable); omitted = organism check skipped")
    p.add_argument("--json", action="store_true",
                   help="print the report as JSON, with run coverage counts")

    # audit-corpus
    p = subparsers.add_parser(
        "audit-corpus",
        help="Triage campaign accessions against BigBio datasets/sandbox "
             "(and optional local annotations/) — Nordic pilot entry point",
    )
    p.add_argument(
        "--root",
        required=True,
        help="Path to bigbio/sdrf-annotated-datasets checkout (datasets/ + sandbox/)",
    )
    p.add_argument(
        "--accessions",
        default=None,
        help="Text file of accessions (one per line). Default: all PXD folders under --root",
    )
    p.add_argument(
        "--local-annotations",
        default=None,
        help="Optional campaign annotations/ dir (e.g. NordicSDRF/annotations) "
             "for local SDRF + *.BLOCKED.md",
    )
    p.add_argument("--deep", action="store_true",
                   help="Also run structure/score/check (offline) on existing SDRF files")
    p.add_argument("--no-review-gate", action="store_true",
                   help="Do not read review-gate receipts for --local-annotations "
                        "(default: local SDRFs without a current PASS receipt get action 'review')")
    p.add_argument("--limit", type=int, default=None, help="Only audit the first N accessions")
    p.add_argument("--json", action="store_true", help="JSON report to stdout (or with -o)")
    p.add_argument("--tsv", action="store_true", help="TSV report to stdout (or with -o *.tsv)")
    p.add_argument("-o", "--output", default=None, help="Write report to this path (.json/.tsv/.md)")
    p.add_argument("--max-rows", type=int, default=40,
                   help="Max priority rows in text summary (default 40)")

    # curated
    p = subparsers.add_parser(
        "curated",
        help="Summarise the SDRFs bigbio/sdrf-annotated-datasets holds for accessions "
             "(JSON; exit 2 = lookup failed, which is NOT 'not curated')",
    )
    p.add_argument("accessions", nargs="+", help="PXD / MSV accessions")

    # bruker-dia
    p = subparsers.add_parser(
        "bruker-dia",
        help="Read DIA isolation windows from a Bruker analysis.tdf (HTTP-range, no download)",
    )
    p.add_argument(
        "source",
        help="URL or path of a .d.zip archive, or a path to an extracted analysis.tdf",
    )
    p.add_argument("--json", action="store_true", help="machine-readable output")

    # search-params
    p = subparsers.add_parser(
        "search-params",
        help="Extract search parameters from a deposited search-engine config file",
    )
    p.add_argument("path", help="File path: mqpar.xml, parameters.txt, fragger.params, .msf, or DIA-NN log")
    p.add_argument("--json", action="store_true", help="Machine-readable output")

    # npx-to-sdrf
    p = subparsers.add_parser(
        "npx-to-sdrf",
        help="Convert Olink NPX parquet exports to SDRF affinity-proteomics format",
    )
    p.add_argument("npx_file", help="Path to Olink NPX parquet file")
    p.add_argument("-o", "--output", help="Output SDRF TSV path")
    p.add_argument(
        "--template",
        action="append",
        default=["human"],
        help="Organism/add-on template (repeatable; use 'none' for technology only)",
    )
    p.add_argument("--organism", default="not available")
    p.add_argument("--organism-part", default="not available")
    p.add_argument("--disease", default="not available")
    p.add_argument("--sample-matrix", default="not available")
    p.add_argument("--age", default="not available")
    p.add_argument("--sex", default="not available")
    p.add_argument("--platform", default=None)
    p.add_argument("--data-file", default=None)
    p.add_argument("--sample-metadata", default=None)
    p.add_argument("--templates-dir", default=None, type=Path)
    p.add_argument("--inspect", action="store_true")
    p.add_argument("--no-clinical", action="store_true")
    p.add_argument("-q", "--quiet", action="store_true")

    args = parser.parse_args()

    # Set default db path for cellline commands
    if args.command == "cellline" and hasattr(args, "db") and args.db is None:
        from tools.cellline_db import DEFAULT_DB_PATH
        args.db = str(DEFAULT_DB_PATH)

    commands = {
        "check": cmd_check,
        "rules": cmd_rules,
        "structure": cmd_structure,
        "contract": cmd_contract,
        "build": cmd_build,
        "doctor": cmd_doctor,
        "score": cmd_score,
        "completeness": cmd_completeness,
        "qc": cmd_qc,
        "survival": cmd_survival,
        "fix": cmd_fix,
        "benchmark": cmd_benchmark,
        "massive-files": cmd_massive_files,
        "iprox-files": cmd_iprox_files,
        "cellline": cmd_cellline,
        "verify": cmd_verify,
        "ols": cmd_ols,
        "fetch": cmd_fetch,
        "channel-evidence": cmd_channel_evidence,
        "review-gate": cmd_review_gate,
        "conflict-backfill": cmd_conflict_backfill,
        "schema-check": cmd_schema_check,
        "manifest-coverage": cmd_manifest_coverage,
        "manifest-scope": cmd_manifest_scope,
        "unavailable": cmd_unavailable,
        "blockers": cmd_blockers,
        "digest": cmd_digest,
        "provenance": cmd_provenance,
        "audit-existing": cmd_audit_existing,
        "audit-corpus": cmd_audit_corpus,
        "curated": cmd_curated,
        "bruker-dia": cmd_bruker_dia,
        "reconcile": cmd_reconcile,
        "search-params": cmd_search_params,
        "npx-to-sdrf": cmd_npx_to_sdrf,
    }

    sys.exit(commands[args.command](args))


if __name__ == "__main__":
    main()
