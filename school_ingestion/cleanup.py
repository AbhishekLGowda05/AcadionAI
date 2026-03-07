#!/usr/bin/env python3
"""
Cleanup script — removes ALL orphaned data from previous pipeline runs.

Deletes (in order):
  1. All public.* child rows for schools with school_id > 2
  2. audit_logs and schools rows themselves
  3. auth.users rows with @acadion.internal email (direct SQL, avoids API 500s)

Usage:
    python cleanup.py
    python cleanup.py --dry-run   # just show counts
"""

from __future__ import annotations

import argparse
import asyncio
import logging
import os
import sys

from sqlalchemy import text

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)

from config import load_config
from db import create_session_factory

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s │ %(levelname)-7s │ %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("cleanup")


async def main(dry_run: bool) -> None:
    cfg = load_config()
    admin_uuid = cfg["ADMIN_UUID"]
    logger.info("=" * 60)
    logger.info("Cleanup: %s", "DRY RUN" if dry_run else "LIVE")
    logger.info("=" * 60)

    session_factory = create_session_factory(cfg["DATABASE_URL"])

    async with session_factory() as session:
        # ── Counts ──────────────────────────────────────────────
        r = await session.execute(
            text("SELECT count(*) FROM public.schools WHERE school_id > 2")
        )
        school_count = r.scalar()
        logger.info("Found %d orphaned schools (school_id > 2)", school_count)

        r = await session.execute(
            text("""
                SELECT count(*) FROM auth.users
                WHERE email LIKE '%@acadion.internal'
                  AND id != :admin_uuid
            """),
            {"admin_uuid": admin_uuid},
        )
        auth_count = r.scalar()
        logger.info("Found %d orphaned auth users (@acadion.internal)", auth_count)

        if dry_run:
            for table in [
                "academic_years", "subjects", "teachers", "classes",
                "students", "class_history", "student_contacts",
                "class_subjects", "school_settings",
            ]:
                try:
                    res = await session.execute(
                        text(f"SELECT count(*) FROM public.{table} WHERE school_id > 2")
                    )
                    c = res.scalar()
                    if c:
                        logger.info("  %s: %d rows to delete", table, c)
                except Exception:
                    pass
            logger.info("DRY RUN complete — no changes made")
            return

        if school_count == 0 and auth_count == 0:
            logger.info("Nothing to clean up")
            return

        logger.info("Deleting orphaned data…")

        delete_queries = [
            ("student_fee_discounts", """
                DELETE FROM public.student_fee_discounts
                WHERE student_id IN (
                    SELECT student_id FROM public.students WHERE school_id > 2
                )
            """),
            ("student_contacts", """
                DELETE FROM public.student_contacts
                WHERE student_id IN (
                    SELECT student_id FROM public.students WHERE school_id > 2
                )
            """),
            ("class_history", "DELETE FROM public.class_history WHERE school_id > 2"),
            ("exam_class_mapping", """
                DELETE FROM public.exam_class_mapping
                WHERE exam_id IN (
                    SELECT exam_id FROM public.exams WHERE school_id > 2
                )
            """),
            ("students", "DELETE FROM public.students WHERE school_id > 2"),
            ("exams", "DELETE FROM public.exams WHERE school_id > 2"),
            ("class_subjects", """
                DELETE FROM public.class_subjects
                WHERE class_id IN (
                    SELECT class_id FROM public.classes WHERE school_id > 2
                )
            """),
            ("classes", "DELETE FROM public.classes WHERE school_id > 2"),
            ("teachers", "DELETE FROM public.teachers WHERE school_id > 2"),
            ("subjects", "DELETE FROM public.subjects WHERE school_id > 2"),
            ("class_fee_structure", """
                DELETE FROM public.class_fee_structure
                WHERE template_id IN (
                    SELECT template_id FROM public.fee_templates WHERE school_id > 2
                )
            """),
            ("fee_template_components", """
                DELETE FROM public.fee_template_components
                WHERE template_id IN (
                    SELECT template_id FROM public.fee_templates WHERE school_id > 2
                )
            """),
            ("fee_templates", "DELETE FROM public.fee_templates WHERE school_id > 2"),
            ("fee_components", "DELETE FROM public.fee_components WHERE school_id > 2"),
            ("fee_terms", "DELETE FROM public.fee_terms WHERE school_id > 2"),
            ("discounts", "DELETE FROM public.discounts WHERE school_id > 2"),
            ("school_events", "DELETE FROM public.school_events WHERE school_id > 2"),
            ("school_settings", "DELETE FROM public.school_settings WHERE school_id > 2"),
            ("academic_years", "DELETE FROM public.academic_years WHERE school_id > 2"),
            # Clear user_roles and profiles BEFORE auth.users
            ("user_roles (orphan)", """
                DELETE FROM public.user_roles
                WHERE user_id IN (
                    SELECT id FROM auth.users
                    WHERE email LIKE '%@acadion.internal'
                      AND id != :admin_uuid
                )
            """),
            ("profiles (orphan)", """
                DELETE FROM public.profiles
                WHERE user_id IN (
                    SELECT id FROM auth.users
                    WHERE email LIKE '%@acadion.internal'
                      AND id != :admin_uuid
                )
            """),
            # audit_logs blocks schools delete — remove it first
            ("audit_logs (orphan)", "DELETE FROM public.audit_logs WHERE school_id > 2"),
            # Now we can delete schools
            ("schools", "DELETE FROM public.schools WHERE school_id > 2"),
        ]

        params = {"admin_uuid": admin_uuid}
        ok = True
        for label, sql in delete_queries:
            try:
                res = await session.execute(text(sql), params)
                logger.info("  ✓ %s: deleted %d rows", label, res.rowcount)
            except Exception as exc:
                logger.warning("  ⚠ %s: %s", label, exc)
                await session.rollback()
                ok = False
                break

        if ok:
            await session.commit()
            logger.info("✅ DB data cleanup complete")
        else:
            logger.error("❌ DB cleanup aborted due to error")
            return

    # ── Delete auth.users directly via SQL ──────────────────────
    # Done AFTER public rows are cleared to avoid trigger FK failures
    async with session_factory() as session2:
        try:
            res = await session2.execute(
                text("""
                    DELETE FROM auth.users
                    WHERE email LIKE '%@acadion.internal'
                      AND id != :admin_uuid
                """),
                {"admin_uuid": admin_uuid},
            )
            await session2.commit()
            logger.info("  ✓ auth.users (orphan): deleted %d rows", res.rowcount)
        except Exception as exc:
            await session2.rollback()
            logger.warning("  ⚠ auth.users: %s", exc)

    logger.info("✅ Cleanup complete")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Clean up orphaned pipeline data")
    parser.add_argument("--dry-run", action="store_true", help="Show counts only")
    args = parser.parse_args()
    asyncio.run(main(args.dry_run))
