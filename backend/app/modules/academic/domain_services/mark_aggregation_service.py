"""
MarkAggregationService — Domain Service (Pure Computation)

A stateless, read-only service containing zero database writes.
Receives already-fetched data and applies mathematical rules for:
  - Per-component and per-subject mark aggregation
  - Weighted annual score computation (cross-exam aggregation)
  - CGPA computation (best-of-5 for CBSE Class 9-10)

Classification: **Read-only service** (NEVER commits).
This service is deterministic: same input → same output.
"""

from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
from typing import Any

from app.core.logging import get_logger

logger = get_logger(__name__)

# Precision constant for all percentage calculations
_TWO_PLACES = Decimal("0.01")
_DEFAULT_AGG = "SUM"
_VALID_AGG = frozenset({"SUM", "WEIGHTED", "BEST_OF", "AVERAGE"})


class MarkAggregationService:
    """Pure computation service for mark aggregation and scoring."""

    # ------------------------------------------------------------------
    # 1. Aggregate marks for a single subject (one exam)
    # ------------------------------------------------------------------

    @staticmethod
    def aggregate_subject_marks(
        marks: list[Any],
        components: list[Any] | None = None,
        total_max_marks: Decimal | None = None,
    ) -> dict[str, Any]:
        """
        Aggregate marks for a single subject in a single exam.

        Handles both:
          - Simple case: no components, single mark row
          - Component case: multiple mark rows with component IDs

        Args:
            marks: ORM Mark objects (or dicts with marks_obtained,
                   max_marks, component_id).
            components: SubjectExamComponent objects/responses (optional).
            total_max_marks: Override total max marks (optional).

        Returns:
            {
                "component_breakdown": [...],
                "total_obtained": Decimal,
                "total_max": Decimal,
                "percentage": Decimal,
                "is_complete": bool,
            }
        """
        if not marks:
            return {
                "component_breakdown": [],
                "total_obtained": Decimal("0"),
                "total_max": total_max_marks or Decimal("0"),
                "percentage": Decimal("0"),
                "is_complete": False,
            }

        # Build a component lookup if components are provided
        comp_map: dict[int | None, Any] = {}
        if components:
            for c in components:
                comp_id = (
                    c.get("id")
                    if isinstance(c, dict)
                    else getattr(c, "id", None)
                )
                comp_map[comp_id] = c

        # Group marks by component_id
        by_component: dict[int | None, list[Any]] = {}
        for m in marks:
            cid = getattr(m, "component_id", None)
            by_component.setdefault(cid, []).append(m)

        component_breakdown: list[dict[str, Any]] = []
        total_obtained = Decimal("0")
        total_max = Decimal("0")

        missing_mandatory = False
        if components:
            for c in components:
                cid = getattr(c, "id", None)
                if isinstance(c, dict):
                    cid = c.get("id")
                is_man = (
                    getattr(c, "is_mandatory", True)
                    if not isinstance(c, dict)
                    else c.get("is_mandatory", True)
                )
                if not is_man or cid is None:
                    continue
                rows = by_component.get(cid, [])
                if not rows or all(
                    getattr(m, "marks_obtained", None) is None for m in rows
                ):
                    missing_mandatory = True
                    break

        for comp_id, comp_marks in by_component.items():
            # Sum marks for this component
            obtained = Decimal("0")
            max_m = Decimal("0")

            for mk in comp_marks:
                mk_obtained = getattr(mk, "marks_obtained", None)
                mk_max = getattr(mk, "max_marks", None)
                if mk_obtained is not None:
                    obtained += Decimal(str(mk_obtained))
                if mk_max is not None:
                    max_m += Decimal(str(mk_max))

            # Resolve component name
            comp_name = "Total"
            if comp_id is not None and comp_id in comp_map:
                comp_obj = comp_map[comp_id]
                comp_name = (
                    getattr(comp_obj, "component_name", None)
                    or comp_obj.get("component_name", "Unknown")
                    if isinstance(comp_obj, dict)
                    else comp_obj.component_name
                )

            component_breakdown.append({
                "component_id": comp_id,
                "component_name": comp_name,
                "obtained": obtained,
                "max_marks": max_m,
            })
            total_obtained += obtained
            total_max += max_m

        # Use override if provided
        if total_max_marks is not None and total_max_marks > 0:
            total_max = total_max_marks

        # Calculate percentage
        percentage = Decimal("0")
        if total_max > 0:
            percentage = (total_obtained / total_max * 100).quantize(
                _TWO_PLACES, rounding=ROUND_HALF_UP,
            )

        if components:
            is_complete = (not missing_mandatory) and any(
                getattr(m, "marks_obtained", None) is not None for m in marks
            )
        else:
            is_complete = any(
                getattr(m, "marks_obtained", None) is not None for m in marks
            )

        return {
            "component_breakdown": component_breakdown,
            "total_obtained": total_obtained,
            "total_max": total_max,
            "percentage": percentage,
            "is_complete": is_complete,
        }

    # ------------------------------------------------------------------
    # 2. Compute weighted annual score (cross-exam aggregation)
    # ------------------------------------------------------------------

    @staticmethod
    def compute_weighted_annual_score(
        exam_type_results: list[dict[str, Any]],
    ) -> dict[str, Any]:
        """
        Compute the weighted annual percentage from per-exam-type results.

        Args:
            exam_type_results: List of dicts, each containing:
                - "exam_type_code": str
                - "exam_type_name": str
                - "weightage": Decimal (e.g. 10, 30, 40)
                - "percentage": Decimal (student's pct in that exam type)
                - "has_marks": bool

        Returns:
            {
                "annual_percentage": Decimal,
                "breakdown": [...],
                "is_complete": bool,
            }
        """
        breakdown: list[dict[str, Any]] = []
        weighted_sum = Decimal("0")
        all_complete = True

        for etr in exam_type_results:
            raw_agg = etr.get("aggregation_strategy")
            if raw_agg is not None and str(raw_agg).upper() not in _VALID_AGG:
                logger.warning(
                    "Unknown aggregation_strategy=%s — using %s",
                    raw_agg,
                    _DEFAULT_AGG,
                )
            weightage = etr.get("weightage")
            pct = etr.get("percentage", Decimal("0"))
            has_marks = etr.get("has_marks", False)

            if not has_marks:
                all_complete = False

            contribution = Decimal("0")
            if weightage is not None and weightage > 0 and has_marks:
                contribution = (pct * Decimal(str(weightage)) / 100).quantize(
                    _TWO_PLACES, rounding=ROUND_HALF_UP,
                )

            weighted_sum += contribution

            breakdown.append({
                "exam_type_code": etr.get("exam_type_code", ""),
                "exam_type_name": etr.get("exam_type_name", ""),
                "student_percentage": pct,
                "weightage": weightage,
                "weighted_contribution": contribution,
                "has_marks": has_marks,
            })

        annual_pct = weighted_sum.quantize(_TWO_PLACES, rounding=ROUND_HALF_UP)

        return {
            "annual_percentage": annual_pct,
            "breakdown": breakdown,
            "is_complete": all_complete,
        }

    # ------------------------------------------------------------------
    # 3. Compute CGPA (CBSE Class 9-10: best 5 of N subjects)
    # ------------------------------------------------------------------

    @staticmethod
    def compute_cgpa(
        subject_results: list[dict[str, Any]],
        grading_scale_defs: list[Any],
        *,
        best_of: int = 5,
    ) -> dict[str, Any]:
        """
        Compute CGPA from subject annual percentages.

        For each subject, resolves grade point from grading scale.
        Takes the best N grade points (default 5 per CBSE standard).

        Args:
            subject_results: List of dicts with "subject_id", "subject_name",
                             "annual_percentage".
            grading_scale_defs: GradeDefinition objects, sorted by
                                min_percentage DESC.
            best_of: How many top subjects to average (CBSE = 5).

        Returns:
            {
                "cgpa": Decimal,
                "subjects_used": [...],
                "all_subjects": [...],
            }
        """
        # Resolve grade points for each subject
        all_subjects: list[dict[str, Any]] = []
        for sr in subject_results:
            pct = Decimal(str(sr.get("annual_percentage", 0)))
            grade_point = Decimal("0")
            grade_name = ""

            for gd in grading_scale_defs:
                gd_min = Decimal(str(getattr(gd, "min_percentage", 0)))
                gd_max = Decimal(str(getattr(gd, "max_percentage", 100)))
                if gd_min <= pct <= gd_max:
                    grade_point = Decimal(str(getattr(gd, "grade_point", 0)))
                    grade_name = getattr(gd, "grade_name", "")
                    break

            all_subjects.append({
                "subject_id": sr.get("subject_id"),
                "subject_name": sr.get("subject_name", ""),
                "annual_percentage": pct,
                "grade_point": grade_point,
                "grade_name": grade_name,
            })

        # Sort by grade point descending, take best N
        sorted_subjects = sorted(
            all_subjects,
            key=lambda x: x["grade_point"],
            reverse=True,
        )
        subjects_used = sorted_subjects[:best_of]

        # Compute average
        if subjects_used:
            total_gp = sum(s["grade_point"] for s in subjects_used)
            cgpa = (total_gp / len(subjects_used)).quantize(
                Decimal("0.1"), rounding=ROUND_HALF_UP,
            )
        else:
            cgpa = Decimal("0")

        return {
            "cgpa": cgpa,
            "subjects_used": subjects_used,
            "all_subjects": all_subjects,
        }

    # ------------------------------------------------------------------
    # 4. Resolve grade from percentage
    # ------------------------------------------------------------------

    @staticmethod
    def resolve_grade(
        percentage: Decimal,
        grading_scale_defs: list[Any],
    ) -> dict[str, Any] | None:
        """
        Resolve grade name and grade point from a percentage.

        Returns None if no matching grade definition found.
        """
        pct = Decimal(str(percentage))
        for gd in grading_scale_defs:
            gd_min = Decimal(str(getattr(gd, "min_percentage", 0)))
            gd_max = Decimal(str(getattr(gd, "max_percentage", 100)))
            if gd_min <= pct <= gd_max:
                return {
                    "grade_name": getattr(gd, "grade_name", ""),
                    "grade_point": Decimal(str(getattr(gd, "grade_point", 0))),
                    "grade_id": getattr(gd, "id", None),
                }
        return None
