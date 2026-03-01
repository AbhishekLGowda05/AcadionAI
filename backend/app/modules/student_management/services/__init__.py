"""
Student Management Module — Service Layer

Production-grade service orchestration for the student lifecycle in
Indian schools.  All business rules, multi-tenant safety, audit
logging, and transaction management live here.

Service inventory:
    - ``StudentService`` — Core student CRUD, enrollment, and profile operations
    - ``StudentClassService`` — Class assignment, promotion, and section transfer
    - ``StudentGuardianService`` — Guardian management, custody, portal access
    - ``StudentDocumentService`` — Document lifecycle, verification, compliance
    - ``StudentMeasurementService`` — Uniform sizing, measurement tracking
    - ``StudentReportingService`` — Reporting primitives and analytics
    - ``StudentBulkService`` — Bulk operations (enrollment, promotion, deactivation)

Usage::

    from app.modules.student_management.services import (
        StudentService,
        StudentClassService,
        StudentGuardianService,
        StudentDocumentService,
        StudentMeasurementService,
        StudentReportingService,
        StudentBulkService,
    )
"""

from app.modules.student_management.services.bulk_service import StudentBulkService
from app.modules.student_management.services.class_service import StudentClassService
from app.modules.student_management.services.document_service import StudentDocumentService
from app.modules.student_management.services.guardian_service import StudentGuardianService
from app.modules.student_management.services.measurement_service import StudentMeasurementService
from app.modules.student_management.services.reporting_service import StudentReportingService
from app.modules.student_management.services.student_service import StudentService

__all__ = [
    "StudentService",
    "StudentClassService",
    "StudentGuardianService",
    "StudentDocumentService",
    "StudentMeasurementService",
    "StudentReportingService",
    "StudentBulkService",
]
