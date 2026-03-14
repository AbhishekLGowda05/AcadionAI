"""
School Ingestion Pipeline — 11-phase autonomous ingestion engine.

Phases:
  0. Verify seed data (roles_definition, grading_scales)
  1. School + academic year
  2. Subjects
  3. Teachers (auth + profile + user_role + teachers row)
  4. Classes
  5. Class-subject mapping
  6. Students (auth + profile + user_role + students row + class_history)
  7. Exams + exam_classes
  8. Financial settings + fee terms + fee components + fee_class_amounts
  9. Discounts
 10. Holidays / events

All operations are idempotent:
  • INSERT … ON CONFLICT DO NOTHING / DO UPDATE
  • Auth user creation handles 422 (already exists) gracefully
  • File hash logged to school_settings for duplicate-run detection
"""

from __future__ import annotations

import json
import logging
import re
import uuid
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from auth_service import SupabaseAdminAuth
from excel_parser import ExcelParser
from fuzzy_matcher import fuzzy_match_subject, fuzzy_match_teacher
from grade_map import map_grade_level
from idempotency import compute_file_hash, get_existing_row, upsert_school_setting
from models import (
    ClassRow,
    ClassSubjectRow,
    DiscountRow,
    ExamRow,
    HolidayRow,
    ParsedAcademicData,
    ParsedFinancialData,
    StudentRow,
    SubjectRow,
    TeacherRow,
)
from report import IngestionReport
from validators import (
    build_dummy_email,
    clean_string,
    generate_username,
    map_gender,
    normalize_phone,
    parse_date,
    split_name,
)

logger = logging.getLogger(__name__)


# ── Utility ─────────────────────────────────────────────────────────────────

def _uuid() -> str:
    return str(uuid.uuid4())


def _now() -> datetime:
    return datetime.utcnow()


def _today() -> date:
    return date.today()


# ── Pipeline Class ──────────────────────────────────────────────────────────

class SchoolIngestionPipeline:
    """
    Autonomous, idempotent pipeline that:
    1. Parses Excel files
    2. Creates Supabase auth users (Admin API)
    3. Inserts/upserts all relational data via SQLAlchemy
    """

    def __init__(
        self,
        session: AsyncSession,
        auth: SupabaseAdminAuth,
        admin_uuid: str,
        report: IngestionReport | None = None,
        dry_run: bool = False,
    ) -> None:
        self.session = session
        self.auth = auth
        self.admin_uuid = admin_uuid
        self.report = report or IngestionReport()
        self.parser = ExcelParser()
        self.dry_run = dry_run

        # Caches populated during the run
        self._school_id: int | None = None
        self._academic_year_id: int | None = None
        self._subject_map: dict[str, int] = {}       # lower(name) → subject_id
        self._teacher_map: dict[str, int] = {}       # lower(name) → teacher_id
        self._teacher_user_map: dict[str, str] = {}  # lower(name) → user_id
        self._class_map: dict[str, int] = {}         # "grade_level|section" → class_id
        self._class_name_map: dict[str, str] = {}    # "grade_level|section" → human class name
        self._student_map: dict[str, int] = {}       # "admission_number" → student_id
        self._student_user_map: dict[str, str] = {}  # "admission_number" → user_id
        self._fee_component_map: dict[str, int] = {} # lower(name) → fee_component_id
        self._fee_term_map: dict[str, int] = {}      # lower(term_name) → fee_term_id
        self._exam_map: dict[str, int] = {}          # lower(exam_name) → exam_id

    # ════════════════════════════════════════════════════════════════════════
    # Phone sanitisation
    # ════════════════════════════════════════════════════════════════════════

    @staticmethod
    def _safe_phone(raw: str | None) -> str | None:
        """Return a valid Indian mobile number or None. Never raises."""
        if not raw:
            return None
        try:
            normalized = normalize_phone(raw)
            if not normalized:
                return None
            digits = normalized.replace('+91', '').replace(' ', '').replace('-', '')
            if len(digits) == 10 and digits[0] in '6789':
                return normalized
            return None
        except Exception:
            return None

    # ════════════════════════════════════════════════════════════════════════
    # Public entry point
    # ════════════════════════════════════════════════════════════════════════

    async def run(
        self,
        academic_path: str | None = None,
        financial_path: str | None = None,
        force: bool = False,
    ) -> IngestionReport:
        """Run the full ingestion pipeline."""
        self.report.set_phase("init")
        logger.info("Starting ingestion pipeline…")

        # ── Duplicate-run check ─────────────────────────────────────────
        # Note: _school_id is typically None at this point (set in Phase 1),
        # so this only works on re-runs where _school_id was pre-loaded.
        if academic_path and not force and self._school_id:
            file_hash = compute_file_hash(academic_path)
            existing_row = await get_existing_row(
                self.session, "public.school_settings",
                "school_id = :sid AND setting_key = :sk",
                {"sid": self._school_id, "sk": "last_ingestion_hash"},
                columns="setting_value",
            )
            if existing_row and existing_row.get("setting_value") == file_hash:
                self.report.warn("Duplicate file detected — skipping (use --force to override)")
                self.report.finalize()
                return self.report

        # ── Parse files ─────────────────────────────────────────────────
        academic_data: ParsedAcademicData | None = None
        financial_data: ParsedFinancialData | None = None

        if academic_path:
            self.report.set_phase("parse_academic")
            try:
                academic_data = self.parser.parse_academic(academic_path)
                logger.info(
                    "Parsed academic: %d subjects, %d teachers, %d classes, %d students, %d exams",
                    len(academic_data.subjects), len(academic_data.teachers),
                    len(academic_data.classes), len(academic_data.students),
                    len(academic_data.exams),
                )
            except Exception as exc:
                self.report.error(f"Failed to parse academic file: {exc}")
                self.report.finalize()
                return self.report

        if financial_path:
            self.report.set_phase("parse_financial")
            try:
                financial_data = self.parser.parse_financial(financial_path)
                logger.info(
                    "Parsed financial: %d fee components, %d discounts",
                    len(financial_data.fee_components), len(financial_data.discounts),
                )
            except Exception as exc:
                self.report.error(f"Failed to parse financial file: {exc}")
                self.report.finalize()
                return self.report

        # ── Run phases ──────────────────────────────────────────────────
        # Each phase group commits independently so that:
        #   • Successful phases are persisted even if a later phase fails.
        #   • Auth users (created via HTTP API, not transactional) stay
        #     aligned with the DB rows committed alongside them.
        try:
            await self._phase_0_verify_seeds()

            if academic_data:
                # ── Group A: School + AY + Subjects (no auth users) ─────
                await self._phase_1_school_and_ay(academic_data)
                await self._phase_2_subjects(academic_data.subjects)
                if not self.dry_run:
                    await self.session.commit()
                else:
                    await self.session.flush()
                logger.info("  ✓ Committed phases 1-2 (school, AY, subjects)")

                # ── Group B: Teachers (creates auth users) ──────────────
                await self._phase_3_teachers(academic_data.teachers)
                if not self.dry_run:
                    await self.session.commit()
                else:
                    await self.session.flush()
                logger.info("  ✓ Committed phase 3 (teachers)")

                # ── Group C: Classes + class-subjects (no auth users) ───
                await self._phase_4_classes(academic_data.classes)
                await self._phase_5_class_subjects(academic_data.class_subjects)
                if not self.dry_run:
                    await self.session.commit()
                else:
                    await self.session.flush()
                logger.info("  ✓ Committed phases 4-5 (classes, class-subjects)")

                # ── Group D: Students (creates auth users) ──────────────
                await self._phase_6_students(academic_data.students)
                if not self.dry_run:
                    await self.session.commit()
                else:
                    await self.session.flush()
                logger.info("  ✓ Committed phase 6 (students)")

                # ── Group E: Exams ──────────────────────────────────────
                await self._phase_7_exams(academic_data.exams)
                if not self.dry_run:
                    await self.session.commit()
                else:
                    await self.session.flush()
                logger.info("  ✓ Committed phase 7 (exams)")

            if financial_data:
                if not self._school_id or not self._academic_year_id:
                    self.report.error(
                        "Financial ingestion requires school_id + academic_year_id. "
                        "Run --academic first, or provide --school-id for a financial-only run."
                    )
                    self.report.finalize()
                    return self.report
                await self._phase_8_financial(financial_data)
                await self._phase_9_discounts(financial_data.discounts)
                if not self.dry_run:
                    await self.session.commit()
                else:
                    await self.session.flush()
                logger.info("  ✓ Committed phases 8-9 (financial)")

            if academic_data and academic_data.holidays:
                await self._phase_10_holidays(academic_data.holidays)
                if not self.dry_run:
                    await self.session.commit()
                else:
                    await self.session.flush()
                logger.info("  ✓ Committed phase 10 (holidays)")

            # Store file hash
            if academic_path and self._school_id:
                file_hash = compute_file_hash(academic_path)
                await upsert_school_setting(
                    self.session, self._school_id,
                    "last_ingestion_hash", file_hash,
                )
                if not self.dry_run:
                    await self.session.commit()

            logger.info("Pipeline completed successfully")

        except Exception as exc:
            await self.session.rollback()
            self.report.error(f"Pipeline failed: {exc}")
            logger.exception("Pipeline failed")

        if self.dry_run:
            await self.session.rollback()
            logger.info("=" * 60)
            logger.info("DRY RUN COMPLETE — zero auth users created, zero DB rows committed")
            logger.info("=" * 60)

        self.report.finalize()
        return self.report

    # ════════════════════════════════════════════════════════════════════════
    # Phase 0 — Verify seed data
    # ════════════════════════════════════════════════════════════════════════

    async def _phase_0_verify_seeds(self) -> None:
        self.report.set_phase("verify_seeds")
        logger.info("Phase 0: Verifying seed data…")

        # Check required tables have seed rows
        checks = [
            ("roles_definition", "SELECT count(*) FROM public.roles_definition"),
            ("grading_scales", "SELECT count(*) FROM public.grading_scales"),
        ]
        for name, sql in checks:
            result = await self.session.execute(text(sql))
            count = result.scalar()
            if not count or count == 0:
                self.report.add_phase_warning(f"Seed table '{name}' is empty — some features may not work")
            else:
                logger.info("  ✓ %s: %d rows", name, count)

    # ════════════════════════════════════════════════════════════════════════
    # Phase 1 — School + Academic Year
    # ════════════════════════════════════════════════════════════════════════

    async def _phase_1_school_and_ay(self, data: ParsedAcademicData) -> None:
        self.report.set_phase("school_and_ay")
        logger.info("Phase 1: School + Academic Year…")
        si = data.school_info

        # ── School ──────────────────────────────────────────────────────
        existing = await self.session.execute(
            text("SELECT school_id FROM public.schools WHERE name = :n LIMIT 1"),
            {"n": si.school_name},
        )
        row = existing.fetchone()

        if row:
            self._school_id = int(row[0])
            logger.info("  School exists: %s", self._school_id)
            # Update mutable fields
            await self.session.execute(text("""
                UPDATE public.schools SET
                    address = :address, city = :city, state = :state,
                    postal_code = :postal_code, phone_number = :phone_number, email = :email,
                    website = :website,
                    configuration = COALESCE(configuration, CAST('{}' AS jsonb)) || CAST(:config_json AS jsonb),
                    updated_at = now()
                WHERE school_id = :sid
            """), {
                "sid": self._school_id,
                "address": si.address, "city": si.city, "state": si.state,
                "postal_code": si.pin_code,
                "phone_number": normalize_phone(si.phone) if si.phone else None,
                "email": si.email, "website": si.website,
                "config_json": json.dumps({
                    "board": si.board,
                    "affiliation_number": si.affiliation_number,
                    "udise_code": si.udise_code,
                    "principal_name": si.principal_name,
                    "principal_email": si.principal_email,
                    "principal_phone": normalize_phone(si.principal_phone) if si.principal_phone else None,
                }),
            })
        else:
            result = await self.session.execute(text("""
                INSERT INTO public.schools (
                    name, address, city, state, postal_code, phone_number, email,
                    website, configuration, created_by
                ) VALUES (
                    :name, :address, :city, :state, :postal_code, :phone_number, :email,
                    :website, CAST(:config_json AS jsonb), :admin
                )
                RETURNING school_id
            """), {
                "name": si.school_name,
                "address": si.address, "city": si.city, "state": si.state,
                "postal_code": si.pin_code,
                "phone_number": normalize_phone(si.phone) if si.phone else None,
                "email": si.email, "website": si.website,
                "config_json": json.dumps({
                    "board": si.board,
                    "affiliation_number": si.affiliation_number,
                    "udise_code": si.udise_code,
                    "principal_name": si.principal_name,
                    "principal_email": si.principal_email,
                    "principal_phone": normalize_phone(si.principal_phone) if si.principal_phone else None,
                }),
                "admin": self.admin_uuid,
            })
            inserted = result.fetchone()
            self._school_id = int(inserted[0])
            logger.info("  Created school: %s", self._school_id)

        # Feature flags removed from this deployment — skipping
        logger.info("  (Feature flags not applicable for this deployment)")

        # ── Assign admin to school (user_roles) ────────────────────────
        admin_role = await self.session.execute(
            text("SELECT role_id FROM public.roles_definition WHERE role_name = 'admin' LIMIT 1")
        )
        admin_role_row = admin_role.fetchone()
        if admin_role_row:
            await self.session.execute(text("""
                INSERT INTO public.user_roles (user_id, role_id, assigned_by)
                VALUES (:uid, :rid, :admin)
                ON CONFLICT (user_id, role_id) DO NOTHING
            """), {
                "uid": self.admin_uuid,
                "rid": int(admin_role_row[0]),
                "admin": self.admin_uuid,
            })

        # ── Academic Year ───────────────────────────────────────────────
        ay = data.academic_year
        existing_ay = await self.session.execute(
            text("SELECT id FROM public.academic_years WHERE school_id = :sid AND name = :n LIMIT 1"),
            {"sid": self._school_id, "n": ay.name},
        )
        ay_row = existing_ay.fetchone()

        if ay_row:
            self._academic_year_id = int(ay_row[0])
            logger.info("  Academic year exists: %s", self._academic_year_id)
        else:
            start_date = parse_date(ay.start_date)
            end_date = parse_date(ay.end_date)
            result_ay = await self.session.execute(text("""
                INSERT INTO public.academic_years (
                    school_id, name, start_date, end_date, is_active
                ) VALUES (:sid, :name, :start, :end, true)
                RETURNING id
            """), {
                "sid": self._school_id, "name": ay.name,
                "start": start_date, "end": end_date,
            })
            ay_id = result_ay.fetchone()[0]
            self._academic_year_id = int(ay_id)
            logger.info("  Created academic year: %s (%s)", ay.name, ay_id)

        # ── Auto-enable core modules ───────────────────────────────────
        core_slugs = ['academic', 'core', 'finance']
        modules_enabled = 0
        for slug in core_slugs:
            mod_result = await self.session.execute(
                text("SELECT id FROM public.modules WHERE slug = :s LIMIT 1"),
                {"s": slug},
            )
            mod_row = mod_result.fetchone()
            if not mod_row:
                logger.warning("  Module '%s' not found — skipping", slug)
                continue
            await self.session.execute(text("""
                INSERT INTO public.school_modules
                    (school_id, module_id, enabled, plan, enabled_at, enabled_by)
                VALUES (:sid, :mid, true, 'basic', now(), CAST(:admin AS uuid))
                ON CONFLICT (school_id, module_id) DO NOTHING
            """), {
                "sid": self._school_id,
                "mid": int(mod_row[0]),
                "admin": self.admin_uuid,
            })
            modules_enabled += 1

        # ── Auto-create AI quota row ────────────────────────────────────
        await self.session.execute(text("""
            INSERT INTO public.school_ai_quotas (school_id, ai_credits_monthly, monthly_limit_usd)
            VALUES (:sid, 1000, 50.00)
            ON CONFLICT (school_id) DO NOTHING
        """), {"sid": self._school_id})

        logger.info("  ✓ Core modules (%d) + AI quota initialized for school_id=%s", modules_enabled, self._school_id)

        await self.session.flush()

    # ════════════════════════════════════════════════════════════════════════
    # Phase 2 — Subjects
    # ════════════════════════════════════════════════════════════════════════

    async def _phase_2_subjects(self, subjects: list[SubjectRow]) -> None:
        self.report.set_phase("subjects")
        logger.info("Phase 2: Subjects (%d rows)…", len(subjects))

        for s in subjects:
            name = clean_string(s.name)
            if not name:
                continue

            existing = await self.session.execute(
                text("SELECT subject_id FROM public.subjects WHERE school_id = :sid AND name = :n LIMIT 1"),
                {"sid": self._school_id, "n": name},
            )
            row = existing.fetchone()

            if row:
                sid = int(row[0])
                await self.session.execute(text("""
                    UPDATE public.subjects SET
                        category = :category, is_compulsory = :is_comp,
                        language_level = :lang_level, updated_at = now()
                    WHERE subject_id = :id
                """), {
                    "id": sid, "category": s.subject_type,
                    "is_comp": s.is_compulsory, "lang_level": s.language_level,
                })
            else:
                result_subj = await self.session.execute(text("""
                    INSERT INTO public.subjects (
                        school_id, name, category,
                        is_compulsory, language_level
                    ) VALUES (
                        :sid, :name, :category,
                        :is_comp, :lang_level
                    )
                    RETURNING subject_id
                """), {
                    "sid": self._school_id, "name": name,
                    "category": s.subject_type,
                    "is_comp": s.is_compulsory, "lang_level": s.language_level,
                })
                sid = int(result_subj.fetchone()[0])

            self._subject_map[name.lower()] = sid

        await self.session.flush()
        logger.info("  ✓ %d subjects processed", len(self._subject_map))

    # ════════════════════════════════════════════════════════════════════════
    # Phase 3 — Teachers
    # ════════════════════════════════════════════════════════════════════════

    async def _phase_3_teachers(self, teachers: list[TeacherRow]) -> None:
        self.report.set_phase("teachers")
        logger.info("Phase 3: Teachers (%d rows)…", len(teachers))

        teacher_role = await self.session.execute(
            text("SELECT role_id FROM public.roles_definition WHERE role_name = 'teacher' LIMIT 1")
        )
        teacher_role_row = teacher_role.fetchone()
        teacher_role_id = int(teacher_role_row[0]) if teacher_role_row else None

        staff_role = await self.session.execute(
            text("SELECT role_id FROM public.roles_definition WHERE role_name = 'front_office' LIMIT 1")
        )
        staff_role_row = staff_role.fetchone()
        # Fall back to teacher role if front_office doesn't exist
        front_office_role_id = int(staff_role_row[0]) if staff_role_row else teacher_role_id
        logger.info("  Role IDs — teacher=%s, front_office=%s", teacher_role_id, front_office_role_id)

        errors = 0
        for t in teachers:
            name_preview = clean_string(t.name) or "unknown"
            try:
                async with self.session.begin_nested():
                    await self._ingest_one_teacher(t, teacher_role_id, front_office_role_id)
            except Exception as exc:
                errors += 1
                self.report.add_phase_warning(f"Failed teacher '{name_preview}': {exc}")

        await self.session.flush()
        if errors:
            logger.warning("  ⚠ %d teacher(s) failed — see warnings", errors)
        logger.info("  ✓ %d teachers, %d total staff processed",
                     len(self._teacher_map), len(teachers))

    async def _ingest_one_teacher(
        self,
        t: TeacherRow,
        teacher_role_id: int | None,
        front_office_role_id: int | None,
    ) -> None:
        name = clean_string(t.name)
        if not name:
            return

        first_name, last_name = split_name(name)
        phone_suffix = re.sub(r"[^0-9]", "", str(t.mobile or ""))[-4:] or "0000"
        username = f"{generate_username(name)}_{phone_suffix}"
        email = build_dummy_email(username, self._school_id or 0)
        phone = self._safe_phone(t.mobile)

        is_non_teaching = (
            t.staff_type and t.staff_type.strip().lower() in ("non-teaching", "non_teaching", "nonteaching", "staff")
        )

        # Password: {username}{dob_ddmmyyyy}{school_id_first8}
        # Teachers don't usually have DOB in sheet, use join_date or fallback
        join_dt = parse_date(t.join_date) if t.join_date else None
        dob_part = join_dt.strftime("%d%m%Y") if join_dt else "01012000"
        school_short = str(self._school_id or "")[:8]
        password = f"{username}{dob_part}{school_short}"

        # ── Auth user ───────────────────────────────────────────────
        if not self.dry_run:
            try:
                auth_resp = await self.auth.create_user(
                    email=email, password=password,
                    school_id=self._school_id,
                    role="front_office" if is_non_teaching else "teacher",
                    first_name=first_name, last_name=last_name,
                    username=username, dob=join_dt,
                )
                user_id = auth_resp.get("id") if isinstance(auth_resp, dict) else None
            except Exception as exc:
                self.report.add_phase_warning(f"Skipping teacher '{name}': auth creation failed — {exc}")
                return
            if not user_id:
                self.report.add_phase_warning(f"Skipping teacher '{name}': auth creation failed")
                return
        else:
            user_id = str(uuid.uuid4())
            logger.info("  [DRY RUN] Would create auth user: %s", email)
            # In dry-run: fake user_id won't exist in auth.users, so skip DB writes
            if not is_non_teaching:
                self._teacher_map[name.lower()] = None  # placeholder — no real teacher_id
                self._teacher_user_map[name.lower()] = user_id
            return

        # ── Upsert profile (may already exist from handle_new_user trigger) ──
        await self.session.execute(text("""
            INSERT INTO public.profiles (
                user_id, school_id, first_name, last_name,
                phone_number, gender
            ) VALUES (:uid, :sid, :fn, :ln, :phone, :gender)
            ON CONFLICT (user_id) DO UPDATE SET
                first_name = EXCLUDED.first_name,
                last_name = EXCLUDED.last_name,
                phone_number = EXCLUDED.phone_number,
                gender = EXCLUDED.gender,
                school_id = EXCLUDED.school_id,
                updated_at = now()
        """), {
            "uid": user_id, "fn": first_name, "ln": last_name,
            "phone": phone, "gender": map_gender(None),
            "sid": self._school_id,
        })

        # ── user_roles ──────────────────────────────────────────────
        role_id = front_office_role_id if is_non_teaching else teacher_role_id
        if role_id:
            await self.session.execute(text("""
                INSERT INTO public.user_roles (user_id, role_id, assigned_by)
                VALUES (:uid, :rid, :admin)
                ON CONFLICT (user_id, role_id) DO NOTHING
            """), {
                "uid": user_id,
                "rid": role_id,
                "admin": self.admin_uuid,
            })

        # ── teachers table (only for Teaching staff) ────────────────
        if not is_non_teaching:
            existing_teacher = await self.session.execute(
                text("SELECT teacher_id FROM public.teachers WHERE user_id = :uid AND school_id = :sid LIMIT 1"),
                {"uid": user_id, "sid": self._school_id},
            )
            t_row = existing_teacher.fetchone()

            if t_row:
                tid = int(t_row[0])
                await self.session.execute(text("""
                    UPDATE public.teachers SET
                        subject_specialization = :spec,
                        hire_date = :jd, department = :dept,
                        qualifications = CAST(:qual_json AS jsonb),
                        updated_at = now()
                    WHERE teacher_id = :id
                """), {
                    "id": tid, "spec": t.specialization,
                    "jd": join_dt, "dept": t.department,
                    "qual_json": json.dumps([{"name": t.qualification}]) if t.qualification else "[]",
                })
            else:
                emp_code = f"T-{len(self._teacher_map) + 1:03d}"
                result_teacher = await self.session.execute(text("""
                    INSERT INTO public.teachers (
                        user_id, school_id, employee_id,
                        subject_specialization, hire_date,
                        department, qualifications, is_active
                    ) VALUES (
                        :uid, :sid, :emp,
                        :spec, :jd,
                        :dept, CAST(:qual_json AS jsonb), true
                    )
                    RETURNING teacher_id
                """), {
                    "uid": user_id, "sid": self._school_id,
                    "emp": emp_code, "spec": t.specialization, "jd": join_dt,
                    "dept": t.department,
                    "qual_json": json.dumps([{"name": t.qualification}]) if t.qualification else "[]",
                })
                tid = int(result_teacher.fetchone()[0])

            self._teacher_map[name.lower()] = tid
            self._teacher_user_map[name.lower()] = user_id
        else:
            logger.info("  Non-teaching staff '%s' → auth + profile only", name)

    # ════════════════════════════════════════════════════════════════════════
    # Phase 4 — Classes
    # ════════════════════════════════════════════════════════════════════════

    async def _phase_4_classes(self, classes: list[ClassRow]) -> None:
        self.report.set_phase("classes")
        logger.info("Phase 4: Classes (%d rows)…", len(classes))

        for c in classes:
            class_name = clean_string(c.class_name)
            section = (c.section or "A").strip().upper()
            if not class_name:
                continue

            grade_level = map_grade_level(class_name)
            key = f"{grade_level}|{section}"

            # Resolve class teacher
            class_teacher_id = None
            if c.class_teacher_name:
                match = fuzzy_match_teacher(
                    c.class_teacher_name.strip(),
                    list(self._teacher_map.keys()),
                )
                if match:
                    class_teacher_id = self._teacher_map[match]

            existing = await self.session.execute(
                text("""
                    SELECT class_id FROM public.classes
                    WHERE school_id = :sid AND academic_year_id = :ayid
                      AND grade_level = :gl AND section = :sec
                    LIMIT 1
                """),
                {"sid": self._school_id, "ayid": self._academic_year_id,
                 "gl": grade_level, "sec": section},
            )
            row = existing.fetchone()

            if row:
                cid = int(row[0])
                await self.session.execute(text("""
                    UPDATE public.classes SET
                        class_teacher_id = :ct,
                        max_students = :ms, room_number = :room,
                        updated_at = now()
                    WHERE class_id = :id
                """), {
                    "id": cid,
                    "ct": class_teacher_id,
                    "ms": c.max_students, "room": c.room_number,
                })
            else:
                result_class = await self.session.execute(text("""
                    INSERT INTO public.classes (
                        school_id, academic_year_id, grade_level, section,
                        class_teacher_id, max_students,
                        room_number, is_active
                    ) VALUES (
                        :sid, :ayid, :gl, :sec,
                        :ct, :ms,
                        :room, true
                    )
                    RETURNING class_id
                """), {
                    "sid": self._school_id,
                    "ayid": self._academic_year_id,
                    "gl": grade_level, "sec": section,
                    "ct": class_teacher_id,
                    "ms": c.max_students, "room": c.room_number,
                })
                cid = int(result_class.fetchone()[0])

            self._class_map[key] = cid
            self._class_name_map[key] = class_name

        await self.session.flush()
        logger.info("  ✓ %d classes processed", len(self._class_map))

    # ════════════════════════════════════════════════════════════════════════
    # Phase 5 — Class-Subject mapping
    # ════════════════════════════════════════════════════════════════════════

    async def _phase_5_class_subjects(self, class_subjects: list[ClassSubjectRow]) -> None:
        self.report.set_phase("class_subjects")
        logger.info("Phase 5: Class-subject mapping (%d rows)…", len(class_subjects))

        for cs in class_subjects:
            grade_int = map_grade_level(cs.class_name.strip())
            class_key = f"{grade_int}|{cs.section.strip().upper()}"
            class_id = self._class_map.get(class_key)
            if not class_id:
                self.report.add_phase_warning(f"Class not found: {class_key}")
                continue

            # Fuzzy match subject
            subject_name = clean_string(cs.subject_name)
            subject_id = None
            if subject_name:
                match = fuzzy_match_subject(subject_name, list(self._subject_map.keys()))
                if match:
                    subject_id = self._subject_map[match]

            if not subject_id:
                self.report.add_phase_warning(f"Subject not found: {cs.subject_name}")
                continue

            # Fuzzy match teacher
            teacher_id = None
            if cs.teacher_name:
                tmatch = fuzzy_match_teacher(cs.teacher_name.strip(), list(self._teacher_map.keys()))
                if tmatch:
                    teacher_id = self._teacher_map[tmatch]

            await self.session.execute(text("""
                INSERT INTO public.class_subjects (
                    class_id, subject_id, primary_teacher_id
                ) VALUES (
                    :cid, :subid, :tid
                )
                ON CONFLICT (class_id, subject_id) DO UPDATE SET
                    primary_teacher_id = EXCLUDED.primary_teacher_id
            """), {
                "cid": class_id, "subid": subject_id,
                "tid": teacher_id,
            })

        await self.session.flush()
        logger.info("  ✓ class-subject mappings processed")

    # ════════════════════════════════════════════════════════════════════════
    # Phase 6 — Students
    # ════════════════════════════════════════════════════════════════════════

    async def _phase_6_students(self, students: list[StudentRow]) -> None:
        self.report.set_phase("students")
        logger.info("Phase 6: Students (%d rows)…", len(students))

        student_role = await self.session.execute(
            text("SELECT role_id FROM public.roles_definition WHERE role_name = 'student' LIMIT 1")
        )
        student_role_row = student_role.fetchone()
        student_role_id = int(student_role_row[0]) if student_role_row else None

        parent_role = await self.session.execute(
            text("SELECT role_id FROM public.roles_definition WHERE role_name = 'parent' LIMIT 1")
        )
        parent_role_row = parent_role.fetchone()
        parent_role_id = int(parent_role_row[0]) if parent_role_row else None

        # ── Pre-expand class capacity to avoid check constraint violations ──
        # The update_class_strength trigger auto-increments current_strength
        # when students are inserted with current_class_id set. Previous
        # failed runs may have left orphaned counts. Set max_students to
        # a value large enough for ALL classes belonging to this school so
        # the trigger never violates chk_class_capacity.
        total_students = len(students)
        safe_max = max(total_students + 100, 500)  # generous upper bound
        await self.session.execute(text("""
            UPDATE public.classes
            SET max_students = :safe_max
            WHERE school_id = :sid AND academic_year_id = :ayid
        """), {"safe_max": safe_max, "sid": self._school_id, "ayid": self._academic_year_id})
        await self.session.flush()

        batch_size = 50
        total = len(students)
        errors = 0

        for i in range(0, total, batch_size):
            batch = students[i: i + batch_size]
            logger.info("  Processing students %d–%d of %d…", i + 1, min(i + batch_size, total), total)

            for s in batch:
                try:
                    # Use a savepoint so a single student failure
                    # doesn't poison the whole transaction.
                    async with self.session.begin_nested():
                        await self._ingest_one_student(s, student_role_id, parent_role_id)
                except Exception as exc:
                    errors += 1
                    student_name = clean_string(s.name) or "unknown"
                    self.report.add_phase_warning(
                        f"Failed to ingest student '{student_name}': {exc}"
                    )

            await self.session.flush()

        if errors:
            logger.warning("  ⚠ %d student(s) failed — see warnings", errors)

        # ── Reset max_students to sensible value based on actual strength ──
        await self.session.execute(text("""
            UPDATE public.classes
            SET max_students = GREATEST(current_strength, 40)
            WHERE school_id = :sid AND academic_year_id = :ayid
        """), {"sid": self._school_id, "ayid": self._academic_year_id})
        await self.session.flush()

        logger.info("  ✓ %d students processed", len(self._student_map))

    async def _ingest_one_student(
        self,
        s: StudentRow,
        student_role_id: str | None,
        parent_role_id: str | None,
    ) -> None:
        name = clean_string(s.name)
        if not name:
            return

        first_name, last_name = split_name(name)
        adm_no = clean_string(s.admission_number) or f"AUTO-{_uuid()[:8]}"
        safe_adm = adm_no.replace('/', '-').replace(' ', '').replace('\\', '').lower()
        username = f"{generate_username(name)}_{safe_adm}"
        email = build_dummy_email(username, self._school_id or 0)
        dob = parse_date(s.date_of_birth)
        gender = map_gender(s.gender)
        doa = parse_date(s.date_of_admission) or _today()

        # Password: {username}{dob_ddmmyyyy}{school_id_first8}
        dob_part = dob.strftime("%d%m%Y") if dob else "01012000"
        school_short = str(self._school_id or "")[:8]
        password = f"{username}{dob_part}{school_short}"

        # Resolve class — canonical integer-based lookup
        class_label = clean_string(s.class_label) or "1"
        section = (s.section or "A").strip().upper()
        grade_int = map_grade_level(class_label)
        class_key = f"{grade_int}|{section}"
        class_id = self._class_map.get(class_key)

        if not class_id:
            self.report.add_phase_warning(f"Class not found for student '{name}': {class_label}-{section}")
            return

        # ── Auth user ───────────────────────────────────────────────────
        if not self.dry_run:
            try:
                auth_resp = await self.auth.create_user(
                    email=email, password=password,
                    school_id=self._school_id,
                    role="student",
                    first_name=first_name, last_name=last_name,
                    username=username, dob=dob,
                )
                user_id = auth_resp.get("id") if isinstance(auth_resp, dict) else None
            except Exception as exc:
                self.report.add_phase_warning(f"Skipping student '{name}': auth creation failed — {exc}")
                return
            if not user_id:
                self.report.add_phase_warning(f"Skipping student '{name}': auth creation failed")
                return
        else:
            user_id = str(uuid.uuid4())
            logger.info("  [DRY RUN] Would create auth user: %s", email)
            # In dry-run: fake user_id won't exist in auth.users, so skip DB writes
            self._student_map[adm_no] = None  # placeholder — no real student_id
            self._student_user_map[adm_no] = user_id
            return

        # ── Upsert profile (may already exist from handle_new_user trigger) ──
        await self.session.execute(text("""
            INSERT INTO public.profiles (
                user_id, school_id, first_name, last_name,
                phone_number, gender, date_of_birth
            ) VALUES (:uid, :sid, :fn, :ln, :phone, :gender, :dob)
            ON CONFLICT (user_id) DO UPDATE SET
                first_name = EXCLUDED.first_name,
                last_name = EXCLUDED.last_name,
                phone_number = EXCLUDED.phone_number,
                gender = EXCLUDED.gender,
                date_of_birth = EXCLUDED.date_of_birth,
                school_id = EXCLUDED.school_id,
                updated_at = now()
        """), {
            "uid": user_id, "fn": first_name, "ln": last_name,
            "phone": self._safe_phone(s.father_mobile or s.mother_mobile),
            "gender": gender, "dob": dob,
            "sid": self._school_id,
        })

        # ── user_roles ──────────────────────────────────────────────────
        if student_role_id:
            await self.session.execute(text("""
                INSERT INTO public.user_roles (user_id, role_id, assigned_by)
                VALUES (:uid, :rid, :admin)
                ON CONFLICT (user_id, role_id) DO NOTHING
            """), {
                "uid": user_id,
                "rid": student_role_id,
                "admin": self.admin_uuid,
            })

        # ── students table ──────────────────────────────────────────────
        existing = await self.session.execute(
            text("SELECT student_id FROM public.students WHERE admission_number = :adm AND school_id = :sid LIMIT 1"),
            {"adm": adm_no, "sid": self._school_id},
        )
        s_row = existing.fetchone()

        if s_row:
            student_id = int(s_row[0])
            await self.session.execute(text("""
                UPDATE public.students SET
                    user_id = :uid, current_class_id = :cid,
                    roll_number = :roll,
                    enrollment_date = :doa,
                    blood_group = :bg,
                    academic_status = 'active', updated_at = now()
                WHERE student_id = :id
            """), {
                "id": student_id, "uid": user_id, "cid": class_id,
                "roll": s.roll_number, "doa": doa,
                "bg": s.blood_group,
            })
        else:
            result_student = await self.session.execute(text("""
                INSERT INTO public.students (
                    user_id, school_id, admission_number,
                    current_class_id, roll_number,
                    enrollment_date,
                    blood_group,
                    academic_status
                ) VALUES (
                    :uid, :sid, :adm,
                    :cid, :roll,
                    :doa,
                    :bg,
                    'active'
                )
                RETURNING student_id
            """), {
                "uid": user_id, "sid": self._school_id,
                "adm": adm_no, "cid": class_id, "roll": s.roll_number,
                "doa": doa,
                "bg": s.blood_group,
            })
            student_id = int(result_student.fetchone()[0])

        self._student_map[adm_no] = student_id
        self._student_user_map[adm_no] = user_id

        # ── class_history — initial enrollment ──────────────────────────
        await self.session.execute(text("""
            INSERT INTO public.class_history (
                student_id, class_id, academic_year_id,
                school_id, is_current, created_by
            ) VALUES (
                :stid, :cid, :ayid,
                :sid, true, :admin
            )
            ON CONFLICT DO NOTHING
        """), {
            "stid": student_id, "cid": class_id,
            "ayid": self._academic_year_id, "sid": self._school_id,
            "admin": self.admin_uuid,
        })

        # ── Parent user (if father/mother info present) ─────────────────
        if parent_role_id and (s.father_name or s.mother_name):
            parent_name = s.father_name or s.mother_name or "Parent"
            pfirst, plast = split_name(parent_name)
            pusername = f"parent_{generate_username(parent_name)}_{safe_adm}"
            pemail = build_dummy_email(pusername, self._school_id or 0)
            ppassword = f"{pusername}{dob_part}{school_short}"

            if not self.dry_run:
                try:
                    auth_resp = await self.auth.create_user(
                        email=pemail, password=ppassword,
                        school_id=self._school_id,
                        role="parent",
                        first_name=pfirst, last_name=plast,
                        username=pusername,
                    )
                    parent_uid = auth_resp.get("id") if isinstance(auth_resp, dict) else None
                except Exception:
                    parent_uid = None
            else:
                parent_uid = str(uuid.uuid4())
                logger.info("  [DRY RUN] Would create parent auth user: %s", pemail)

            if parent_uid:
                await self.session.execute(text("""
                    INSERT INTO public.profiles (
                        user_id, school_id, first_name, last_name, phone_number
                    ) VALUES (:uid, :sid, :fn, :ln, :phone)
                    ON CONFLICT (user_id) DO UPDATE SET
                        first_name = EXCLUDED.first_name,
                        last_name = EXCLUDED.last_name,
                        phone_number = EXCLUDED.phone_number,
                        school_id = EXCLUDED.school_id,
                        updated_at = now()
                """), {
                    "uid": parent_uid, "fn": pfirst, "ln": plast,
                    "phone": self._safe_phone(s.father_mobile or s.mother_mobile),
                    "sid": self._school_id,
                })

                await self.session.execute(text("""
                    INSERT INTO public.user_roles (user_id, role_id, assigned_by)
                    VALUES (:uid, :rid, :admin)
                    ON CONFLICT (user_id, role_id) DO NOTHING
                """), {
                    "uid": parent_uid,
                    "rid": parent_role_id,
                    "admin": self.admin_uuid,
                })

                # Link parent ↔ student via student_contacts
                parent_phone = self._safe_phone(s.father_mobile or s.mother_mobile)
                relationship = "Father" if s.father_name else "Mother"
                if parent_phone:
                    await self.session.execute(text("""
                        INSERT INTO public.student_contacts (
                            student_id, profile_user_id, name, phone,
                            relationship_type, is_primary_contact
                        ) VALUES (:stid, :pid, :name, :phone, :rel, true)
                        ON CONFLICT DO NOTHING
                    """), {
                        "stid": student_id, "pid": parent_uid,
                        "name": parent_name, "phone": parent_phone,
                        "rel": relationship,
                    })

    # ════════════════════════════════════════════════════════════════════════
    # Phase 7 — Exams
    # ════════════════════════════════════════════════════════════════════════

    async def _phase_7_exams(self, exams: list[ExamRow]) -> None:
        self.report.set_phase("exams")
        logger.info("Phase 7: Exams (%d rows)…", len(exams))

        for e in exams:
            name = clean_string(e.exam_name)
            if not name:
                continue

            start = parse_date(e.start_date) or _today()
            end = parse_date(e.end_date) or start

            existing = await self.session.execute(
                text("""
                    SELECT id FROM public.exams
                    WHERE school_id = :sid AND academic_year_id = :ayid AND exam_name = :n
                    LIMIT 1
                """),
                {"sid": self._school_id, "ayid": self._academic_year_id, "n": name},
            )
            row = existing.fetchone()

            if row:
                eid = int(row[0])
                await self.session.execute(text("""
                    UPDATE public.exams SET
                        start_date = :start, end_date = :end,
                        total_marks = :tm, passing_marks = :pm,
                        updated_at = now()
                    WHERE id = :id
                """), {
                    "id": eid,
                    "start": start, "end": end,
                    "tm": e.total_marks, "pm": e.passing_marks,
                })
            else:
                result_exam = await self.session.execute(text("""
                    INSERT INTO public.exams (
                        school_id, academic_year_id, exam_name,
                        start_date, end_date,
                        total_marks, passing_marks
                    ) VALUES (
                        :sid, :ayid, :name,
                        :start, :end,
                        :tm, :pm
                    )
                    RETURNING id
                """), {
                    "sid": self._school_id,
                    "ayid": self._academic_year_id, "name": name,
                    "start": start, "end": end,
                    "tm": e.total_marks, "pm": e.passing_marks,
                })
                eid = int(result_exam.fetchone()[0])

            self._exam_map[name.lower()] = eid

            # ── exam_class_mapping: link exam to ALL classes ──────────────
            for class_id in self._class_map.values():
                await self.session.execute(text("""
                    INSERT INTO public.exam_class_mapping (exam_id, class_id)
                    VALUES (:eid, :cid)
                    ON CONFLICT DO NOTHING
                """), {
                    "eid": eid, "cid": class_id,
                })

        await self.session.flush()
        logger.info("  ✓ %d exams processed", len(self._exam_map))

    # ════════════════════════════════════════════════════════════════════════
    # Cache reload for financial-only runs
    # ════════════════════════════════════════════════════════════════════════

    async def _reload_caches_from_db(self) -> None:
        """
        Reload in-memory caches from the DB for financial-only runs.

        Called at the start of Phase 8 and Phase 9 when _class_map or
        _student_map are empty but _school_id is already set (pre-loaded via
        --school-id CLI flag).

        This is a no-op during combined academic+financial runs because the
        caches will already be populated by Phases 4 and 6.
        """
        if not self._school_id:
            return

        # ── Reload _class_map ──────────────────────────────────────────────
        if not self._class_map and self._academic_year_id:
            result = await self.session.execute(
                text("""
                    SELECT class_id, grade_level, section
                    FROM public.classes
                    WHERE school_id = :sid
                      AND academic_year_id = :ayid
                      AND is_active = true
                """),
                {"sid": self._school_id, "ayid": self._academic_year_id},
            )
            for row in result.fetchall():
                class_id, grade_level, section = row
                key = f"{grade_level}|{section}"
                self._class_map[key] = int(class_id)
            logger.info(
                "  [cache reload] Loaded %d classes from DB", len(self._class_map)
            )

        # ── Reload _student_map ────────────────────────────────────────────
        if not self._student_map:
            result = await self.session.execute(
                text("""
                    SELECT student_id, admission_number
                    FROM public.students
                    WHERE school_id = :sid
                      AND is_active = true
                      AND admission_number IS NOT NULL
                """),
                {"sid": self._school_id},
            )
            for row in result.fetchall():
                student_id, admission_number = row
                self._student_map[str(admission_number).strip()] = int(student_id)
            logger.info(
                "  [cache reload] Loaded %d students from DB", len(self._student_map)
            )

    # ════════════════════════════════════════════════════════════════════════
    # Phase 8 — Financial (fee_terms + fee_components + fee_class_amounts)
    # ════════════════════════════════════════════════════════════════════════

    async def _phase_8_financial(self, data: ParsedFinancialData) -> None:
        self.report.set_phase("financial")
        logger.info("Phase 8: Financial…")
        await self._reload_caches_from_db()

        # ── Fee Terms (quarterly) ───────────────────────────────────────
        # Standard 4 quarters: Jun-Aug, Sep-Nov, Dec-Jan, Feb-Mar(+Apr+May)
        ay_start = await self.session.execute(
            text("SELECT start_date, end_date FROM public.academic_years WHERE id = :id"),
            {"id": self._academic_year_id},
        )
        ay_row = ay_start.fetchone()
        if not ay_row:
            self.report.add_phase_warning("Academic year not found — skipping fee terms")
            return

        ay_start_date = ay_row[0]

        # ── Persist financial settings to school_settings ──────────────────────
        if data.settings:
            settings_to_save = {
                "default_payment_term": data.settings.payment_term or "Quarterly",
                "late_fee_enabled": "true" if data.settings.late_fee_enabled else "false",
                "gst_applicable": "true" if data.settings.gst_applicable else "false",
            }
            if data.settings.academic_year_start:
                settings_to_save["financial_ay_start"] = str(data.settings.academic_year_start)
            if data.settings.academic_year_end:
                settings_to_save["financial_ay_end"] = str(data.settings.academic_year_end)

            for key, value in settings_to_save.items():
                await upsert_school_setting(self.session, self._school_id, key, value)
            logger.info("  ✓ Financial settings stored in school_settings")

        quarters = [
            ("Q1 - Jun to Aug", 6, 8),
            ("Q2 - Sep to Nov", 9, 11),
            ("Q3 - Dec to Jan", 12, 1),
            ("Q4 - Feb to Mar", 2, 3),
        ]

        year = ay_start_date.year if ay_start_date else _today().year

        for q_name, start_month, end_month in quarters:
            # Compute start/end dates
            s_year = year if start_month >= 6 else year + 1
            e_year = year if end_month >= 6 else year + 1

            q_start = date(s_year, start_month, 1)
            # End of month
            if end_month == 12:
                q_end = date(e_year, 12, 31)
            elif end_month == 1:
                q_end = date(e_year, 1, 31)
            elif end_month == 3:
                q_end = date(e_year, 3, 31)
            else:
                next_m = end_month + 1
                q_end = date(e_year, next_m, 1) - timedelta(days=1)

            due_date = q_start + timedelta(days=15)

            existing = await self.session.execute(
                text("""
                    SELECT id FROM public.fee_terms
                    WHERE school_id = :sid AND academic_year_id = :ayid AND name = :n
                    LIMIT 1
                """),
                {"sid": self._school_id, "ayid": self._academic_year_id, "n": q_name},
            )
            ft_row = existing.fetchone()

            if ft_row:
                ftid = int(ft_row[0])
            else:
                result_ft = await self.session.execute(text("""
                    INSERT INTO public.fee_terms (
                        school_id, academic_year_id, name,
                        start_date, end_date, due_date
                    ) VALUES (
                        :sid, :ayid, :name,
                        :start, :end, :due
                    )
                    RETURNING id
                """), {
                    "sid": self._school_id,
                    "ayid": self._academic_year_id, "name": q_name,
                    "start": q_start, "end": q_end, "due": due_date,
                })
                ftid = int(result_ft.fetchone()[0])

            self._fee_term_map[q_name.lower()] = ftid

        # ── Fee Components ──────────────────────────────────────────────
        for fc in data.fee_components:
            comp_name = clean_string(fc.name)
            if not comp_name:
                continue

            existing = await self.session.execute(
                text("""
                    SELECT id FROM public.fee_components
                    WHERE school_id = :sid AND name = :n
                    LIMIT 1
                """),
                {"sid": self._school_id, "n": comp_name},
            )
            fc_row = existing.fetchone()

            if fc_row:
                fcid = int(fc_row[0])
                await self.session.execute(text("""
                    UPDATE public.fee_components SET
                        component_type = :cat,
                        is_recurring = :rec,
                        base_amount = :amt,
                        is_refundable = :ref,
                        description = :desc
                    WHERE id = :id
                """), {
                    "id": fcid, "cat": fc.category,
                    "rec": fc.recurrence_type.lower() not in ("one-time", "onetime", "one_time", "once"),
                    "amt": fc.default_amount,
                    "ref": fc.is_refundable, "desc": fc.description,
                })
            else:
                is_recurring = fc.recurrence_type.lower() not in ("one-time", "onetime", "one_time", "once")

                result_fc = await self.session.execute(text("""
                    INSERT INTO public.fee_components (
                        school_id, name, component_type,
                        base_amount, is_recurring, is_refundable, description
                    ) VALUES (
                        :sid, :name, :cat,
                        :amt, :rec, :ref, :desc
                    )
                    RETURNING id
                """), {
                    "sid": self._school_id, "name": comp_name,
                    "cat": fc.category,
                    "amt": fc.default_amount,
                    "rec": is_recurring,
                    "ref": fc.is_refundable,
                    "desc": fc.description,
                })
                fcid = int(result_fc.fetchone()[0])

            self._fee_component_map[comp_name.lower()] = fcid

        # ── Create a fee template and link components to classes via template ──
        if self._fee_component_map and self._fee_term_map:
            # Create or get a default fee template
            existing_tmpl = await self.session.execute(
                text("""
                    SELECT id FROM public.fee_templates
                    WHERE school_id = :sid AND academic_year_id = :ayid AND name = :n
                    LIMIT 1
                """),
                {"sid": self._school_id, "ayid": self._academic_year_id, "n": "Default Fee Template"},
            )
            tmpl_row = existing_tmpl.fetchone()
            if tmpl_row:
                tmpl_id = int(tmpl_row[0])
            else:
                result_tmpl = await self.session.execute(text("""
                    INSERT INTO public.fee_templates (
                        school_id, academic_year_id, name, description, is_active
                    ) VALUES (:sid, :ayid, :name, :desc, true)
                    RETURNING id
                """), {
                    "sid": self._school_id, "ayid": self._academic_year_id,
                    "name": "Default Fee Template",
                    "desc": "Auto-generated during ingestion",
                })
                tmpl_id = int(result_tmpl.fetchone()[0])

            # Link each component + term to the template
            for fc in data.fee_components:
                comp_name_lc = clean_string(fc.name)
                if not comp_name_lc:
                    continue
                fcid = self._fee_component_map.get(comp_name_lc.lower())
                if not fcid:
                    continue

                is_one_time = fc.recurrence_type.lower() in (
                    "one-time", "onetime", "one_time", "once"
                )

                if is_one_time:
                    # Insert only into Q1 (the first/lowest fee_term_id)
                    first_term_name = list(self._fee_term_map.keys())[0]
                    first_term_id = self._fee_term_map[first_term_name]
                    await self.session.execute(text("""
                        INSERT INTO public.fee_template_components
                            (template_id, component_id, amount, fee_term_id)
                        VALUES (:tmpl_id, :fcid, :amt, :ftid)
                        ON CONFLICT DO NOTHING
                    """), {
                        "tmpl_id": tmpl_id, "fcid": fcid,
                        "amt": round(fc.default_amount or 0, 2),
                        "ftid": first_term_id,
                    })
                else:
                    # Annual/Quarterly/Monthly: split evenly across all terms
                    num_terms = max(len(self._fee_term_map), 1)
                    term_amount = round((fc.default_amount or 0) / num_terms, 2)
                    for term_name, term_id in self._fee_term_map.items():
                        await self.session.execute(text("""
                            INSERT INTO public.fee_template_components
                                (template_id, component_id, amount, fee_term_id)
                            VALUES (:tmpl_id, :fcid, :amt, :ftid)
                            ON CONFLICT DO NOTHING
                        """), {
                            "tmpl_id": tmpl_id, "fcid": fcid,
                            "amt": term_amount, "ftid": term_id,
                        })

            # Link template to each class via class_fee_structure
            for class_id in self._class_map.values():
                await self.session.execute(text("""
                    INSERT INTO public.class_fee_structure (class_id, template_id)
                    VALUES (:cid, :tmpl_id)
                    ON CONFLICT DO NOTHING
                """), {
                    "cid": class_id, "tmpl_id": tmpl_id,
                })
            logger.info(
                "  ✓ Fee template (id=%d) linked to %d classes via class_fee_structure",
                tmpl_id, len(self._class_map),
            )

        # ── Payment term overrides ───────────────────────────────────────────────
        if data.payment_term_overrides:
            for pto in data.payment_term_overrides:
                if not pto.admission_number:
                    continue
                student_id = self._student_map.get(pto.admission_number)
                if not student_id:
                    self.report.add_phase_warning(
                        f"Payment term override: adm# {pto.admission_number} not found — skipping"
                    )
                    continue
                await upsert_school_setting(
                    self.session, self._school_id,
                    f"payment_term_{student_id}",
                    pto.payment_term,
                )
            logger.info("  ✓ %d payment term overrides stored", len(data.payment_term_overrides))

        await self.session.flush()
        logger.info("  ✓ %d fee components, %d fee terms processed",
                     len(self._fee_component_map), len(self._fee_term_map))

    # ════════════════════════════════════════════════════════════════════════
    # Phase 9 — Discounts
    # ════════════════════════════════════════════════════════════════════════

    async def _phase_9_discounts(self, discounts: list[DiscountRow]) -> None:
        self.report.set_phase("discounts")
        await self._reload_caches_from_db()

        # Pre-filter: only process non-zero discounts
        actionable = [d for d in discounts if d.amount and float(d.amount) > 0]
        skipped_zero = len(discounts) - len(actionable)
        logger.info(
            "Phase 9: Discounts — %d total, %d with amount > 0, %d zero-amount skipped",
            len(discounts), len(actionable), skipped_zero,
        )

        if skipped_zero > 0:
            self.report.add_phase_warning(
                f"{skipped_zero} discount rows have amount=0 — skipped (no discount to apply)"
            )

        # Pre-load student name → student_id map for fast fuzzy lookup
        result = await self.session.execute(
            text("""
                SELECT s.student_id,
                       TRIM(p.first_name) AS first_name,
                       TRIM(COALESCE(p.last_name, '')) AS last_name,
                       TRIM(p.first_name || ' ' || COALESCE(p.last_name, '')) AS full_name
                FROM public.students s
                JOIN public.profiles p ON p.user_id = s.user_id
                WHERE s.school_id = :sid
            """),
            {"sid": self._school_id},
        )
        student_rows = result.fetchall()

        from difflib import SequenceMatcher

        def _find_student(name: str) -> str | None:
            """Find student_id by fuzzy name match."""
            name_clean = name.strip()
            best_id, best_score = None, 0.0
            for row in student_rows:
                sid, first, last, full = row
                # Try full name match
                for candidate in [full, first, f"{first} {last}".strip()]:
                    score = SequenceMatcher(None, name_clean.lower(), candidate.lower()).ratio()
                    if score > best_score:
                        best_score = score
                        best_id = str(sid)
            return best_id if best_score >= 0.68 else None

        errors = 0
        matched = 0

        for d in actionable:
            student_name = clean_string(d.student_name) or ""

            # Try admission number lookup first
            student_id = None
            if d.admission_number:
                adm = clean_string(d.admission_number)
                student_id = str(self._student_map.get(adm)) if self._student_map.get(adm) else None

            # Fall back to fuzzy name match
            if not student_id:
                student_id = _find_student(student_name)

            if not student_id:
                self.report.add_phase_warning(
                    f"Student not found for discount (name='{student_name}', "
                    f"amount={d.amount}) — skipping"
                )
                errors += 1
                continue

            dtype = (d.discount_type or "FLAT").upper().strip()
            if dtype in ("PERCENT", "%", "PERCENTAGE"):
                dtype = "percentage"
            else:
                dtype = "flat"

            # Use applicable_components in the discount name for clarity
            applies_to = d.applicable_components or "ALL"
            discount_name = f"Concession — {applies_to} ({dtype} ₹{d.amount})"

            existing_disc = await self.session.execute(
                text("""
                    SELECT id FROM public.discounts
                    WHERE school_id = :sid AND name = :n AND type = :dtype
                    LIMIT 1
                """),
                {"sid": self._school_id, "n": discount_name, "dtype": dtype},
            )
            disc_row = existing_disc.fetchone()
            if disc_row:
                discount_id = int(disc_row[0])
            else:
                result_disc = await self.session.execute(text("""
                    INSERT INTO public.discounts (school_id, name, type, value, is_active, description)
                    VALUES (:sid, :name, :dtype, :amt, true, :desc)
                    RETURNING id
                """), {
                    "sid": self._school_id, "name": discount_name,
                    "dtype": dtype, "amt": d.amount,
                    "desc": f"Auto-created for {student_name} — applies to {applies_to}",
                })
                discount_id = int(result_disc.fetchone()[0])

            await self.session.execute(text("""
                INSERT INTO public.student_fee_discounts
                    (student_id, discount_id, academic_year_id, approved_by)
                VALUES (:stid, :did, :ayid, :admin)
                ON CONFLICT DO NOTHING
            """), {
                "stid": student_id, "did": discount_id,
                "ayid": self._academic_year_id,
                "admin": self.admin_uuid,
            })
            matched += 1

        await self.session.flush()
        logger.info("  ✓ %d discounts applied, %d not matched", matched, errors)

    # ════════════════════════════════════════════════════════════════════════
    # Phase 10 — Holidays / Events
    # ════════════════════════════════════════════════════════════════════════

    async def _phase_10_holidays(self, holidays: list[HolidayRow]) -> None:
        self.report.set_phase("holidays")
        logger.info("Phase 10: Holidays (%d rows)…", len(holidays))

        for h in holidays:
            title = clean_string(h.title)
            if not title:
                continue

            start = parse_date(h.start_date)
            end = parse_date(h.end_date) or start

            if not start:
                self.report.add_phase_warning(f"Holiday '{title}' has no start date — skipping")
                continue

            await self.session.execute(text("""
                INSERT INTO public.school_events (
                    school_id, title,
                    description, start_time, end_time,
                    is_holiday
                ) VALUES (
                    :sid, :title,
                    :desc, :start, :end,
                    true
                )
                ON CONFLICT DO NOTHING
            """), {
                "sid": self._school_id,
                "title": title,
                "desc": h.description,
                "start": datetime(start.year, start.month, start.day, 0, 0, 0,
                                  tzinfo=timezone.utc),
                "end": datetime(end.year, end.month, end.day, 23, 59, 59,
                                tzinfo=timezone.utc),
            })

        await self.session.flush()
        logger.info("  ✓ holidays processed")
