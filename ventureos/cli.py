"""Local CLI for VentureOS (M001–M004-R)."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from ventureos.db.blackboard import BlackboardDB
from ventureos.ingestion.service import classify_venture, ingest_files
from ventureos.qa.scope_gate import render_scope_report_markdown, validate_scope
from ventureos.registry.evaluator import instantiate_manifest
from ventureos.registry.loader import load_contracts
from ventureos.runtime_config import RuntimeMode


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="ventureos", description="VentureOS local CLI")
    parser.add_argument("--db", default="ventureos_local.db", help="Path to SQLite Blackboard DB")
    parser.add_argument(
        "--runtime-mode",
        choices=[m.value for m in RuntimeMode],
        default=RuntimeMode.LOCAL_DETERMINISTIC.value,
        help="Runtime execution mode (ADK_CLOUD_GEMINI is disabled without founder authorization).",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_init = sub.add_parser("init-project")
    p_init.add_argument("project_id")
    p_init.add_argument("name")

    p_ingest = sub.add_parser("ingest")
    p_ingest.add_argument("project_id")
    p_ingest.add_argument("files", nargs="+")

    p_classify = sub.add_parser("classify")
    p_classify.add_argument("project_id")
    p_classify.add_argument("--risk-flag", action="append", default=[])
    p_classify.add_argument("--actor", default=None)

    p_build = sub.add_parser("build-manifest")
    p_build.add_argument("project_id")

    p_val = sub.add_parser("validate-scope")
    p_val.add_argument("project_id")
    p_val.add_argument("--report", default=None, help="Optional Markdown scope report output path")

    p_status = sub.add_parser("status")
    p_status.add_argument("project_id")

    args = parser.parse_args(argv)
    runtime_mode = RuntimeMode(args.runtime_mode)
    if runtime_mode == RuntimeMode.ADK_CLOUD_GEMINI:
        raise PermissionError("ADK_CLOUD_GEMINI is disabled: founder authorization required")
    registry, contract = load_contracts()

    with BlackboardDB(args.db) as db:
        if args.command == "init-project":
            db.store_registry(registry)
            db.store_canonical_contract(contract)
            db.create_project(
                args.project_id,
                args.name,
                registry_version=registry.version,
                contract_source=contract.source_skill,
            )
            print(f"Initialized project '{args.project_id}' with registry {registry.version}.")
            return 0

        if args.command == "ingest":
            docs = ingest_files(args.project_id, args.files)
            for doc in docs:
                db.save_source_document(doc)
            print(f"Ingested {len(docs)} file(s).")
            return 0

        if args.command == "classify":
            docs = db.list_source_documents(args.project_id)
            cls = classify_venture(
                args.project_id,
                docs,
                override_risk_flags=args.risk_flag or None,
                override_actor=args.actor or ("founder" if args.risk_flag else None),
            )
            db.save_classification(cls)
            print(cls.model_dump_json(indent=2))
            return 0

        if args.command == "build-manifest":
            cls = db.get_latest_classification(args.project_id)
            if not cls:
                print("ERROR: Run 'classify' first.")
                return 1
            prev = db.get_manifest(args.project_id)
            items = instantiate_manifest(
                args.project_id, registry, contract, cls, previous_manifest=prev or None
            )
            ver = db.save_manifest(args.project_id, items, registry.version)
            print(f"Saved manifest v{ver} with {len(items)} items.")
            return 0

        if args.command == "validate-scope":
            proj = db.get_project(args.project_id)
            if not proj:
                print("ERROR: Project not found.")
                return 1
            manifest = db.get_manifest(args.project_id)
            result = validate_scope(
                args.project_id, int(proj["manifest_version"]), registry, contract, manifest
            )
            db.save_qa_verdict(result)
            report = render_scope_report_markdown(args.project_id, manifest, result)
            if args.report:
                Path(args.report).write_text(report, encoding="utf-8")
            print(report)
            return 0 if result.deterministic_status.value == "PASS" else 1

        if args.command == "status":
            proj = db.get_project(args.project_id)
            print(json.dumps(proj, indent=2))
            return 0 if proj else 1

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
