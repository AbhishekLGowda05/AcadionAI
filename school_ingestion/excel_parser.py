"""
Excel parser — reads Academic + Financial templates into typed Pydantic models.

Uses openpyxl to read .xlsx files.  Handles the real-world template layout where
each sheet starts with several instruction rows, followed by a header row, then
data rows.  Sheet names may carry number prefixes (e.g. "1. School Information").
"""

from __future__ import annotations

import logging
import re
from datetime import date, datetime
from typing import Any

import openpyxl
from openpyxl.worksheet.worksheet import Worksheet

from models import (
    AcademicYearRow,
    ClassRow,
    ClassSubjectRow,
    DiscountRow,
    ExamRow,
    FeeComponentRow,
    FinancialSettingsRow,
    HolidayRow,
    ParsedAcademicData,
    ParsedFinancialData,
    PaymentTermOverrideRow,
    SchoolInfoRow,
    StudentRow,
    SubjectRow,
    TeacherRow,
)

logger = logging.getLogger(__name__)

# ── Fingerprint sheet names used for file-type auto-detection ───────────────
# These are normalized (lowercase, number-prefix stripped) names.
_ACADEMIC_FINGERPRINTS = frozenset([
    "school information", "school info", "subjects", "teachers", "classes",
    "class subjects", "students", "exams", "holidays",
])
_FINANCIAL_FINGERPRINTS = frozenset([
    "school financial settings", "financial settings", "fee components",
    "fee structure", "student discounts", "discounts",
    "student payment terms", "payment terms",
])


def detect_file_type(path: str) -> str:
    """Peek at sheet names in an Excel file and classify it.

    Returns:
        ``"academic"``  – file contains academic-template sheets
        ``"financial"`` – file contains financial-template sheets
        ``"unknown"``   – could not determine
    """
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    try:
        norm_names = set()
        for s in wb.sheetnames:
            norm = re.sub(r"^\d+[\.\)\-\s]+\s*", "", s).strip().lower()
            norm_names.add(norm)

        acad_hits = norm_names & _ACADEMIC_FINGERPRINTS
        fin_hits = norm_names & _FINANCIAL_FINGERPRINTS
        if fin_hits and not acad_hits:
            return "financial"
        if acad_hits and not fin_hits:
            return "academic"
        if acad_hits and fin_hits:
            # Both? Treat as academic (combined workbook).
            return "academic"
        return "unknown"
    finally:
        wb.close()


# ── Helpers ─────────────────────────────────────────────────────────────────

def _find_sheet(wb: openpyxl.Workbook, *candidates: str) -> Worksheet | None:
    """Find a sheet by case-insensitive name match against candidates.

    Handles numbered prefixes like '1. School Information' by stripping
    leading digits + punctuation before comparing.
    """
    def _normalize(name: str) -> str:
        return re.sub(r"^\d+[\.\)\-\s]+\s*", "", name).strip().lower()

    norm_map = {_normalize(s): s for s in wb.sheetnames}
    lower_map = {s.lower(): s for s in wb.sheetnames}

    for c in candidates:
        cl = c.lower()
        if cl in lower_map:
            return wb[lower_map[cl]]
        if cl in norm_map:
            return wb[norm_map[cl]]
    return None


def _safe_str_number(val: Any) -> str | None:
    """Convert int/float phone numbers from openpyxl to clean string."""
    if val is None:
        return None
    if isinstance(val, float):
        return str(int(val))
    if isinstance(val, int):
        return str(val)
    return str(val).strip() or None


def _safe_date(val: Any) -> date | None:
    """Extract a date from a datetime/date/string value."""
    if val is None:
        return None
    if isinstance(val, datetime):
        return val.date()
    if isinstance(val, date):
        return val
    s = str(val).strip()
    if not s:
        return None
    for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%Y/%m/%d"):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    return None


def _parse_bool(val: Any) -> bool:
    if val is None:
        return False
    if isinstance(val, bool):
        return val
    return str(val).strip().lower() in ("yes", "true", "1", "y", "on")


def _to_str(val: Any) -> str | None:
    if val is None:
        return None
    s = str(val).strip()
    return s if s else None


def _to_float(val: Any) -> float | None:
    if val is None:
        return None
    try:
        return float(val)
    except (ValueError, TypeError):
        return None


def _read_rows(ws: Worksheet, header_row: int) -> list[list[Any]]:
    """Read data rows from *header_row + 1* onward, returning raw value lists.

    Skips completely empty rows.
    """
    rows: list[list[Any]] = []
    for row in ws.iter_rows(min_row=header_row + 1, values_only=True):
        if any(v is not None for v in row):
            rows.append(list(row))
    return rows


def _col(row: list[Any], idx: int) -> Any:
    """Safe column access by 0-based index."""
    if idx < len(row):
        return row[idx]
    return None


# ── KV helpers (for financial settings legacy format) ───────────────────────

def _kv_sheet(ws: Worksheet) -> dict[str, Any]:
    """Parse a key-value sheet (column A = key, column B = value)."""
    data: dict[str, Any] = {}
    for row in ws.iter_rows(min_row=1, max_col=2):
        key_cell = row[0].value
        val_cell = row[1].value if len(row) > 1 else None
        if key_cell is not None:
            key = re.sub(r"[^a-z0-9]+", "_", str(key_cell).strip().lower()).strip("_")
            data[key] = val_cell
    return data


# ── Parser Class ────────────────────────────────────────────────────────────

class ExcelParser:
    """Stateless parser for school Excel templates."""

    # ════════════════════════════════════════════════════════════════════════
    # Public API
    # ════════════════════════════════════════════════════════════════════════

    def parse_academic(self, path: str) -> ParsedAcademicData:
        """Parse the Academic template Excel file."""
        wb = openpyxl.load_workbook(path, data_only=True, read_only=False)
        logger.info("Sheets found in workbook: %s", wb.sheetnames)
        try:
            school_info = self._parse_school_info(wb)
            subjects = self._parse_subjects(wb)
            teachers = self._parse_teachers(wb)
            classes = self._parse_classes(wb)
            class_subjects = self._parse_class_subjects(wb)
            students = self._parse_students(wb)
            exams = self._parse_exams(wb)
            holidays = self._parse_holidays(wb)
            academic_year = self._derive_academic_year(students)
        finally:
            wb.close()

        return ParsedAcademicData(
            school_info=school_info,
            academic_year=academic_year,
            subjects=subjects,
            teachers=teachers,
            classes=classes,
            class_subjects=class_subjects,
            students=students,
            exams=exams,
            holidays=holidays,
        )

    def parse_financial(self, path: str) -> ParsedFinancialData:
        """Parse the Financial template Excel file."""
        wb = openpyxl.load_workbook(path, data_only=True, read_only=False)
        try:
            settings = self._parse_financial_settings(wb)
            fee_components = self._parse_fee_components(wb)
            discounts = self._parse_discounts(wb)
            payment_term_overrides = self._parse_payment_terms(wb)
        finally:
            wb.close()

        return ParsedFinancialData(
            settings=settings,
            fee_components=fee_components,
            discounts=discounts,
            payment_term_overrides=payment_term_overrides,
        )

    # ════════════════════════════════════════════════════════════════════════
    # Sheet parsers
    # ════════════════════════════════════════════════════════════════════════

    # ── School Info ─────────────────────────────────────────────────────────
    # Sheet: "1. School Information"
    # Header row: 6, Data starts: 7, Only first data row used
    # Tabular layout: Col 0..14

    def _parse_school_info(self, wb: openpyxl.Workbook) -> SchoolInfoRow:
        ws = _find_sheet(wb, "School Information", "School Info", "School")
        if ws is None:
            raise ValueError("Missing 'School Information' sheet in academic template")

        rows = _read_rows(ws, header_row=6)
        if not rows:
            raise ValueError("No data row found in 'School Information' sheet")

        r = rows[0]  # first (and only expected) data row
        return SchoolInfoRow(
            school_name=_to_str(_col(r, 0)) or "",
            address=_to_str(_col(r, 2)) or "",
            city=_to_str(_col(r, 3)) or "",
            state=_to_str(_col(r, 4)) or "",
            pin_code=_safe_str_number(_col(r, 5)) or "",
            phone=_safe_str_number(_col(r, 6)),
            email=_to_str(_col(r, 7)) or "",
            website=_to_str(_col(r, 8)),
            board=_to_str(_col(r, 9)),
            affiliation_number=_safe_str_number(_col(r, 10)),
            udise_code=_safe_str_number(_col(r, 11)),
            principal_name=_to_str(_col(r, 12)),
            principal_email=_to_str(_col(r, 13)),
            principal_phone=_safe_str_number(_col(r, 14)),
        )

    # ── Academic Year (derived from student admission numbers) ──────────────

    def _derive_academic_year(self, students: list[StudentRow]) -> AcademicYearRow:
        """Derive academic year from admission numbers like 'KA502-01/2025-26'."""
        for s in students:
            if s.admission_number and "/" in s.admission_number:
                parts = s.admission_number.rsplit("/", 1)
                ay_name = parts[-1].strip()
                # Expect pattern like "2025-26"
                m = re.match(r"(\d{4})-(\d{2,4})", ay_name)
                if m:
                    start_year = int(m.group(1))
                    end_suffix = m.group(2)
                    end_year = int(end_suffix) if len(end_suffix) == 4 else int(str(start_year)[:2] + end_suffix)
                    return AcademicYearRow(
                        name=ay_name,
                        start_date=date(start_year, 6, 1),
                        end_date=date(end_year, 3, 31),
                        is_active=True,
                    )

        # Fallback default
        logger.warning("Could not derive academic year from admission numbers — using default 2025-26")
        return AcademicYearRow(
            name="2025-26",
            start_date=date(2025, 6, 1),
            end_date=date(2026, 3, 31),
            is_active=True,
        )

    # ── Subjects ────────────────────────────────────────────────────────────
    # Sheet: "4. Subjects"
    # Header row: 6, Data starts: 7
    # Cols: 0=Name, 1=Type, 2=Is Language, 3=Is Elective

    def _parse_subjects(self, wb: openpyxl.Workbook) -> list[SubjectRow]:
        ws = _find_sheet(wb, "Subjects", "Subject List", "Subject")
        if ws is None:
            logger.warning("No 'Subjects' sheet found")
            return []

        subjects: list[SubjectRow] = []
        for r in _read_rows(ws, header_row=6):
            name = _to_str(_col(r, 0))
            if not name:
                continue

            stype = _to_str(_col(r, 1)) or "Core"
            is_lang = _parse_bool(_col(r, 2))
            is_elect = _parse_bool(_col(r, 3))
            is_comp = not is_elect

            # Assign language level heuristic
            lang_level = None
            name_lower = name.lower()
            if is_lang or stype.strip().lower() == "language":
                if "english" in name_lower:
                    lang_level = 1
                elif "kannada" in name_lower:
                    lang_level = 2
                elif "hindi" in name_lower:
                    lang_level = 3

            subjects.append(SubjectRow(
                name=name,
                subject_type=stype.strip(),
                is_language=is_lang,
                is_elective=is_elect,
                is_compulsory=is_comp,
                language_level=lang_level,
            ))

        return subjects

    # ── Teachers ────────────────────────────────────────────────────────────
    # Sheet: "5. Teachers"
    # Header row: 7, Data starts: 8
    # Cols: 0=Name, 1=Mobile, 2=Email, 3=Qualification, 4=Specialization,
    #        5=Subjects Taught, 6=Join Date, 7=Staff Type, 8=Department

    def _parse_teachers(self, wb: openpyxl.Workbook) -> list[TeacherRow]:
        ws = _find_sheet(wb, "Teachers", "Staff", "Teacher List", "Staff List")
        if ws is None:
            logger.warning("No 'Teachers' sheet found")
            return []

        teachers: list[TeacherRow] = []
        for r in _read_rows(ws, header_row=7):
            name = _to_str(_col(r, 0))
            if not name:
                continue

            staff_type_raw = _to_str(_col(r, 7))
            staff_type = staff_type_raw.strip() if staff_type_raw else "Teaching"

            teachers.append(TeacherRow(
                name=name,
                mobile=_safe_str_number(_col(r, 1)),
                qualification=_to_str(_col(r, 3)),
                specialization=_to_str(_col(r, 4)),
                subjects_taught=_to_str(_col(r, 5)),
                join_date=_safe_date(_col(r, 6)),
                staff_type=staff_type,
                department=_to_str(_col(r, 8)),
            ))

        return teachers

    # ── Classes ─────────────────────────────────────────────────────────────
    # Sheet: "3. Classes & Sections"
    # Header row: 6, Data starts: 7
    # Cols: 0=Class Name, 1=Section, 2=Class Teacher, 3=Room Number, 4=Max Students

    def _parse_classes(self, wb: openpyxl.Workbook) -> list[ClassRow]:
        ws = _find_sheet(wb, "Classes & Sections", "Classes", "Class", "Sections")
        if ws is None:
            logger.warning("No 'Classes' sheet found")
            return []

        classes: list[ClassRow] = []
        for r in _read_rows(ws, header_row=6):
            raw_class = _col(r, 0)
            if raw_class is None:
                continue

            # openpyxl reads integer cells as float (1 → 1.0); strip the .0
            if isinstance(raw_class, float) and raw_class == int(raw_class):
                class_name = str(int(raw_class))
            else:
                class_name = str(raw_class).strip()

            section = _col(r, 1)
            max_students = _col(r, 4)

            classes.append(ClassRow(
                class_name=class_name,
                section=str(section).strip().upper() if section else "A",
                class_teacher_name=_to_str(_col(r, 2)),
                room_number=_to_str(_col(r, 3)),
                max_students=int(max_students) if max_students else 40,
            ))

        return classes

    # ── Class Subjects ──────────────────────────────────────────────────────
    # Sheet: "6. Class Subjects & Teachers"
    # Header row: 6, Data starts: 7
    # Cols: 0=Class Name, 1=Section, 2=Subject Name, 3=Teacher Name, 4=Periods/Week

    def _parse_class_subjects(self, wb: openpyxl.Workbook) -> list[ClassSubjectRow]:
        ws = _find_sheet(wb, "Class Subjects & Teachers", "Class Subjects", "Subject Allocation")
        if ws is None:
            logger.warning("No 'Class Subjects' sheet found")
            return []

        result: list[ClassSubjectRow] = []
        for r in _read_rows(ws, header_row=6):
            raw_class = _col(r, 0)
            subject = _col(r, 2)
            if raw_class is None or subject is None:
                continue

            # openpyxl reads integer cells as float (1 → 1.0); strip the .0
            if isinstance(raw_class, float) and raw_class == int(raw_class):
                class_name = str(int(raw_class))
            else:
                class_name = str(raw_class).strip()

            periods = _col(r, 4)
            result.append(ClassSubjectRow(
                class_name=class_name,
                section=str(_col(r, 1)).strip().upper() if _col(r, 1) else "A",
                subject_name=str(subject).strip(),
                teacher_name=_to_str(_col(r, 3)),
                periods_per_week=int(periods) if periods else None,
            ))

        return result

    # ── Students ────────────────────────────────────────────────────────────
    # Sheet: "7. Students"
    # Header row: 8, Data starts: 9
    # Cols: 0=Admission#, 1=Name, 2=Class(Roman), 3=Section, 4=Roll,
    #        5=DOB, 6=Gender, 7=DOA, 8=SATS, 9=Blood, 10=Aadhaar,
    #        11=Father, 12=Mother, 13=Father Mobile, 14=Mother Mobile,
    #        15=Address, 16=Email

    def _parse_students(self, wb: openpyxl.Workbook) -> list[StudentRow]:
        ws = _find_sheet(wb, "Students", "Student List", "Student Data", "Student")
        if ws is None:
            logger.warning("No 'Students' sheet found")
            return []

        students: list[StudentRow] = []
        for r in _read_rows(ws, header_row=8):
            name = _to_str(_col(r, 1))
            if not name:
                continue

            class_label = _col(r, 2)
            section = _col(r, 3)
            gender_raw = _to_str(_col(r, 6))

            # openpyxl reads integer cells as float (1 → 1.0); strip the .0
            if isinstance(class_label, float) and class_label == int(class_label):
                class_label_str = str(int(class_label))
            elif class_label is not None:
                class_label_str = str(class_label).strip()
            else:
                class_label_str = "1"

            students.append(StudentRow(
                admission_number=_to_str(_col(r, 0)),
                name=name,
                class_label=class_label_str,
                section=str(section).strip().upper() if section else "A",
                roll_number=_safe_str_number(_col(r, 4)),
                date_of_birth=_safe_date(_col(r, 5)),
                gender=gender_raw.strip().upper() if gender_raw else None,
                date_of_admission=_safe_date(_col(r, 7)),
                father_name=_to_str(_col(r, 11)),
                mother_name=_to_str(_col(r, 12)),
                father_mobile=_safe_str_number(_col(r, 13)),
                mother_mobile=_safe_str_number(_col(r, 14)),
                address=_to_str(_col(r, 15)),
                email=_to_str(_col(r, 16)),
                blood_group=_to_str(_col(r, 9)),
            ))

        return students

    # ── Exams ───────────────────────────────────────────────────────────────
    # Sheet: "8. Exams"
    # Header row: 5, Data starts: 6
    # Cols: 0=Exam Name, 1=Description, 2=Passing Marks

    def _parse_exams(self, wb: openpyxl.Workbook) -> list[ExamRow]:
        ws = _find_sheet(wb, "Exams", "Exam Schedule", "Examination")
        if ws is None:
            logger.warning("No 'Exams' sheet found")
            return []

        exams: list[ExamRow] = []
        for r in _read_rows(ws, header_row=5):
            name = _to_str(_col(r, 0))
            if not name:
                continue
            exams.append(ExamRow(
                exam_name=name,
                description=_to_str(_col(r, 1)),
                passing_marks=_to_float(_col(r, 2)),
            ))

        return exams

    # ── Holidays ────────────────────────────────────────────────────────────
    # Sheet: "9. School Holidays"
    # Header row: 6, Data starts: 7
    # Cols: 0=Holiday Name, 1=Date, 2=Description

    def _parse_holidays(self, wb: openpyxl.Workbook) -> list[HolidayRow]:
        ws = _find_sheet(wb, "School Holidays", "Holidays", "Events", "School Events")
        if ws is None:
            logger.warning("No 'Holidays' sheet found")
            return []

        holidays: list[HolidayRow] = []
        for r in _read_rows(ws, header_row=6):
            title = _to_str(_col(r, 0))
            holiday_date = _safe_date(_col(r, 1))
            if not title or not holiday_date:
                continue
            holidays.append(HolidayRow(
                title=title,
                start_date=holiday_date,
                end_date=holiday_date,
                description=_to_str(_col(r, 2)),
            ))

        return holidays

    # ════════════════════════════════════════════════════════════════════════
    # Financial template parsers (kept as-is — uses KV / header style)
    # ════════════════════════════════════════════════════════════════════════

    def _parse_financial_settings(self, wb: openpyxl.Workbook) -> FinancialSettingsRow:
        ws = _find_sheet(wb,
            "School Financial Settings",
            "Financial Settings",
            "Settings",
            "School Settings",
        )
        if ws is None:
            return FinancialSettingsRow(
                academic_year_start=None,
                academic_year_end=None,
                payment_term="Quarterly",
                late_fee_enabled=False,
                gst_applicable=False,
            )

        # Tabular layout: row 1 = headers, row 2 = data
        rows = _read_rows(ws, header_row=1)
        if not rows:
            return FinancialSettingsRow(
                academic_year_start=None,
                academic_year_end=None,
                payment_term="Quarterly",
                late_fee_enabled=False,
                gst_applicable=False,
            )

        r = rows[0]  # single data row
        return FinancialSettingsRow(
            academic_year_start=_safe_date(_col(r, 0)),
            academic_year_end=_safe_date(_col(r, 1)),
            payment_term=_to_str(_col(r, 2)) or "Quarterly",
            late_fee_enabled=_parse_bool(_col(r, 4)),
            gst_applicable=False,
        )

    def _parse_fee_components(self, wb: openpyxl.Workbook) -> list[FeeComponentRow]:
        ws = _find_sheet(wb, "Fee Components", "Fee Structure", "Fees")
        if ws is None:
            logger.warning("No 'Fee Components' sheet found")
            return []

        # Row 1 = instruction text, Row 2 = headers, Row 3+ = data
        headers = self._header_row_from(ws, 2)
        components: list[FeeComponentRow] = []

        for row in self._data_rows_from(ws, 3):
            name = self._cell_by_header(row, headers,
                "Fee Component Name", "Component Name", "Name", "Fee Name")
            if not name:
                continue

            recurrence = _to_str(self._cell_by_header(row, headers,
                "Recurrence Type", "Frequency", "Recurrence")) or "Annual"

            # Normalize typos and variants
            recurrence_clean = recurrence.strip().lower()
            if recurrence_clean in ("annual", "anuual", "anual", "yearly"):
                recurrence = "Annual"
            elif recurrence_clean in ("monthly",):
                recurrence = "Monthly"
            elif recurrence_clean in ("quarterly",):
                recurrence = "Quarterly"
            elif recurrence_clean in ("one-time", "onetime", "one_time", "once"):
                recurrence = "One-Time"
            else:
                recurrence = "Annual"

            components.append(FeeComponentRow(
                name=str(name).strip(),
                category=_to_str(self._cell_by_header(row, headers,
                    "Category", "Fee Category", "Type")),
                recurrence_type=recurrence,
                default_amount=_to_float(self._cell_by_header(row, headers,
                    "Default Amount", "Amount", "Fee Amount")) or 0.0,
                is_refundable=_parse_bool(self._cell_by_header(row, headers,
                    "Refundable?", "Refundable", "Is Refundable")),
                description=_to_str(self._cell_by_header(row, headers,
                    "Description", "Notes")),
            ))

        return components

    def _parse_discounts(self, wb: openpyxl.Workbook) -> list[DiscountRow]:
        ws = _find_sheet(wb, "Student Discounts", "Discounts", "Discount")
        if ws is None:
            logger.warning("No 'Discounts' sheet found")
            return []

        # Row 1 = instruction text, Row 2 = headers, Row 3+ = data
        headers = self._header_row_from(ws, 2)
        discounts: list[DiscountRow] = []

        for row in self._data_rows_from(ws, 3):
            student_name = self._cell_by_header(row, headers,
                "Student Name", "Name", "Student")
            if not student_name:
                continue

            dtype = _to_str(self._cell_by_header(row, headers,
                "Discount Type", "Type")) or "FLAT"
            amount = _to_float(self._cell_by_header(row, headers,
                "Discount Value", "Discount Amount", "Amount", "Value")) or 0.0
            applicable = _to_str(self._cell_by_header(row, headers,
                "Applies To", "Applicable Components", "Components",
                "Applied To")) or "ALL"

            discounts.append(DiscountRow(
                student_name=str(student_name).strip(),
                admission_number=_to_str(self._cell_by_header(row, headers,
                    "Student Admission Number", "Admission Number", "Admission No")),
                discount_type=dtype.upper().strip(),
                amount=amount,
                applicable_components=applicable,
            ))

        return discounts

    def _parse_payment_terms(self, wb: openpyxl.Workbook) -> list[PaymentTermOverrideRow]:
        ws = _find_sheet(wb, "Student Payment Terms", "Payment Terms")
        if ws is None:
            return []

        # Row 1 = instruction text, Row 2 = header, Row 3+ = data
        headers = self._header_row_from(ws, 2)
        overrides: list[PaymentTermOverrideRow] = []

        for row in self._data_rows_from(ws, 3):
            adm = self._cell_by_header(row, headers,
                "Student Admission Number", "Admission Number", "Admission No")
            name = self._cell_by_header(row, headers,
                "Student Name", "Name", "Student")
            term = self._cell_by_header(row, headers,
                "Payment Term", "Payment Schedule")
            reason = self._cell_by_header(row, headers, "Reason/Notes", "Notes", "Reason")

            if not adm and not name:
                continue

            overrides.append(PaymentTermOverrideRow(
                admission_number=_to_str(adm),
                student_name=_to_str(name),
                payment_term=_to_str(term) or "Quarterly",
                reason=_to_str(reason),
            ))

        return overrides

    # ── Internal header-based helpers (for financial sheets) ────────────────

    @staticmethod
    def _header_row_from(ws: Worksheet, row_num: int) -> dict[str, int]:
        """Read a specific row as header names → column indices (0-based)."""
        headers: dict[str, int] = {}
        for idx, cell in enumerate(ws[row_num]):
            if cell.value is not None:
                key = re.sub(r"[^a-z0-9]+", "_", str(cell.value).strip().lower()).strip("_")
                headers[key] = idx
        return headers

    @staticmethod
    def _data_rows_from(ws: Worksheet, start_row: int) -> list[tuple]:
        """Return non-empty rows starting from start_row."""
        all_rows = list(ws.iter_rows(min_row=start_row))
        return [r for r in all_rows if any(c.value is not None for c in r)]

    @staticmethod
    def _cell_by_header(row: tuple, headers: dict[str, int], *names: str) -> Any:
        """Get cell value by trying multiple header name variants."""
        for name in names:
            key = re.sub(r"[^a-z0-9]+", "_", name.strip().lower()).strip("_")
            if key in headers:
                idx = headers[key]
                if idx < len(row):
                    val = row[idx]
                    if hasattr(val, "value"):
                        val = val.value
                    return val
        return None
