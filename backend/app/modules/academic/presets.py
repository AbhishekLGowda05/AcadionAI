"""
Academic Module — Assessment Presets (Pure Data Constants)

This module contains ONLY static data definitions:
  - Assessment plan presets (exam calendars)
  - Subject component presets (marks breakdowns)
  - Class group configuration presets (grade-group evaluation modes)

Rules:
  - NO service logic.
  - NO database access.
  - NO model/session imports.
  - This is versioned configuration maintained by the dev team.
  - When a preset is "applied", it creates real DB rows.
    The preset itself is never stored in the database.
"""

from __future__ import annotations

from decimal import Decimal


# ======================================================================
# 1. ASSESSMENT PLAN PRESETS (Exam Calendars)
# ======================================================================

ASSESSMENT_PLAN_PRESETS: dict[str, dict] = {
    "CBSE_CCE": {
        "name": "CBSE CCE (FA/SA) Pattern",
        "description": (
            "Continuous and Comprehensive Evaluation: "
            "FA1 + FA2 + SA1 (Term 1) + FA3 + FA4 + SA2 (Term 2). "
            "Suitable for Classes 1–10."
        ),
        "suitable_for": "Classes 1-10",
        "aggregation_enabled": True,
        "exam_types": [
            {
                "type_name": "Formative Assessment 1",
                "code": "FA1",
                "term_number": 1,
                "sequence_order": 1,
                "assessment_category": "formative",
                "weightage": Decimal("10"),
                "description": "First formative assessment of Term 1",
            },
            {
                "type_name": "Formative Assessment 2",
                "code": "FA2",
                "term_number": 1,
                "sequence_order": 2,
                "assessment_category": "formative",
                "weightage": Decimal("10"),
                "description": "Second formative assessment of Term 1",
            },
            {
                "type_name": "Summative Assessment 1",
                "code": "SA1",
                "term_number": 1,
                "sequence_order": 3,
                "assessment_category": "summative",
                "weightage": Decimal("30"),
                "description": "Term 1 summative examination (Half-Yearly)",
            },
            {
                "type_name": "Formative Assessment 3",
                "code": "FA3",
                "term_number": 2,
                "sequence_order": 4,
                "assessment_category": "formative",
                "weightage": Decimal("10"),
                "description": "First formative assessment of Term 2",
            },
            {
                "type_name": "Formative Assessment 4",
                "code": "FA4",
                "term_number": 2,
                "sequence_order": 5,
                "assessment_category": "formative",
                "weightage": Decimal("10"),
                "description": "Second formative assessment of Term 2",
            },
            {
                "type_name": "Summative Assessment 2",
                "code": "SA2",
                "term_number": 2,
                "sequence_order": 6,
                "assessment_category": "summative",
                "weightage": Decimal("30"),
                "description": "Term 2 summative examination (Annual)",
            },
        ],
    },
    "CBSE_TWO_TERM": {
        "name": "CBSE Two-Term Pattern",
        "description": (
            "Periodic Test + Half-Yearly (Term 1) + Periodic Test + Annual Exam (Term 2). "
            "Suitable for Classes 6–12."
        ),
        "suitable_for": "Classes 6-12",
        "aggregation_enabled": True,
        "exam_types": [
            {
                "type_name": "Periodic Test 1",
                "code": "PT1",
                "term_number": 1,
                "sequence_order": 1,
                "assessment_category": "formative",
                "weightage": Decimal("10"),
                "description": "Term 1 periodic test",
            },
            {
                "type_name": "Half-Yearly Examination",
                "code": "HY",
                "term_number": 1,
                "sequence_order": 2,
                "assessment_category": "summative",
                "weightage": Decimal("40"),
                "description": "Term 1 half-yearly examination",
            },
            {
                "type_name": "Periodic Test 2",
                "code": "PT2",
                "term_number": 2,
                "sequence_order": 3,
                "assessment_category": "formative",
                "weightage": Decimal("10"),
                "description": "Term 2 periodic test",
            },
            {
                "type_name": "Annual Examination",
                "code": "AE",
                "term_number": 2,
                "sequence_order": 4,
                "assessment_category": "summative",
                "weightage": Decimal("40"),
                "description": "Term 2 annual examination",
            },
        ],
    },
    "CBSE_SECONDARY_IA": {
        "name": "CBSE Secondary IA + Board Pattern",
        "description": (
            "Internal Assessment (20%) + Board Exam (80%). "
            "Suitable for Classes 9–12 board subjects."
        ),
        "suitable_for": "Classes 9-12",
        "aggregation_enabled": True,
        "exam_types": [
            {
                "type_name": "Internal Assessment",
                "code": "IA",
                "term_number": None,
                "sequence_order": 1,
                "assessment_category": "formative",
                "weightage": Decimal("20"),
                "description": "Internal assessment component (periodic tests, notebooks, subject enrichment)",
            },
            {
                "type_name": "Board Examination",
                "code": "BOARD",
                "term_number": None,
                "sequence_order": 2,
                "assessment_category": "summative",
                "weightage": Decimal("80"),
                "description": "CBSE Board examination or pre-board",
            },
        ],
    },
    "INDEPENDENT_SA": {
        "name": "Independent SA1/SA2 (No Aggregation)",
        "description": (
            "SA1 and SA2 as standalone exams with no cross-exam aggregation. "
            "Common for Class 1–5 schools that don't do weighted annual totals."
        ),
        "suitable_for": "Classes 1-5",
        "aggregation_enabled": False,
        "exam_types": [
            {
                "type_name": "Summative Assessment 1",
                "code": "SA1",
                "term_number": 1,
                "sequence_order": 1,
                "assessment_category": "summative",
                "weightage": None,
                "description": "Term 1 standalone examination",
            },
            {
                "type_name": "Summative Assessment 2",
                "code": "SA2",
                "term_number": 2,
                "sequence_order": 2,
                "assessment_category": "summative",
                "weightage": None,
                "description": "Term 2 standalone examination",
            },
        ],
    },
}


# ======================================================================
# 2. SUBJECT COMPONENT PRESETS (Marks Breakdowns)
# ======================================================================

SUBJECT_COMPONENT_PRESETS: dict[str, dict] = {
    "SIMPLE_100": {
        "name": "Simple 100 Marks",
        "description": "Single total with no component breakdown",
        "components": [
            {
                "component_name": "Total",
                "component_type": "theory",
                "max_marks": Decimal("100"),
                "min_passing_marks": Decimal("33"),
                "weightage": None,
                "calculation_type": "SUM",
                "display_order": 0,
                "is_external_examiner": False,
                "is_mandatory": True,
            },
        ],
    },
    "THEORY_80_INTERNAL_20": {
        "name": "Theory 80 + Internal 20",
        "description": "Standard CBSE pattern: Theory paper plus internal assessment",
        "components": [
            {
                "component_name": "Theory",
                "component_type": "theory",
                "max_marks": Decimal("80"),
                "min_passing_marks": Decimal("26"),
                "weightage": Decimal("80"),
                "calculation_type": "WEIGHTED",
                "display_order": 0,
                "is_external_examiner": False,
                "is_mandatory": True,
            },
            {
                "component_name": "Internal Assessment",
                "component_type": "internal",
                "max_marks": Decimal("20"),
                "min_passing_marks": None,
                "weightage": Decimal("20"),
                "calculation_type": "WEIGHTED",
                "display_order": 1,
                "is_external_examiner": False,
                "is_mandatory": True,
            },
        ],
    },
    "THEORY_70_PRACTICAL_30_INTERNAL": {
        "name": "Theory 70 + Practical 30 (Internal Examiner)",
        "description": "Science/Computer subjects with internal practical examiner",
        "components": [
            {
                "component_name": "Theory",
                "component_type": "theory",
                "max_marks": Decimal("70"),
                "min_passing_marks": Decimal("23"),
                "weightage": Decimal("70"),
                "calculation_type": "WEIGHTED",
                "display_order": 0,
                "is_external_examiner": False,
                "is_mandatory": True,
            },
            {
                "component_name": "Practical",
                "component_type": "practical",
                "max_marks": Decimal("30"),
                "min_passing_marks": Decimal("10"),
                "weightage": Decimal("30"),
                "calculation_type": "WEIGHTED",
                "display_order": 1,
                "is_external_examiner": False,
                "is_mandatory": True,
            },
        ],
    },
    "THEORY_70_PRACTICAL_30_EXTERNAL": {
        "name": "Theory 70 + Practical 30 (External Examiner)",
        "description": "Class 12 CBSE board subjects with external practical examiner",
        "components": [
            {
                "component_name": "Theory",
                "component_type": "theory",
                "max_marks": Decimal("70"),
                "min_passing_marks": Decimal("23"),
                "weightage": Decimal("70"),
                "calculation_type": "WEIGHTED",
                "display_order": 0,
                "is_external_examiner": False,
                "is_mandatory": True,
            },
            {
                "component_name": "Practical",
                "component_type": "practical",
                "max_marks": Decimal("30"),
                "min_passing_marks": Decimal("10"),
                "weightage": Decimal("30"),
                "calculation_type": "WEIGHTED",
                "display_order": 1,
                "is_external_examiner": True,
                "is_mandatory": True,
            },
        ],
    },
    "WRITTEN_80_ORAL_20": {
        "name": "Written 80 + Oral 20",
        "description": "Languages pattern: Written paper plus oral/viva",
        "components": [
            {
                "component_name": "Written",
                "component_type": "theory",
                "max_marks": Decimal("80"),
                "min_passing_marks": Decimal("26"),
                "weightage": Decimal("80"),
                "calculation_type": "WEIGHTED",
                "display_order": 0,
                "is_external_examiner": False,
                "is_mandatory": True,
            },
            {
                "component_name": "Oral/Viva",
                "component_type": "oral",
                "max_marks": Decimal("20"),
                "min_passing_marks": None,
                "weightage": Decimal("20"),
                "calculation_type": "WEIGHTED",
                "display_order": 1,
                "is_external_examiner": False,
                "is_mandatory": True,
            },
        ],
    },
    "THEORY_80_PROJECT_20": {
        "name": "Theory 80 + Project 20",
        "description": "Subjects with project-based internal component",
        "components": [
            {
                "component_name": "Theory",
                "component_type": "theory",
                "max_marks": Decimal("80"),
                "min_passing_marks": Decimal("26"),
                "weightage": Decimal("80"),
                "calculation_type": "WEIGHTED",
                "display_order": 0,
                "is_external_examiner": False,
                "is_mandatory": True,
            },
            {
                "component_name": "Project",
                "component_type": "project",
                "max_marks": Decimal("20"),
                "min_passing_marks": None,
                "weightage": Decimal("20"),
                "calculation_type": "WEIGHTED",
                "display_order": 1,
                "is_external_examiner": False,
                "is_mandatory": True,
            },
        ],
    },
}


# ======================================================================
# 3. CLASS GROUP CONFIGURATION PRESETS
# ======================================================================

CLASS_GROUP_CONFIG_PRESETS: dict[str, dict] = {
    "CBSE_STANDARD": {
        "name": "CBSE Standard Grade Groups",
        "description": (
            "Standard CBSE grouping: Pre-Primary → Rubric, "
            "Primary → Grades, Middle → Marks+Grades, "
            "Secondary → Grade Points, Senior Secondary → Marks"
        ),
        "groups": [
            {
                "grade_level_min": -2,
                "grade_level_max": 0,
                "group_label": "Pre-Primary (Nursery–UKG)",
                "grading_mode": "RUBRIC",
                "aggregation_strategy": "SUM",
                "show_marks_to_parent": False,
                "show_rank": False,
                "show_grade_point": False,
                "show_percentile": False,
                "include_co_scholastic": False,
                "allow_manual_override": False,
                "independent_exams": True,
                "priority": 0,
            },
            {
                "grade_level_min": 1,
                "grade_level_max": 2,
                "group_label": "Early Primary (Class 1–2)",
                "grading_mode": "GRADES",
                "aggregation_strategy": "SUM",
                "show_marks_to_parent": False,
                "show_rank": False,
                "show_grade_point": False,
                "show_percentile": False,
                "include_co_scholastic": True,
                "allow_manual_override": False,
                "independent_exams": True,
                "priority": 0,
            },
            {
                "grade_level_min": 3,
                "grade_level_max": 5,
                "group_label": "Primary (Class 3–5)",
                "grading_mode": "HYBRID",
                "aggregation_strategy": "SUM",
                "show_marks_to_parent": True,
                "show_rank": False,
                "show_grade_point": False,
                "show_percentile": False,
                "include_co_scholastic": True,
                "allow_manual_override": False,
                "independent_exams": True,
                "priority": 0,
            },
            {
                "grade_level_min": 6,
                "grade_level_max": 8,
                "group_label": "Middle School (Class 6–8)",
                "grading_mode": "HYBRID",
                "aggregation_strategy": "WEIGHTED",
                "show_marks_to_parent": True,
                "show_rank": True,
                "show_grade_point": False,
                "show_percentile": False,
                "include_co_scholastic": True,
                "allow_manual_override": False,
                "independent_exams": False,
                "priority": 0,
            },
            {
                "grade_level_min": 9,
                "grade_level_max": 10,
                "group_label": "Secondary (Class 9–10)",
                "grading_mode": "GRADE_POINTS",
                "aggregation_strategy": "WEIGHTED",
                "show_marks_to_parent": True,
                "show_rank": True,
                "show_grade_point": True,
                "show_percentile": False,
                "include_co_scholastic": True,
                "allow_manual_override": False,
                "independent_exams": False,
                "priority": 0,
            },
            {
                "grade_level_min": 11,
                "grade_level_max": 12,
                "group_label": "Senior Secondary (Class 11–12)",
                "grading_mode": "MARKS",
                "aggregation_strategy": "WEIGHTED",
                "show_marks_to_parent": True,
                "show_rank": True,
                "show_grade_point": False,
                "show_percentile": True,
                "include_co_scholastic": False,
                "allow_manual_override": False,
                "independent_exams": False,
                "priority": 0,
            },
        ],
    },
}


# ======================================================================
# 4. PRE-PRIMARY SKILL DOMAINS (Reference Data)
# ======================================================================

FOUNDATIONAL_SKILL_DOMAINS: list[dict[str, list[str]]] = [
    {
        "domain": "Physical Development",
        "skills": [
            "Can hold pencil correctly",
            "Can use scissors",
            "Can catch and throw a ball",
            "Demonstrates good posture",
            "Can balance on one foot",
        ],
    },
    {
        "domain": "Cognitive Development",
        "skills": [
            "Recognizes numbers 1-10",
            "Recognizes alphabets A-Z",
            "Can sort objects by color",
            "Can sort objects by shape",
            "Understands simple patterns",
        ],
    },
    {
        "domain": "Language & Literacy",
        "skills": [
            "Can speak in complete sentences",
            "Listens attentively to stories",
            "Can recite nursery rhymes",
            "Attempts to write own name",
            "Recognizes common sight words",
        ],
    },
    {
        "domain": "Socio-Emotional & Ethical Development",
        "skills": [
            "Plays cooperatively with peers",
            "Follows classroom rules",
            "Expresses emotions appropriately",
            "Shows empathy towards others",
            "Takes turns and shares",
        ],
    },
    {
        "domain": "Creative & Aesthetic Development",
        "skills": [
            "Enjoys drawing and painting",
            "Participates in music activities",
            "Shows imagination in play",
            "Completes art projects independently",
        ],
    },
]
