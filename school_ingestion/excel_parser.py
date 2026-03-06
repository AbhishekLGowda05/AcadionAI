"""
Excel parser — reads Academic + Financial templates into typed Pydantic models.

Uses openpyxl to read .xlsx files. Handles:
- Sheet name variations (case-insensitive matching)
- Missing/extra columns (logs warnings)
- Type coercion via Pydantic validators
"""

from __future__ import annotations

import logging
import re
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
    SchoolInfoRow,
    StudentRow,
    SubjectRow,
    TeacherRow,
)

logger = logging.getLogger(__name__)


# ── Helpers ─────────────────────────────────────────────────────────────────

def _find_sheet(wb: openpyxl.Workbook, *candidates: str) -> Worksheet | None:
    """Find a sheet by case-insensitive name match against candidates."""
    lower_names = {s.lower(): s for s in wb.sheetnames}
    for c in candidates:
        if c.lower() in lower_names:
            return wb[lower_names[c.lower()]]
    return None


def _header_row(ws: Worksheet) -> dict[str, int]:
    """Read first row as header names → column indices (0-based)."""
    headers: dict[str, int] = {}
    for idx, cell in enumerate(ws[1]):
        if cell.value is not None:
            key = re.sub(r"[^a-z0-9]+", "_", str(cell.value).strip().lower()).strip("_")
            headers[key] = idx
    return headers


def _cell(row: tuple, headers: dict[str, int], *names: str) -> Any:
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


def _rows(ws: Worksheet) -> list[tuple]:
    """Return all data rows (skip header), filter empty."""
    all_rows = list(ws.iter_rows(min_row=2))
    return [r for r in all_rows if any(c.value is not None for c in r)]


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


# ── Parser Class ────────────────────────────────────────────────────────────

class ExcelParser:
    """Stateless parser for school Excel templates."""

    def parse_academic(self, path: str) -> ParsedAcademicData:
        """Parse the Academic template Excel file."""
        wb = openpyxl.load_workbook(path, data_only=True, read_only=False)
        try:
            school_info = self._parse_school_info(wb)
            academic_year = self._parse_academic_year(wb)
            subjects = self._parse_subjects(wb)
            teachers = self._parse_teachers(wb)
            classes = self._parse_classes(wb)
            class_subjects = self._parse_class_subjects(wb)
            students = self._parse_students(wb)
            exams = self._parse_exams(wb)
            holidays = self._parse_holidays(wb)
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
        finally:
            wb.close()

        return ParsedFinancialData(
            settings=settings,
            fee_components=fee_components,
            discounts=discounts,
        )

    # ── School Info ─────────────────────────────────────────────────────────

    def _parse_school_info(self, wb: openpyxl.Workbook) -> SchoolInfoRow:
        ws = _find_sheet(wb, "School Information", "School Info", "School")
        if ws is None:
            raise ValueError("Missing 'School Information' sheet in academic template")

        kv = _kv_sheet(ws)
        return SchoolInfoRow(
            school_name=kv.get("school_name", kv.get("name", "")),
            address=kv.get("complete_address", kv.get("address", "")),
            city=kv.get("city", ""),
            state=kv.get("state", ""),
            pin_code=str(kv.get("pin_code", kv.get("postal_code", kv.get("pin", "")))),
            phone=str(kv.get("phone", kv.get("phone_number", ""))) or None,
            email=kv.get("email_address", kv.get("email", "")),
            website=kv.get("website") or None,
            board=kv.get("affiliation_board", kv.get("board", None)),
            affiliation_number=str(kv.get("affiliation_number", kv.get("affiliation_no", ""))) or None,
            udise_code=str(kv.get("udise_code", "")) or None,
            principal_name=kv.get("principal_name", kv.get("principal", None)),
            principal_email=kv.get("principal_email", None),
            principal_phone=str(kv.get("principal_phone", "")) or None,
        )

    # ── Academic Year ───────────────────────────────────────────────────────

    def _parse_academic_year(self, wb: openpyxl.Workbook) -> AcademicYearRow:
        ws = _find_sheet(wb, "School Information", "School Info", "Academic Year")
        if ws is None:
            raise ValueError("Missing 'School Information' sheet for academic year")

        kv = _kv_sheet(ws)
        name = kv.get("academic_year", kv.get("academic_year_name", ""))
        start = kv.get("academic_year_start", kv.get("start_date", None))
        end = kv.get("academic_year_end", kv.get("end_date", None))

        if not name:
            name = f"{start.year}-{end.year}" if start and end else "Unknown"

        return AcademicYearRow(name=str(name), start_date=start, end_date=end, is_active=True)

    # ── Subjects ────────────────────────────────────────────────────────────

    def _parse_subjects(self, wb: openpyxl.Workbook) -> list[SubjectRow]:
        ws = _find_sheet(wb, "Subjects", "Subject List", "Subject")
        if ws is None:
            logger.warning("No 'Subjects' sheet found")
            return []

        headers = _header_row(ws)
        subjects: list[SubjectRow] = []

        for row in _rows(ws):
            name = _cell(row, headers, "Subject Name", "Name", "Subject")
            if not name:
                continue

            stype = _cell(row, headers, "Subject Type", "Type", "Category") or "Core"
            is_lang_raw = _cell(row, headers, "Is Language Subject", "Is Language", "Language")
            is_elect_raw = _cell(row, headers, "Is Elective", "Elective")
            is_comp_raw = _cell(row, headers, "Is Compulsory", "Compulsory")

            is_lang = _parse_bool(is_lang_raw)
            is_elect = _parse_bool(is_elect_raw)
            is_comp = _parse_bool(is_comp_raw) if is_comp_raw is not None else not is_elect

            lang_level = None
            name_lower = str(name).strip().lower()
            if is_lang or str(stype).strip().lower() == "language":
                if "english" in name_lower:
                    lang_level = 1
                elif "kannada" in name_lower:
                    lang_level = 2
                elif "hindi" in name_lower:
                    lang_level = 3

            subjects.append(SubjectRow(
                name=str(name).strip(), subject_type=str(stype).strip(),
                is_language=is_lang, is_elective=is_elect,
                is_compulsory=is_comp, language_level=lang_level,
            ))

        return subjects

    # ── Teachers ────────────────────────────────────────────────────────────

    def _parse_teachers(self, wb: openpyxl.Workbook) -> list[TeacherRow]:
        ws = _find_sheet(wb, "Teachers", "Staff", "Teacher List", "Staff List")
        if ws is None:
            logger.warning("No 'Teachers' sheet found")
            return []

        headers = _header_row(ws)
        teachers: list[TeacherRow] = []

        for row in _rows(ws):
            name = _cell(row, headers, "Teacher Name", "Name", "Staff Name", "Full Name")
            if not name:
                continue

            teachers.append(TeacherRow(
                name=str(name).strip(),
                mobile=_cell(row, headers, "Mobile", "Phone", "Contact", "Mobile Number", "Phone Number"),
                qualification=_to_str(_cell(row, headers, "Qualification", "Qualifications", "Degree")),
                specialization=_to_str(_cell(row, headers, "Specialization", "Subject Specialization")),
                subjects_taught=_to_str(_cell(row, headers, "Subjects Taught", "Subject", "Subjects")),
                join_date=_cell(row, headers, "Join Date", "Date of Joining", "Joining Date", "DOJ"),
                staff_type=_to_str(_cell(row, headers, "Type", "Staff Type", "Teaching/Non-Teaching")) or "Teaching",
                department=_to_str(_cell(row, headers, "Department", "Dept")),
            ))

        return teachers

    # ── Classes ─────────────────────────────────────────────────────────────

    def _parse_classes(self, wb: openpyxl.Workbook) -> list[ClassRow]:
        ws = _find_sheet(wb, "Classes & Sections", "Classes", "Class", "Sections")
        if ws is None:
            logger.warning("No 'Classes' sheet found")
            return []

        headers = _header_row(ws)
        classes: list[ClassRow] = []

        for row in _rows(ws):
            class_name = _cell(row, headers, "Class Name", "Class", "Grade", "Standard")
            if not class_name:
                continue

            section = _cell(row, headers, "Section", "Sec") or "A"
            teacher = _cell(row, headers, "Class Teacher Name", "Class Teacher", "Teacher")
            max_students = _cell(row, headers, "Maximum Students", "Max Students", "Capacity", "Strength")

            classes.append(ClassRow(
                class_name=str(class_name).strip(),
                section=str(section).strip().upper(),
                class_teacher_name=_to_str(teacher),
                max_students=int(max_students) if max_students else 40,
                room_number=_to_str(_cell(row, headers, "Room Number", "Room", "Room No")),
            ))

        return classes

    # ── Class Subjects ──────────────────────────────────────────────────────

    def _parse_class_subjects(self, wb: openpyxl.Workbook) -> list[ClassSubjectRow]:
        ws = _find_sheet(wb, "Class Subjects", "Class Subjects & Teachers", "Subject Allocation")
        if ws is None:
            logger.warning("No 'Class Subjects' sheet found")
            return []

        headers = _header_row(ws)
        result: list[ClassSubjectRow] = []

        from grade_map import parse_class_section

        for row in _rows(ws):
            class_raw = _cell(row, headers, "Class & Section", "Class", "Class Section")
            subject = _cell(row, headers, "Subject Name", "Subject")
            if not class_raw or not subject:
                continue

            teacher = _cell(row, headers, "Teacher Name", "Teacher", "Assigned Teacher")
            periods = _cell(row, headers, "Periods Per Week", "Periods", "Hours")

            class_part, section = parse_class_section(str(class_raw))

            result.append(ClassSubjectRow(
                class_name=class_part.strip(), section=section,
                subject_name=str(subject).strip(),
                teacher_name=_to_str(teacher),
                periods_per_week=int(periods) if periods else None,
            ))

        return result

    # ── Students ────────────────────────────────────────────────────────────

    def _parse_students(self, wb: openpyxl.Workbook) -> list[StudentRow]:
        ws = _find_sheet(wb, "Students", "Student List", "Student Data", "Student")
        if ws is None:
            logger.warning("No 'Students' sheet found")
            return []

        headers = _header_row(ws)
        students: list[StudentRow] = []

        for row in _rows(ws):
            name = _cell(row, headers, "Student Name", "Name", "Full Name", "Student")
            if not name:
                continue

            class_label = _cell(row, headers, "Class", "Grade", "Standard", "Std")
            section = _cell(row, headers, "Section", "Sec", "Division") or "A"

            students.append(StudentRow(
                admission_number=_to_str(_cell(row, headers, "Admission Number", "Admission No", "Adm No", "Adm. No.")),
                name=str(name).strip(),
                class_label=str(class_label).strip() if class_label else "1",
                section=str(section).strip().upper(),
                roll_number=_to_str(_cell(row, headers, "Roll Number", "Roll No", "Roll")),
                date_of_birth=_cell(row, headers, "Date of Birth", "DOB", "Birth Date"),
                gender=_to_str(_cell(row, headers, "Gender", "Sex")),
                date_of_admission=_cell(row, headers, "Date of Admission", "Admission Date", "DOA"),
                father_name=_to_str(_cell(row, headers, "Father Name", "Father's Name", "Father")),
                father_mobile=_cell(row, headers, "Father Mobile", "Father Phone", "Father Contact", "Parent Mobile", "Parent Phone"),
                mother_name=_to_str(_cell(row, headers, "Mother Name", "Mother's Name", "Mother")),
                mother_mobile=_cell(row, headers, "Mother Mobile", "Mother Phone", "Mother Contact"),
                address=_to_str(_cell(row, headers, "Address", "Residential Address")),
                email=_to_str(_cell(row, headers, "Email", "Email Address", "Student Email")),
                blood_group=_to_str(_cell(row, headers, "Blood Group")),
            ))

        return students

    # ── Exams ───────────────────────────────────────────────────────────────

    def _parse_exams(self, wb: openpyxl.Workbook) -> list[ExamRow]:
        ws = _find_sheet(wb, "Exams", "Exam Schedule", "Examination")
        if ws is None:
            logger.warning("No 'Exams' sheet found")
            return []

        headers = _header_row(ws)
        exams: list[ExamRow] = []

        for row in _rows(ws):
            name = _cell(row, headers, "Exam Name", "Name", "Examination Name")
            if not name:
                continue
            exams.append(ExamRow(
                exam_name=str(name).strip(),
                description=_to_str(_cell(row, headers, "Description", "Exam Description")),
                total_marks=_to_float(_cell(row, headers, "Total Marks", "Max Marks")),
                passing_marks=_to_float(_cell(row, headers, "Passing Marks", "Pass Marks")),
                start_date=_cell(row, headers, "Start Date"),
                end_date=_cell(row, headers, "End Date"),
            ))

        return exams

    # ── Holidays ────────────────────────────────────────────────────────────

    def _parse_holidays(self, wb: openpyxl.Workbook) -> list[HolidayRow]:
        ws = _find_sheet(wb, "School Holidays", "Holidays", "Events", "School Events")
        if ws is None:
            logger.warning("No 'Holidays' sheet found")
            return []

        headers = _header_row(ws)
        holidays: list[HolidayRow] = []

        for row in _rows(ws):
            title = _cell(row, headers, "Holiday Name", "Title", "Name", "Event Name")
            start = _cell(row, headers, "Start Date", "Date", "From Date")
            if not title or not start:
                continue
            holidays.append(HolidayRow(
                title=str(title).strip(), start_date=start,
                end_date=_cell(row, headers, "End Date", "To Date") or start,
                description=_to_str(_cell(row, headers, "Description", "Notes")),
            ))

        return holidays

    # ── Financial Settings ──────────────────────────────────────────────────

    def _parse_financial_settings(self, wb: openpyxl.Workbook) -> FinancialSettingsRow:
        ws = _find_sheet(wb, "Financial Settings", "Settings", "School Settings")
        if ws is None:
            ws = _find_sheet(wb, "School Information", "School Info")

        kv = _kv_sheet(ws) if ws else {}
        return FinancialSettingsRow(
            academic_year_start=kv.get("academic_year_start", kv.get("start_date")),
            academic_year_end=kv.get("academic_year_end", kv.get("end_date")),
            payment_term=str(kv.get("payment_term", kv.get("payment_frequency", "Quarterly"))),
            late_fee_enabled=_parse_bool(kv.get("late_fee_enabled", False)),
            gst_applicable=_parse_bool(kv.get("gst_applicable", False)),
        )

    # ── Fee Components ──────────────────────────────────────────────────────

    def _parse_fee_components(self, wb: openpyxl.Workbook) -> list[FeeComponentRow]:
        ws = _find_sheet(wb, "Fee Components", "Fee Structure", "Fees")
        if ws is None:
            logger.warning("No 'Fee Components' sheet found")
            return []

        headers = _header_row(ws)
        components: list[FeeComponentRow] = []

        for row in _rows(ws):
            name = _cell(row, headers, "Fee Component Name", "Component Name", "Name", "Fee Name")
            if not name:
                continue

            recurrence = _to_str(_cell(row, headers, "Recurrence Type", "Frequency", "Recurrence")) or "Annual"
            if recurrence.lower().startswith("anu"):
                recurrence = "Annual"

            components.append(FeeComponentRow(
                name=str(name).strip(),
                category=_to_str(_cell(row, headers, "Category", "Fee Category", "Type")),
                recurrence_type=recurrence,
                default_amount=_to_float(_cell(row, headers, "Default Amount", "Amount", "Fee Amount")) or 0.0,
                is_refundable=_parse_bool(_cell(row, headers, "Refundable", "Is Refundable", "Refundable?")),
                description=_to_str(_cell(row, headers, "Description", "Notes")),
            ))

        return components

    # ── Discounts ───────────────────────────────────────────────────────────

    def _parse_discounts(self, wb: openpyxl.Workbook) -> list[DiscountRow]:
        ws = _find_sheet(wb, "Student Discounts", "Discounts", "Discount")
        if ws is None:
            logger.warning("No 'Discounts' sheet found")
            return []

        headers = _header_row(ws)
        discounts: list[DiscountRow] = []

        for row in _rows(ws):
            student_name = _cell(row, headers, "Student Name", "Name", "Student")
            if not student_name:
                continue

            dtype = _to_str(_cell(row, headers, "Discount Type", "Type")) or "FLAT"
            amount = _to_float(_cell(row, headers, "Amount", "Discount Amount", "Value")) or 0.0
            applicable = _to_str(_cell(row, headers, "Applicable Components", "Components", "Applied To")) or "ALL"

            discounts.append(DiscountRow(
                student_name=str(student_name).strip(),
                admission_number=_to_str(_cell(row, headers, "Admission Number", "Admission No")),
                discount_type=dtype.upper(), amount=amount,
                applicable_components=applicable,
            ))

        return discounts
