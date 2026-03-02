"""
Student Reporting Service — Read-Only Analytical Queries

Handles:
- Class strength report (per-class student counts)
- Gender ratio report (per-class and school-wide)
- Document compliance report (missing required documents)
- Medical alert report (students with medical conditions)
- Academic status distribution
- Admission trends (monthly/yearly counts)
- School dashboard KPIs

All methods are read-only: no commits or rollbacks needed.
"""

from __future__ import annotations

import logging
from collections import defaultdict
from typing import TYPE_CHECKING, Any

from app.modules.student_management.repositories import (
    StudentDocumentRepository,
    StudentMeasurementRepository,
    StudentRepository,
)

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger(__name__)

# Required documents for Indian school compliance
_REQUIRED_DOCUMENT_TYPES: frozenset[str] = frozenset({
    "aadhaar",
    "birth_certificate",
    "photo",
})


class StudentReportingService:
    """
    Read-only analytical and reporting queries.

    All methods are safe (no mutations). They aggregate data from
    multiple repositories and return structured report dicts suitable
    for dashboard tiles, CSV export, or PDF generation.
    """

    __slots__ = ("session", "student_repo", "doc_repo", "measurement_repo")

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.student_repo = StudentRepository(session)
        self.doc_repo = StudentDocumentRepository(session)
        self.measurement_repo = StudentMeasurementRepository(session)

    # ==================================================================
    # 1. Class Strength Report
    # ==================================================================

    async def class_strength_report(
        self,
        current_user: dict[str, Any],
    ) -> dict[str, Any]:
        """
        Per-class active student counts across the school.

        Used by the principal's dashboard and timetable planning.

        Returns:
            Report dict:
            - ``school_id``: int
            - ``total_active``: int
            - ``classes``: list of ``{class_id, student_count}``
        """
        school_id: int = current_user["school_id"]

        per_class = await self.student_repo.count_students_per_class(
            school_id, is_active=True,
        )
        total_active = await self.student_repo.count_active(school_id)

        return {
            "school_id": school_id,
            "total_active": total_active,
            "classes": [
                {
                    "class_id": row.current_class_id,
                    "student_count": row.student_count,
                }
                for row in per_class
            ],
        }

    # ==================================================================
    # 2. Gender Ratio Report
    # ==================================================================

    async def gender_ratio_report(
        self,
        current_user: dict[str, Any],
        *,
        class_id: int | None = None,
    ) -> dict[str, Any]:
        """
        Gender distribution across the school or within a specific class.

        Gender data lives in the ``profiles`` table, so this method uses
        ``list_with_profile`` which joins students with profiles.

        Args:
            current_user: Authenticated user context from JWT.
            class_id: Optional class filter.

        Returns:
            Report dict:
            - ``school_id``: int
            - ``total_students``: int
            - ``gender_counts``: dict[str, int]
            - ``gender_percentages``: dict[str, float]
            - ``class_id``: int | None
        """
        school_id: int = current_user["school_id"]

        # Fetch all students (bounded by school enrollment, typically < 5000)
        rows = await self.student_repo.list_with_profile(
            school_id,
            limit=10000,
            offset=0,
            class_id=class_id,
            is_active=True,
        )

        gender_counts: dict[str, int] = defaultdict(int)
        for row in rows:
            gender = row.gender or "unspecified"
            gender_counts[gender] += 1

        total = len(rows)
        gender_percentages: dict[str, float] = {}
        if total > 0:
            gender_percentages = {
                g: round((count / total) * 100, 2)
                for g, count in gender_counts.items()
            }

        return {
            "school_id": school_id,
            "total_students": total,
            "gender_counts": dict(gender_counts),
            "gender_percentages": gender_percentages,
            "class_id": class_id,
        }

    # ==================================================================
    # 3. Document Compliance Report
    # ==================================================================

    async def document_compliance_report(
        self,
        current_user: dict[str, Any],
        *,
        class_id: int | None = None,
        required_types: frozenset[str] | None = None,
    ) -> dict[str, Any]:
        """
        Identify students who are missing required documents.

        Used for compliance dashboards and regulatory reporting.

        Args:
            current_user: Authenticated user context from JWT.
            class_id: Optional class filter.
            required_types: Override default required document types.

        Returns:
            Report dict:
            - ``school_id``: int
            - ``total_students``: int
            - ``compliant_count``: int
            - ``non_compliant_count``: int
            - ``compliance_percentage``: float
            - ``non_compliant_students``: list of detail dicts
        """
        school_id: int = current_user["school_id"]

        if required_types is None:
            required_types = _REQUIRED_DOCUMENT_TYPES

        rows = await self.student_repo.list_with_profile(
            school_id,
            limit=10000,
            offset=0,
            class_id=class_id,
            is_active=True,
        )

        total = len(rows)
        non_compliant: list[dict[str, Any]] = []
        compliant_count = 0

        for row in rows:
            type_counts = await self.doc_repo.count_by_document_type(
                row.student_id, school_id,
            )
            uploaded = set(type_counts.keys())
            missing = required_types - uploaded

            if not missing:
                compliant_count += 1
            else:
                non_compliant.append({
                    "student_id": row.student_id,
                    "admission_number": row.admission_number,
                    "first_name": row.first_name,
                    "last_name": row.last_name,
                    "current_class_id": row.current_class_id,
                    "missing_types": sorted(missing),
                    "uploaded_types": sorted(uploaded),
                })

        non_compliant_count = total - compliant_count
        compliance_pct = (
            round((compliant_count / total) * 100, 2) if total > 0 else 0.0
        )

        return {
            "school_id": school_id,
            "total_students": total,
            "compliant_count": compliant_count,
            "non_compliant_count": non_compliant_count,
            "compliance_percentage": compliance_pct,
            "required_types": sorted(required_types),
            "non_compliant_students": non_compliant,
            "class_id": class_id,
        }

    # ==================================================================
    # 4. Medical Alert Report
    # ==================================================================

    async def medical_alert_report(
        self,
        current_user: dict[str, Any],
        *,
        class_id: int | None = None,
    ) -> dict[str, Any]:
        """
        List students with medical conditions, allergies, or special needs.

        Critical for school safety: sports day planning, canteen menu,
        field trips, emergency preparedness.

        Args:
            current_user: Authenticated user context from JWT.
            class_id: Optional class filter.

        Returns:
            Report dict:
            - ``total_students``: int
            - ``students_with_medical_info``: int
            - ``alerts``: list of detail dicts
        """
        school_id: int = current_user["school_id"]

        rows = await self.student_repo.list_with_profile(
            school_id,
            limit=10000,
            offset=0,
            class_id=class_id,
            is_active=True,
        )

        student_ids = [row.student_id for row in rows]

        # Medical fields are on the Student model — fetch full records
        alerts: list[dict[str, Any]] = []
        for sid in student_ids:
            student = await self.student_repo.get(sid, school_id=school_id)
            if student is None:
                continue

            has_medical_info = any([
                student.blood_group,
                student.allergies,
                student.medical_conditions,
                student.special_needs,
            ])
            if not has_medical_info:
                continue

            # Get profile name for the report
            profile_row = await self.student_repo.get_with_profile(
                sid, school_id,
            )
            first_name = profile_row.first_name if profile_row else "Unknown"
            last_name = profile_row.last_name if profile_row else ""

            alerts.append({
                "student_id": sid,
                "admission_number": student.admission_number,
                "first_name": first_name,
                "last_name": last_name,
                "current_class_id": student.current_class_id,
                "blood_group": student.blood_group,
                "allergies": student.allergies,
                "medical_conditions": student.medical_conditions,
                "special_needs": student.special_needs,
            })

        return {
            "school_id": school_id,
            "total_students": len(student_ids),
            "students_with_medical_info": len(alerts),
            "alerts": alerts,
            "class_id": class_id,
        }

    # ==================================================================
    # 5. Academic Status Distribution
    # ==================================================================

    async def academic_status_distribution(
        self,
        current_user: dict[str, Any],
    ) -> dict[str, Any]:
        """
        Distribution of academic statuses across the school.

        Shows how many students are active, inactive, transferred,
        graduated, expelled, suspended, or on leave.

        Returns:
            Report dict:
            - ``school_id``: int
            - ``total_students``: int
            - ``status_counts``: dict[str, int]
            - ``status_percentages``: dict[str, float]
        """
        school_id: int = current_user["school_id"]

        statuses = ["active", "inactive", "graduated", "transferred", "expelled", "suspended", "on_leave"]
        status_counts: dict[str, int] = {}

        for status in statuses:
            # search_students returns (rows, total_count) — we only need the count
            # For terminal statuses, students may have is_active=False
            is_active_filter = status == "active"
            _, total = await self.student_repo.search_students(
                school_id=school_id,
                academic_status=status,
                is_active=is_active_filter,
                limit=1,
                offset=0,
            )
            status_counts[status] = total

        total_all = sum(status_counts.values())
        status_percentages: dict[str, float] = {}
        if total_all > 0:
            status_percentages = {
                s: round((c / total_all) * 100, 2)
                for s, c in status_counts.items()
            }

        return {
            "school_id": school_id,
            "total_students": total_all,
            "status_counts": status_counts,
            "status_percentages": status_percentages,
        }

    # ==================================================================
    # 6. Admission Trends
    # ==================================================================

    async def admission_trends(
        self,
        current_user: dict[str, Any],
        *,
        year: int | None = None,
    ) -> dict[str, Any]:
        """
        Monthly admission counts for trend analysis.

        Groups students by enrollment_date month. Defaults to all-time
        data unless ``year`` is specified.

        Args:
            current_user: Authenticated user context from JWT.
            year: Optional year filter.

        Returns:
            Report dict:
            - ``school_id``: int
            - ``year``: int | None
            - ``total_admissions``: int
            - ``monthly_counts``: list of {month, count}
        """
        school_id: int = current_user["school_id"]

        # Fetch all students to aggregate enrollment dates
        rows = await self.student_repo.list_with_profile(
            school_id,
            limit=10000,
            offset=0,
            is_active=True,
        )

        # Also include inactive students for full trend picture
        inactive_rows = await self.student_repo.list_with_profile(
            school_id,
            limit=10000,
            offset=0,
            is_active=False,
        )
        all_rows = list(rows) + list(inactive_rows)

        monthly: dict[str, int] = defaultdict(int)
        filtered_count = 0

        for row in all_rows:
            if row.enrollment_date is None:
                continue
            enrollment_year = row.enrollment_date.year
            enrollment_month = row.enrollment_date.month

            if year is not None and enrollment_year != year:
                continue

            filtered_count += 1
            key = f"{enrollment_year}-{enrollment_month:02d}"
            monthly[key] += 1

        sorted_months = sorted(monthly.items())

        return {
            "school_id": school_id,
            "year": year,
            "total_admissions": filtered_count,
            "monthly_counts": [
                {"month": m, "count": c} for m, c in sorted_months
            ],
        }

    # ==================================================================
    # 7. School Dashboard KPIs
    # ==================================================================

    async def dashboard_kpis(
        self,
        current_user: dict[str, Any],
    ) -> dict[str, Any]:
        """
        Aggregated KPIs for the school-level dashboard tile.

        Returns a single dict with key metrics. Designed for the
        principal's home screen.

        Returns:
            KPI dict:
            - ``total_active``: active students
            - ``class_count``: number of classes with students
            - ``avg_class_strength``: average students per class
            - ``pending_documents``: unverified documents count
        """
        school_id: int = current_user["school_id"]

        total_active = await self.student_repo.count_active(school_id)

        per_class = await self.student_repo.count_students_per_class(
            school_id, is_active=True,
        )
        class_count = len(per_class)
        avg_strength = (
            round(total_active / class_count, 1) if class_count > 0 else 0.0
        )

        pending_count = len(
            await self.doc_repo.list_unverified_documents(
                school_id, limit=10000,
            ),
        )

        return {
            "school_id": school_id,
            "total_active": total_active,
            "class_count": class_count,
            "avg_class_strength": avg_strength,
            "pending_documents": pending_count,
        }
