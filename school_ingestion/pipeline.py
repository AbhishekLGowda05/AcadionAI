"""
School Ingestion Pipeline — 11-phase autonomous ingestion engine.

Phases:
  0. Verify seed data (feature_flags, grading_scales, etc.)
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

import logging
import uuid
from datetime import date, datetime, timedelta

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from auth_service import SupabaseAdminAuth
from excel_parser import ExcelParser
from fuzzy_matcher import fuzzy_match_subject, fuzzy_match_teacher
from grade_map import map_grade_level, parse_class_section
from idempotency import compute_file_hash, upsert_school_setting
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
    ) -> None:
        self.session = session
        self.auth = auth
        self.admin_uuid = admin_uuid
        self.report = report or IngestionReport()
        self.parser = ExcelParser()

        # Caches populated during the run
        self._school_id: str | None = None
        self._academic_year_id: str | None = None
        self._subject_map: dict[str, str] = {}      # lower(name) → subject_id
        self._teacher_map: dict[str, str] = {}       # lower(name) → teacher_id
        self._teacher_user_map: dict[str, str] = {}  # lower(name) → user_id
        self._class_map: dict[str, str] = {}         # "class_name|section" → class_id
        self._student_map: dict[str, str] = {}       # "admission_number" → student_id
        self._student_user_map: dict[str, str] = {}  # "admission_number" → user_id
        self._fee_component_map: dict[str, str] = {} # lower(name) → fee_component_id
        self._fee_term_map: dict[str, str] = {}      # lower(term_name) → fee_term_id
        self._exam_map: dict[str, str] = {}          # lower(exam_name) → exam_id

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
        if academic_path and not force:
            file_hash = compute_file_hash(academic_path)
            if self._school_id:
                existing = await upsert_school_setting(
                    self.session, self._school_id,
                    "last_ingestion_hash", file_hash, check_only=True,
                )
                if existing == file_hash:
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
        try:
            await self._phase_0_verify_seeds()

            if academic_data:
                await self._phase_1_school_and_ay(academic_data)
                await self._phase_2_subjects(academic_data.subjects)
                await self._phase_3_teachers(academic_data.teachers)
                await self._phase_4_classes(academic_data.classes)
                await self._phase_5_class_subjects(academic_data.class_subjects)
                await self._phase_6_students(academic_data.students)
                await self._phase_7_exams(academic_data.exams)

            if financial_data and self._school_id and self._academic_year_id:
                await self._phase_8_financial(financial_data)
                await self._phase_9_discounts(financial_data.discounts)

            if academic_data and academic_data.holidays:
                await self._phase_10_holidays(academic_data.holidays)

            # Store file hash
            if academic_path and self._school_id:
                file_hash = compute_file_hash(academic_path)
                await upsert_school_setting(
                    self.session, self._school_id,
                    "last_ingestion_hash", file_hash,
                )

            await self.session.commit()
            logger.info("Pipeline completed successfully")

        except Exception as exc:
            await self.session.rollback()
            self.report.error(f"Pipeline failed: {exc}")
            logger.exception("Pipeline failed")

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
            ("roles", "SELECT count(*) FROM public.roles"),
            ("feature_flags", "SELECT count(*) FROM public.feature_flags"),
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
            text("SELECT id FROM public.schools WHERE name = :n LIMIT 1"),
            {"n": si.school_name},
        )
        row = existing.fetchone()

        if row:
            self._school_id = str(row[0])
            logger.info("  School exists: %s", self._school_id)
            # Update mutable fields
            await self.session.execute(text("""
                UPDATE public.schools SET
                    address = :address, city = :city, state = :state,
                    pin_code = :pin_code, phone = :phone, email = :email,
                    website = :website, board = :board,
                    affiliation_number = :affiliation_number,
                    udise_code = :udise_code,
                    principal_name = :principal_name,
                    principal_email = :principal_email,
                    principal_phone = :principal_phone,
                    updated_at = now()
                WHERE id = :id
            """), {
                "id": self._school_id,
                "address": si.address, "city": si.city, "state": si.state,
                "pin_code": si.pin_code, "phone": normalize_phone(si.phone) if si.phone else None,
                "email": si.email, "website": si.website, "board": si.board,
                "affiliation_number": si.affiliation_number,
                "udise_code": si.udise_code,
                "principal_name": si.principal_name,
                "principal_email": si.principal_email,
                "principal_phone": normalize_phone(si.principal_phone) if si.principal_phone else None,
            })
        else:
            school_id = _uuid()
            await self.session.execute(text("""
                INSERT INTO public.schools (
                    id, name, address, city, state, pin_code, phone, email,
                    website, board, affiliation_number, udise_code,
                    principal_name, principal_email, principal_phone,
                    created_by, updated_by
                ) VALUES (
                    :id, :name, :address, :city, :state, :pin_code, :phone, :email,
                    :website, :board, :affiliation_number, :udise_code,
                    :principal_name, :principal_email, :principal_phone,
                    :admin, :admin
                )
            """), {
                "id": school_id, "name": si.school_name,
                "address": si.address, "city": si.city, "state": si.state,
                "pin_code": si.pin_code,
                "phone": normalize_phone(si.phone) if si.phone else None,
                "email": si.email, "website": si.website,
                "board": si.board, "affiliation_number": si.affiliation_number,
                "udise_code": si.udise_code,
                "principal_name": si.principal_name,
                "principal_email": si.principal_email,
                "principal_phone": normalize_phone(si.principal_phone) if si.principal_phone else None,
                "admin": self.admin_uuid,
            })
            self._school_id = school_id
            logger.info("  Created school: %s", school_id)

        # ── Copy feature flags ──────────────────────────────────────────
        await self.session.execute(text("""
            INSERT INTO public.school_feature_flags (id, school_id, feature_flag_id, is_enabled, created_by)
            SELECT gen_random_uuid(), :sid, ff.id, true, :admin
            FROM public.feature_flags ff
            WHERE NOT EXISTS (
                SELECT 1 FROM public.school_feature_flags sff
                WHERE sff.school_id = :sid AND sff.feature_flag_id = ff.id
            )
        """), {"sid": self._school_id, "admin": self.admin_uuid})

        # ── Assign admin to school (user_roles) ────────────────────────
        admin_role = await self.session.execute(
            text("SELECT id FROM public.roles WHERE name = 'admin' LIMIT 1")
        )
        admin_role_row = admin_role.fetchone()
        if admin_role_row:
            await self.session.execute(text("""
                INSERT INTO public.user_roles (id, user_id, role_id, school_id, is_active, created_by)
                VALUES (:id, :uid, :rid, :sid, true, :admin)
                ON CONFLICT (user_id, role_id, school_id) DO NOTHING
            """), {
                "id": _uuid(), "uid": self.admin_uuid,
                "rid": str(admin_role_row[0]), "sid": self._school_id,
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
            self._academic_year_id = str(ay_row[0])
            logger.info("  Academic year exists: %s", self._academic_year_id)
        else:
            ay_id = _uuid()
            start_date = parse_date(ay.start_date)
            end_date = parse_date(ay.end_date)
            await self.session.execute(text("""
                INSERT INTO public.academic_years (
                    id, school_id, name, start_date, end_date, is_active, created_by
                ) VALUES (:id, :sid, :name, :start, :end, true, :admin)
            """), {
                "id": ay_id, "sid": self._school_id, "name": ay.name,
                "start": start_date, "end": end_date,
                "admin": self.admin_uuid,
            })
            self._academic_year_id = ay_id
            logger.info("  Created academic year: %s (%s)", ay.name, ay_id)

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
                text("SELECT id FROM public.subjects WHERE school_id = :sid AND name = :n LIMIT 1"),
                {"sid": self._school_id, "n": name},
            )
            row = existing.fetchone()

            if row:
                sid = str(row[0])
                await self.session.execute(text("""
                    UPDATE public.subjects SET
                        subject_type = :stype, is_language = :is_lang,
                        is_elective = :is_elect, is_compulsory = :is_comp,
                        language_level = :lang_level, updated_at = now()
                    WHERE id = :id
                """), {
                    "id": sid, "stype": s.subject_type,
                    "is_lang": s.is_language, "is_elect": s.is_elective,
                    "is_comp": s.is_compulsory, "lang_level": s.language_level,
                })
            else:
                sid = _uuid()
                await self.session.execute(text("""
                    INSERT INTO public.subjects (
                        id, school_id, name, subject_type, is_language,
                        is_elective, is_compulsory, language_level, created_by
                    ) VALUES (
                        :id, :sid, :name, :stype, :is_lang,
                        :is_elect, :is_comp, :lang_level, :admin
                    )
                """), {
                    "id": sid, "sid": self._school_id, "name": name,
                    "stype": s.subject_type, "is_lang": s.is_language,
                    "is_elect": s.is_elective, "is_comp": s.is_compulsory,
                    "lang_level": s.language_level, "admin": self.admin_uuid,
                })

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
            text("SELECT id FROM public.roles WHERE name = 'teacher' LIMIT 1")
        )
        teacher_role_row = teacher_role.fetchone()
        teacher_role_id = str(teacher_role_row[0]) if teacher_role_row else None

        staff_role = await self.session.execute(
            text("SELECT id FROM public.roles WHERE name = 'non_teaching_staff' LIMIT 1")
        )
        staff_role_row = staff_role.fetchone()
        # Fall back to teacher role if non_teaching_staff doesn't exist
        non_teaching_role_id = str(staff_role_row[0]) if staff_role_row else teacher_role_id

        for t in teachers:
            name = clean_string(t.name)
            if not name:
                continue

            first_name, last_name = split_name(name)
            username = generate_username(first_name, last_name, "teacher")
            email = build_dummy_email(username, self._school_id or "default")
            phone = normalize_phone(t.mobile) if t.mobile else None

            is_non_teaching = (
                t.staff_type and t.staff_type.strip().lower() in ("non-teaching", "non_teaching", "nonteaching", "staff")
            )

            # Password: {username}{dob_ddmmyyyy}{school_id_first8}
            # Teachers don't usually have DOB in sheet, use join_date or fallback
            join_dt = parse_date(t.join_date) if t.join_date else None
            dob_part = join_dt.strftime("%d%m%Y") if join_dt else "01012000"
            school_short = (self._school_id or "")[:8]
            password = f"{username}{dob_part}{school_short}"

            # ── Auth user ───────────────────────────────────────────────
            user_id = await self.auth.create_user(
                email=email, password=password,
                user_metadata={"full_name": name, "role": "teacher"},
            )
            if not user_id:
                self.report.add_phase_warning(f"Skipping teacher '{name}': auth creation failed")
                continue

            # ── Wait for handle_new_user trigger, then UPDATE profile ───
            # The trigger creates a profile row automatically; we update it.
            await self.session.execute(text("""
                UPDATE public.profiles SET
                    first_name = :fn, last_name = :ln,
                    phone = :phone, gender = :gender,
                    updated_at = now()
                WHERE id = :uid
            """), {
                "uid": user_id, "fn": first_name, "ln": last_name,
                "phone": phone, "gender": map_gender(None),
            })

            # ── user_roles ──────────────────────────────────────────────
            role_id = non_teaching_role_id if is_non_teaching else teacher_role_id
            if role_id:
                await self.session.execute(text("""
                    INSERT INTO public.user_roles (id, user_id, role_id, school_id, is_active, created_by)
                    VALUES (:id, :uid, :rid, :sid, true, :admin)
                    ON CONFLICT (user_id, role_id, school_id) DO NOTHING
                """), {
                    "id": _uuid(), "uid": user_id,
                    "rid": role_id, "sid": self._school_id,
                    "admin": self.admin_uuid,
                })

            # ── teachers table (only for Teaching staff) ────────────────
            if not is_non_teaching:
                existing_teacher = await self.session.execute(
                    text("SELECT id FROM public.teachers WHERE user_id = :uid AND school_id = :sid LIMIT 1"),
                    {"uid": user_id, "sid": self._school_id},
                )
                t_row = existing_teacher.fetchone()

                if t_row:
                    tid = str(t_row[0])
                    await self.session.execute(text("""
                        UPDATE public.teachers SET
                            qualification = :qual, specialization = :spec,
                            joining_date = :jd, department = :dept,
                            updated_at = now()
                        WHERE id = :id
                    """), {
                        "id": tid, "qual": t.qualification,
                        "spec": t.specialization,
                        "jd": join_dt, "dept": t.department,
                    })
                else:
                    tid = _uuid()
                    emp_code = f"T-{len(self._teacher_map) + 1:03d}"
                    await self.session.execute(text("""
                        INSERT INTO public.teachers (
                            id, user_id, school_id, employee_code,
                            qualification, specialization, joining_date,
                            department, is_active, created_by
                        ) VALUES (
                            :id, :uid, :sid, :emp,
                            :qual, :spec, :jd,
                            :dept, true, :admin
                        )
                    """), {
                        "id": tid, "uid": user_id, "sid": self._school_id,
                        "emp": emp_code, "qual": t.qualification,
                        "spec": t.specialization, "jd": join_dt,
                        "dept": t.department, "admin": self.admin_uuid,
                    })

                self._teacher_map[name.lower()] = tid
                self._teacher_user_map[name.lower()] = user_id
            else:
                logger.info("  Non-teaching staff '%s' → auth + profile only", name)

        await self.session.flush()
        logger.info("  ✓ %d teachers, %d total staff processed",
                     len(self._teacher_map), len(teachers))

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
            key = f"{class_name}|{section}"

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
                    SELECT id FROM public.classes
                    WHERE school_id = :sid AND academic_year_id = :ayid
                      AND name = :name AND section = :sec
                    LIMIT 1
                """),
                {"sid": self._school_id, "ayid": self._academic_year_id,
                 "name": class_name, "sec": section},
            )
            row = existing.fetchone()

            if row:
                cid = str(row[0])
                await self.session.execute(text("""
                    UPDATE public.classes SET
                        grade_level = :gl, class_teacher_id = :ct,
                        max_students = :ms, room_number = :room,
                        updated_at = now()
                    WHERE id = :id
                """), {
                    "id": cid, "gl": grade_level,
                    "ct": class_teacher_id,
                    "ms": c.max_students, "room": c.room_number,
                })
            else:
                cid = _uuid()
                await self.session.execute(text("""
                    INSERT INTO public.classes (
                        id, school_id, academic_year_id, name, section,
                        grade_level, class_teacher_id, max_students,
                        room_number, is_active, created_by
                    ) VALUES (
                        :id, :sid, :ayid, :name, :sec,
                        :gl, :ct, :ms,
                        :room, true, :admin
                    )
                """), {
                    "id": cid, "sid": self._school_id,
                    "ayid": self._academic_year_id,
                    "name": class_name, "sec": section,
                    "gl": grade_level, "ct": class_teacher_id,
                    "ms": c.max_students, "room": c.room_number,
                    "admin": self.admin_uuid,
                })

            self._class_map[key] = cid

        await self.session.flush()
        logger.info("  ✓ %d classes processed", len(self._class_map))

    # ════════════════════════════════════════════════════════════════════════
    # Phase 5 — Class-Subject mapping
    # ════════════════════════════════════════════════════════════════════════

    async def _phase_5_class_subjects(self, class_subjects: list[ClassSubjectRow]) -> None:
        self.report.set_phase("class_subjects")
        logger.info("Phase 5: Class-subject mapping (%d rows)…", len(class_subjects))

        for cs in class_subjects:
            class_key = f"{cs.class_name.strip()}|{cs.section.strip().upper()}"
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
                    id, class_id, subject_id, teacher_id,
                    periods_per_week, school_id, academic_year_id, created_by
                ) VALUES (
                    :id, :cid, :subid, :tid,
                    :ppw, :sid, :ayid, :admin
                )
                ON CONFLICT (class_id, subject_id) DO UPDATE SET
                    teacher_id = EXCLUDED.teacher_id,
                    periods_per_week = EXCLUDED.periods_per_week,
                    updated_at = now()
            """), {
                "id": _uuid(), "cid": class_id, "subid": subject_id,
                "tid": teacher_id, "ppw": cs.periods_per_week,
                "sid": self._school_id, "ayid": self._academic_year_id,
                "admin": self.admin_uuid,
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
            text("SELECT id FROM public.roles WHERE name = 'student' LIMIT 1")
        )
        student_role_row = student_role.fetchone()
        student_role_id = str(student_role_row[0]) if student_role_row else None

        parent_role = await self.session.execute(
            text("SELECT id FROM public.roles WHERE name = 'parent' LIMIT 1")
        )
        parent_role_row = parent_role.fetchone()
        parent_role_id = str(parent_role_row[0]) if parent_role_row else None

        batch_size = 50
        total = len(students)

        for i in range(0, total, batch_size):
            batch = students[i: i + batch_size]
            logger.info("  Processing students %d–%d of %d…", i + 1, min(i + batch_size, total), total)

            for s in batch:
                await self._ingest_one_student(s, student_role_id, parent_role_id)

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
        username = generate_username(first_name, last_name, "student")
        email = build_dummy_email(username, self._school_id or "default")
        dob = parse_date(s.date_of_birth)
        gender = map_gender(s.gender)
        doa = parse_date(s.date_of_admission) or _today()

        # Password: {username}{dob_ddmmyyyy}{school_id_first8}
        dob_part = dob.strftime("%d%m%Y") if dob else "01012000"
        school_short = (self._school_id or "")[:8]
        password = f"{username}{dob_part}{school_short}"

        # Resolve class
        class_label = clean_string(s.class_label) or "1"
        section = (s.section or "A").strip().upper()
        # Try direct key first, then parse
        class_key = f"{class_label}|{section}"
        class_id = self._class_map.get(class_key)
        if not class_id:
            parsed_name, parsed_sec = parse_class_section(f"{class_label} {section}")
            class_key = f"{parsed_name}|{parsed_sec}"
            class_id = self._class_map.get(class_key)
        if not class_id:
            # Try matching just by grade level
            grade = map_grade_level(class_label)
            for k, v in self._class_map.items():
                parts = k.split("|")
                if map_grade_level(parts[0]) == grade and parts[1] == section:
                    class_id = v
                    break

        if not class_id:
            self.report.add_phase_warning(f"Class not found for student '{name}': {class_label}-{section}")
            return

        # ── Auth user ───────────────────────────────────────────────────
        user_id = await self.auth.create_user(
            email=email, password=password,
            user_metadata={"full_name": name, "role": "student"},
        )
        if not user_id:
            self.report.add_phase_warning(f"Skipping student '{name}': auth creation failed")
            return

        # ── Update profile (created by handle_new_user trigger) ─────────
        await self.session.execute(text("""
            UPDATE public.profiles SET
                first_name = :fn, last_name = :ln,
                phone = :phone, gender = :gender,
                date_of_birth = :dob,
                updated_at = now()
            WHERE id = :uid
        """), {
            "uid": user_id, "fn": first_name, "ln": last_name,
            "phone": normalize_phone(s.father_mobile or s.mother_mobile) if (s.father_mobile or s.mother_mobile) else None,
            "gender": gender, "dob": dob,
        })

        # ── user_roles ──────────────────────────────────────────────────
        if student_role_id:
            await self.session.execute(text("""
                INSERT INTO public.user_roles (id, user_id, role_id, school_id, is_active, created_by)
                VALUES (:id, :uid, :rid, :sid, true, :admin)
                ON CONFLICT (user_id, role_id, school_id) DO NOTHING
            """), {
                "id": _uuid(), "uid": user_id,
                "rid": student_role_id, "sid": self._school_id,
                "admin": self.admin_uuid,
            })

        # ── students table ──────────────────────────────────────────────
        existing = await self.session.execute(
            text("SELECT id FROM public.students WHERE admission_number = :adm AND school_id = :sid LIMIT 1"),
            {"adm": adm_no, "sid": self._school_id},
        )
        s_row = existing.fetchone()

        if s_row:
            student_id = str(s_row[0])
            await self.session.execute(text("""
                UPDATE public.students SET
                    user_id = :uid, current_class_id = :cid,
                    roll_number = :roll, date_of_birth = :dob,
                    date_of_admission = :doa, gender = :gender,
                    father_name = :fname, father_mobile = :fmob,
                    mother_name = :mname, mother_mobile = :mmob,
                    address = :addr, blood_group = :bg,
                    academic_status = 'active', updated_at = now()
                WHERE id = :id
            """), {
                "id": student_id, "uid": user_id, "cid": class_id,
                "roll": s.roll_number, "dob": dob, "doa": doa,
                "gender": gender,
                "fname": s.father_name, "fmob": normalize_phone(s.father_mobile) if s.father_mobile else None,
                "mname": s.mother_name, "mmob": normalize_phone(s.mother_mobile) if s.mother_mobile else None,
                "addr": s.address, "bg": s.blood_group,
            })
        else:
            student_id = _uuid()
            await self.session.execute(text("""
                INSERT INTO public.students (
                    id, user_id, school_id, admission_number,
                    current_class_id, roll_number, date_of_birth,
                    date_of_admission, gender,
                    father_name, father_mobile,
                    mother_name, mother_mobile,
                    address, blood_group,
                    academic_status, created_by
                ) VALUES (
                    :id, :uid, :sid, :adm,
                    :cid, :roll, :dob,
                    :doa, :gender,
                    :fname, :fmob,
                    :mname, :mmob,
                    :addr, :bg,
                    'active', :admin
                )
            """), {
                "id": student_id, "uid": user_id, "sid": self._school_id,
                "adm": adm_no, "cid": class_id, "roll": s.roll_number,
                "dob": dob, "doa": doa, "gender": gender,
                "fname": s.father_name,
                "fmob": normalize_phone(s.father_mobile) if s.father_mobile else None,
                "mname": s.mother_name,
                "mmob": normalize_phone(s.mother_mobile) if s.mother_mobile else None,
                "addr": s.address, "bg": s.blood_group,
                "admin": self.admin_uuid,
            })

        self._student_map[adm_no] = student_id
        self._student_user_map[adm_no] = user_id

        # ── class_history — initial enrollment ──────────────────────────
        await self.session.execute(text("""
            INSERT INTO public.class_history (
                id, student_id, class_id, academic_year_id,
                school_id, start_date, is_current, created_by
            ) VALUES (
                :id, :stid, :cid, :ayid,
                :sid, :start, true, :admin
            )
            ON CONFLICT DO NOTHING
        """), {
            "id": _uuid(), "stid": student_id, "cid": class_id,
            "ayid": self._academic_year_id, "sid": self._school_id,
            "start": doa, "admin": self.admin_uuid,
        })

        # ── Parent user (if father/mother info present) ─────────────────
        if parent_role_id and (s.father_name or s.mother_name):
            parent_name = s.father_name or s.mother_name or "Parent"
            pfirst, plast = split_name(parent_name)
            pusername = generate_username(pfirst, plast, "parent")
            pemail = build_dummy_email(pusername, self._school_id or "default")
            ppassword = f"{pusername}{dob_part}{school_short}"

            parent_uid = await self.auth.create_user(
                email=pemail, password=ppassword,
                user_metadata={"full_name": parent_name, "role": "parent"},
            )
            if parent_uid:
                await self.session.execute(text("""
                    UPDATE public.profiles SET
                        first_name = :fn, last_name = :ln,
                        phone = :phone, updated_at = now()
                    WHERE id = :uid
                """), {
                    "uid": parent_uid, "fn": pfirst, "ln": plast,
                    "phone": normalize_phone(s.father_mobile or s.mother_mobile)
                            if (s.father_mobile or s.mother_mobile) else None,
                })

                await self.session.execute(text("""
                    INSERT INTO public.user_roles (id, user_id, role_id, school_id, is_active, created_by)
                    VALUES (:id, :uid, :rid, :sid, true, :admin)
                    ON CONFLICT (user_id, role_id, school_id) DO NOTHING
                """), {
                    "id": _uuid(), "uid": parent_uid,
                    "rid": parent_role_id, "sid": self._school_id,
                    "admin": self.admin_uuid,
                })

                # Link parent ↔ student
                await self.session.execute(text("""
                    INSERT INTO public.student_parents (
                        id, student_id, parent_id, relationship, is_primary, created_by
                    ) VALUES (:id, :stid, :pid, :rel, true, :admin)
                    ON CONFLICT DO NOTHING
                """), {
                    "id": _uuid(), "stid": student_id, "pid": parent_uid,
                    "rel": "father" if s.father_name else "mother",
                    "admin": self.admin_uuid,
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

            start = parse_date(e.start_date)
            end = parse_date(e.end_date)

            existing = await self.session.execute(
                text("""
                    SELECT id FROM public.exams
                    WHERE school_id = :sid AND academic_year_id = :ayid AND name = :n
                    LIMIT 1
                """),
                {"sid": self._school_id, "ayid": self._academic_year_id, "n": name},
            )
            row = existing.fetchone()

            if row:
                eid = str(row[0])
                await self.session.execute(text("""
                    UPDATE public.exams SET
                        description = :desc,
                        start_date = :start, end_date = :end,
                        total_marks = :tm, passing_marks = :pm,
                        updated_at = now()
                    WHERE id = :id
                """), {
                    "id": eid, "desc": e.description,
                    "start": start, "end": end,
                    "tm": e.total_marks, "pm": e.passing_marks,
                })
            else:
                eid = _uuid()
                await self.session.execute(text("""
                    INSERT INTO public.exams (
                        id, school_id, academic_year_id, name,
                        description, start_date, end_date,
                        total_marks, passing_marks, status, created_by
                    ) VALUES (
                        :id, :sid, :ayid, :name,
                        :desc, :start, :end,
                        :tm, :pm, 'scheduled', :admin
                    )
                """), {
                    "id": eid, "sid": self._school_id,
                    "ayid": self._academic_year_id, "name": name,
                    "desc": e.description, "start": start, "end": end,
                    "tm": e.total_marks, "pm": e.passing_marks,
                    "admin": self.admin_uuid,
                })

            self._exam_map[name.lower()] = eid

            # ── exam_classes: link exam to ALL classes ───────────────────
            for class_id in self._class_map.values():
                await self.session.execute(text("""
                    INSERT INTO public.exam_classes (id, exam_id, class_id, created_by)
                    VALUES (:id, :eid, :cid, :admin)
                    ON CONFLICT DO NOTHING
                """), {
                    "id": _uuid(), "eid": eid, "cid": class_id,
                    "admin": self.admin_uuid,
                })

        await self.session.flush()
        logger.info("  ✓ %d exams processed", len(self._exam_map))

    # ════════════════════════════════════════════════════════════════════════
    # Phase 8 — Financial (fee_terms + fee_components + fee_class_amounts)
    # ════════════════════════════════════════════════════════════════════════

    async def _phase_8_financial(self, data: ParsedFinancialData) -> None:
        self.report.set_phase("financial")
        logger.info("Phase 8: Financial…")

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
                ftid = str(ft_row[0])
            else:
                ftid = _uuid()
                await self.session.execute(text("""
                    INSERT INTO public.fee_terms (
                        id, school_id, academic_year_id, name,
                        start_date, end_date, due_date, created_by
                    ) VALUES (
                        :id, :sid, :ayid, :name,
                        :start, :end, :due, :admin
                    )
                """), {
                    "id": ftid, "sid": self._school_id,
                    "ayid": self._academic_year_id, "name": q_name,
                    "start": q_start, "end": q_end, "due": due_date,
                    "admin": self.admin_uuid,
                })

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
                fcid = str(fc_row[0])
                await self.session.execute(text("""
                    UPDATE public.fee_components SET
                        category = :cat, recurrence_type = :rec,
                        default_amount = :amt, is_refundable = :ref,
                        description = :desc, updated_at = now()
                    WHERE id = :id
                """), {
                    "id": fcid, "cat": fc.category,
                    "rec": fc.recurrence_type, "amt": fc.default_amount,
                    "ref": fc.is_refundable, "desc": fc.description,
                })
            else:
                fcid = _uuid()
                await self.session.execute(text("""
                    INSERT INTO public.fee_components (
                        id, school_id, name, category, recurrence_type,
                        default_amount, is_refundable, description, created_by
                    ) VALUES (
                        :id, :sid, :name, :cat, :rec,
                        :amt, :ref, :desc, :admin
                    )
                """), {
                    "id": fcid, "sid": self._school_id, "name": comp_name,
                    "cat": fc.category, "rec": fc.recurrence_type,
                    "amt": fc.default_amount, "ref": fc.is_refundable,
                    "desc": fc.description, "admin": self.admin_uuid,
                })

            self._fee_component_map[comp_name.lower()] = fcid

            # ── fee_class_amounts: set amount per class per term ─────────
            for class_id in self._class_map.values():
                for term_id in self._fee_term_map.values():
                    # For quarterly recurrence, divide by 4
                    if fc.recurrence_type.lower() in ("annual", "yearly"):
                        term_amount = (fc.default_amount or 0) / max(len(self._fee_term_map), 1)
                    else:
                        term_amount = fc.default_amount or 0

                    await self.session.execute(text("""
                        INSERT INTO public.fee_class_amounts (
                            id, fee_component_id, class_id, fee_term_id,
                            amount, school_id, academic_year_id, created_by
                        ) VALUES (
                            :id, :fcid, :cid, :ftid,
                            :amt, :sid, :ayid, :admin
                        )
                        ON CONFLICT (fee_component_id, class_id, fee_term_id) DO UPDATE SET
                            amount = EXCLUDED.amount,
                            updated_at = now()
                    """), {
                        "id": _uuid(), "fcid": fcid, "cid": class_id,
                        "ftid": term_id, "amt": round(term_amount, 2),
                        "sid": self._school_id, "ayid": self._academic_year_id,
                        "admin": self.admin_uuid,
                    })

        await self.session.flush()
        logger.info("  ✓ %d fee components, %d fee terms processed",
                     len(self._fee_component_map), len(self._fee_term_map))

    # ════════════════════════════════════════════════════════════════════════
    # Phase 9 — Discounts
    # ════════════════════════════════════════════════════════════════════════

    async def _phase_9_discounts(self, discounts: list[DiscountRow]) -> None:
        self.report.set_phase("discounts")
        logger.info("Phase 9: Discounts (%d rows)…", len(discounts))

        for d in discounts:
            student_name = clean_string(d.student_name)
            if not student_name:
                continue

            # Find student by admission number first, then by fuzzy name match
            student_id = None
            if d.admission_number:
                adm = clean_string(d.admission_number)
                student_id = self._student_map.get(adm)

            if not student_id:
                # Try fuzzy match against student names in DB
                result = await self.session.execute(
                    text("""
                        SELECT s.id, p.first_name || ' ' || COALESCE(p.last_name, '') as full_name
                        FROM public.students s
                        JOIN public.profiles p ON p.id = s.user_id
                        WHERE s.school_id = :sid
                    """),
                    {"sid": self._school_id},
                )
                rows = result.fetchall()
                best_match = None
                best_score = 0.0
                from difflib import SequenceMatcher
                for row in rows:
                    score = SequenceMatcher(None, student_name.lower(), str(row[1]).lower()).ratio()
                    if score > best_score and score > 0.7:
                        best_score = score
                        best_match = str(row[0])
                student_id = best_match

            if not student_id:
                self.report.add_phase_warning(f"Student not found for discount: {student_name}")
                continue

            # Normalize discount type
            dtype = (d.discount_type or "FLAT").upper().strip()
            if dtype in ("PERCENT", "%", "PERCENTAGE"):
                dtype = "percentage"
            elif dtype in ("FLAT", "FIXED", "AMOUNT"):
                dtype = "flat"
            else:
                dtype = "flat"

            await self.session.execute(text("""
                INSERT INTO public.student_discounts (
                    id, student_id, school_id, academic_year_id,
                    discount_type, amount, applicable_components,
                    is_active, created_by
                ) VALUES (
                    :id, :stid, :sid, :ayid,
                    :dtype, :amt, :comp,
                    true, :admin
                )
                ON CONFLICT DO NOTHING
            """), {
                "id": _uuid(), "stid": student_id,
                "sid": self._school_id, "ayid": self._academic_year_id,
                "dtype": dtype, "amt": d.amount,
                "comp": d.applicable_components,
                "admin": self.admin_uuid,
            })

        await self.session.flush()
        logger.info("  ✓ discounts processed")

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
                    id, school_id, academic_year_id, title,
                    description, start_date, end_date,
                    event_type, created_by
                ) VALUES (
                    :id, :sid, :ayid, :title,
                    :desc, :start, :end,
                    'holiday', :admin
                )
                ON CONFLICT DO NOTHING
            """), {
                "id": _uuid(), "sid": self._school_id,
                "ayid": self._academic_year_id, "title": title,
                "desc": h.description, "start": start, "end": end,
                "admin": self.admin_uuid,
            })

        await self.session.flush()
        logger.info("  ✓ holidays processed")
