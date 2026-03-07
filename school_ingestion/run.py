#!/usr/bin/env python3
"""
CLI entry point for the School Data Ingestion Pipeline.

Usage:
    # Academic only
    python run.py --academic data/academic.xlsx

    # Academic + Financial (combined run)
    python run.py --academic data/academic.xlsx --financial data/financial.xlsx

    # Financial only (school must already exist)
    python run.py --financial data/financial.xlsx --school-id 13

    # Dry-run (parse + validate, no DB writes)
    python run.py --financial data/financial.xlsx --school-id 13 --dry-run

    # Custom .env path
    python run.py --academic data/academic.xlsx --env /path/to/.env

    # Force re-ingestion even if file hash matches
    python run.py --academic data/academic.xlsx --force
"""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import os
import sys

# Ensure the script directory is on sys.path so local imports work
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)

from auth_service import SupabaseAdminAuth
from config import load_config
from db import create_session_factory
from excel_parser import detect_file_type
from pipeline import SchoolIngestionPipeline
from report import IngestionReport
from sqlalchemy import text


def _setup_logging(verbose: bool = False) -> None:
    level = logging.DEBUG if verbose else logging.INFO
    logging.basicConfig(
        level=level,
        format="%(asctime)s │ %(levelname)-7s │ %(name)s │ %(message)s",
        datefmt="%H:%M:%S",
    )
    # Quieten noisy libs
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("sqlalchemy.engine").setLevel(logging.WARNING)
    logging.getLogger("asyncio").setLevel(logging.WARNING)


async def _run(args: argparse.Namespace) -> IngestionReport:
    """Create all dependencies and run the pipeline."""
    env_path = args.env or os.path.join(SCRIPT_DIR, ".env")
    cfg = load_config(env_path)

    session_factory = create_session_factory(cfg["DATABASE_URL"])
    auth = SupabaseAdminAuth(
        supabase_url=cfg["SUPABASE_URL"],
        service_role_key=cfg["SUPABASE_SERVICE_ROLE_KEY"],
    )

    async with session_factory() as session:
        pipeline = SchoolIngestionPipeline(
            session=session,
            auth=auth,
            admin_uuid=cfg["ADMIN_UUID"],
            dry_run=args.dry_run,
        )

        # Pre-load school_id if financial-only run
        if args.school_id and not args.academic:
            pipeline._school_id = args.school_id
            # Load academic_year_id from DB
            result = await session.execute(
                text("SELECT id FROM public.academic_years WHERE school_id = :sid AND is_active = true LIMIT 1"),
                {"sid": args.school_id},
            )
            ay_row = result.fetchone()
            if ay_row:
                pipeline._academic_year_id = int(ay_row[0])
            else:
                logger_run = logging.getLogger("run")
                logger_run.error("No active academic year found for school_id=%d", args.school_id)
                sys.exit(1)

        report = await pipeline.run(
            academic_path=args.academic,
            financial_path=args.financial,
            force=args.force,
        )

    await auth.close()
    return report


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="school-ingestion",
        description="Autonomous, idempotent school data ingestion pipeline for AcadionAI.",
    )
    parser.add_argument(
        "--academic", "-a",
        type=str, default=None,
        help="Path to the Academic template Excel file (.xlsx)",
    )
    parser.add_argument(
        "--financial", "-f",
        type=str, default=None,
        help="Path to the Financial template Excel file (.xlsx)",
    )
    parser.add_argument(
        "--env", "-e",
        type=str, default=None,
        help="Path to .env file (default: .env in script directory)",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        default=False,
        help="Force re-ingestion even if the file hash matches a previous run",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        default=False,
        dest="dry_run",
        help="Parse + validate only, no DB writes, no auth users created",
    )
    parser.add_argument(
        "--verbose", "-v",
        action="store_true",
        default=False,
        help="Enable debug-level logging",
    )
    parser.add_argument(
        "--school-id",
        metavar="SCHOOL_ID",
        type=int,
        help="School ID to use when running --financial without --academic",
        default=None,
    )

    args = parser.parse_args()

    if not args.academic and not args.financial:
        parser.error("At least one of --academic or --financial must be specified.")

    # Validate file paths
    for label, path in [("academic", args.academic), ("financial", args.financial)]:
        if path and not os.path.isfile(path):
            parser.error(f"{label} file not found: {path}")

    # ── Auto-detect file-type mismatches ────────────────────────────────
    if args.academic:
        ftype = detect_file_type(args.academic)
        if ftype == "financial":
            hint = f'python run.py --financial "{args.academic}"'
            if args.school_id:
                hint += f" --school-id {args.school_id}"
            else:
                hint += " --school-id <SCHOOL_ID>"
            parser.error(
                f"The file passed to --academic appears to be a FINANCIAL template "
                f"(detected financial sheet names, no academic sheets).\n"
                f"Did you mean:\n  {hint}"
            )

    if args.financial:
        ftype = detect_file_type(args.financial)
        if ftype == "academic":
            hint = f'python run.py --academic "{args.financial}"'
            parser.error(
                f"The file passed to --financial appears to be an ACADEMIC template "
                f"(detected academic sheet names, no financial sheets).\n"
                f"Did you mean:\n  {hint}"
            )

    if args.financial and not args.academic and not args.school_id:
        parser.error(
            "--financial without --academic requires --school-id SCHOOL_ID.\n"
            "Example: python run.py --financial data/financial.xlsx --school-id 42"
        )

    _setup_logging(args.verbose)
    logger = logging.getLogger("run")

    logger.info("=" * 60)
    logger.info("School Data Ingestion Pipeline")
    logger.info("=" * 60)
    if args.academic:
        logger.info("Academic file : %s", args.academic)
    if args.financial:
        logger.info("Financial file: %s", args.financial)
    logger.info("Force mode    : %s", args.force)
    logger.info("Dry run       : %s", args.dry_run)
    logger.info("=" * 60)

    report = asyncio.run(_run(args))

    # ── Print report ────────────────────────────────────────────────────
    print("\n" + "=" * 60)
    print("INGESTION REPORT")
    print("=" * 60)

    summary = report.finalize()
    print(json.dumps(summary, indent=2, default=str))

    if report.errors:
        print(f"\n❌ Pipeline finished with {len(report.errors)} error(s)")
        sys.exit(1)
    else:
        warning_count = len(report.warnings)
        print(f"\n✅ Pipeline completed successfully ({warning_count} warning(s))")
        sys.exit(0)


if __name__ == "__main__":
    main()
