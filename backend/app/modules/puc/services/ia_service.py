"""PUC Internal Assessment services.

Contains:
- PucIaConfigService  (Step 18) — manage IA component configurations
- PucIaComputationService (Step 19) — record/compute weighted IA marks
- compute_weighted_ia_total() — shared utility for both services + eligibility
"""

from __future__ import annotations

import datetime as dt
import logging
from collections import defaultdict
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import (
    DuplicateResourceError,
    InvalidDataError,
    ResourceNotFoundError,
)
from app.modules.puc.models.ia_config import PucIaConfig
from app.modules.puc.repositories.assessment_repository import PucAssessmentRepository
from app.modules.puc.repositories.ia_config_repository import PucIaConfigRepository
from app.modules.puc.repositories.student_subject_repository import (
    PucStudentSubjectRepository,
)
from app.modules.puc.schemas.assessment import (
    IaConfigCreate,
    IaConfigListCreate,
    IaConfigResponse,
    IaConfigUpdate,
    InternalAssessmentCreate,
    InternalAssessmentResponse,
    InternalAssessmentUpdate,
)

logger = logging.getLogger(__name__)

_IA_TOTAL_WEIGHTAGE_MAX = Decimal("20")


# ---------------------------------------------------------------------------
# Shared utility
# ---------------------------------------------------------------------------


def _resolve_effective_configs(
    configs: list[PucIaConfig],
) -> list[PucIaConfig]:
    """Resolve global vs subject-specific override.

    Subject-specific configs (subject_id != None) override global configs
    (subject_id == None) sharing the same component_key.
    """
    by_key: dict[str, PucIaConfig] = {}
    for cfg in configs:
        existing = by_key.get(cfg.component_key)
        if existing is None:
            by_key[cfg.component_key] = cfg
        elif cfg.subject_id is not None:
            # Subject-specific wins over global
            by_key[cfg.component_key] = cfg
    return sorted(by_key.values(), key=lambda c: c.display_order)


async def compute_weighted_ia_total(
    ia_config_repo: PucIaConfigRepository,
    assessment_repo: PucAssessmentRepository,
    school_id: int,
    student_id: int,
    subject_id: int,
    academic_year_id: int,
) -> Decimal | None:
    """Compute total weighted IA marks for a student-subject.

    Returns None if no IA configs exist for the subject.
    Returns Decimal("0.00") if configs exist but no marks entered.
    """
    raw_configs = await ia_config_repo.get_configs_for_subject_resolution(
        school_id, academic_year_id, subject_id,
    )
    effective = _resolve_effective_configs(raw_configs)
    if not effective:
        return None

    assessments = await assessment_repo.get_student_ia(
        student_id, subject_id, academic_year_id, school_id,
    )
    assessment_map = {a.component_key: a for a in assessments}

    total = Decimal("0.00")
    for cfg in effective:
        record = assessment_map.get(cfg.component_key)
        if record is not None and record.marks_obtained is not None:
            weighted = (record.marks_obtained / record.max_marks) * cfg.weightage
            total += weighted.quantize(Decimal("0.01"))

    return total


# ---------------------------------------------------------------------------
# Step 18: IA Config Service
# ---------------------------------------------------------------------------


class PucIaConfigService:
    """Manage IA component configurations per school/subject.

    Transaction ownership: this service calls ``session.commit()`` on every
    successful mutation. Repositories only ``flush()``.
    """

    __slots__ = ("session", "ia_config_repo")

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.ia_config_repo = PucIaConfigRepository(session)

    # ------------------------------------------------------------------
    # Create
    # ------------------------------------------------------------------

    async def create_config(
        self,
        school_id: int,
        payload: IaConfigCreate,
        actor_id: UUID,
    ) -> IaConfigResponse:
        """Create a single IA config component."""
        # Validate weightage cap
        existing_total = await self.ia_config_repo.get_total_weightage(
            school_id, payload.academic_year_id, payload.subject_id,
        )
        if existing_total + payload.weightage > _IA_TOTAL_WEIGHTAGE_MAX:
            raise InvalidDataError(
                message=(
                    f"Total IA weightage would exceed {_IA_TOTAL_WEIGHTAGE_MAX}. "
                    f"Existing: {existing_total}, requested: {payload.weightage}."
                ),
                details={
                    "existing_total": str(existing_total),
                    "requested": str(payload.weightage),
                    "max": str(_IA_TOTAL_WEIGHTAGE_MAX),
                },
            )

        data = payload.model_dump()
        data["school_id"] = school_id

        try:
            record = await self.ia_config_repo.create(data)
            await self.session.commit()
        except DuplicateResourceError:
            await self.session.rollback()
            raise
        except Exception:
            await self.session.rollback()
            logger.exception(
                "PUC::IaConfigService::create_config failed school_id=%d", school_id,
            )
            raise

        return IaConfigResponse.model_validate(record)

    async def create_configs_batch(
        self,
        school_id: int,
        payload: IaConfigListCreate,
        actor_id: UUID,
    ) -> list[IaConfigResponse]:
        """Batch-create IA configs with per-subject weightage validation."""
        # Group by subject_id to validate against existing totals
        batch_by_subject: dict[int | None, Decimal] = defaultdict(Decimal)
        for cfg in payload.configs:
            batch_by_subject[cfg.subject_id] += cfg.weightage

        for subject_id, batch_sum in batch_by_subject.items():
            existing_total = await self.ia_config_repo.get_total_weightage(
                school_id, payload.configs[0].academic_year_id, subject_id,
            )
            if existing_total + batch_sum > _IA_TOTAL_WEIGHTAGE_MAX:
                raise InvalidDataError(
                    message=(
                        f"Total IA weightage for subject_id={subject_id} would "
                        f"exceed {_IA_TOTAL_WEIGHTAGE_MAX}. "
                        f"Existing: {existing_total}, batch adds: {batch_sum}."
                    ),
                    details={
                        "subject_id": subject_id,
                        "existing_total": str(existing_total),
                        "batch_sum": str(batch_sum),
                    },
                )

        items = [{"school_id": school_id, **cfg.model_dump()} for cfg in payload.configs]

        try:
            records = await self.ia_config_repo.bulk_create(items)
            await self.session.commit()
        except DuplicateResourceError:
            await self.session.rollback()
            raise
        except Exception:
            await self.session.rollback()
            logger.exception(
                "PUC::IaConfigService::create_configs_batch failed school_id=%d",
                school_id,
            )
            raise

        return [IaConfigResponse.model_validate(r) for r in records]

    # ------------------------------------------------------------------
    # Read
    # ------------------------------------------------------------------

    async def get_config(
        self,
        school_id: int,
        config_id: int,
    ) -> IaConfigResponse:
        """Get a single IA config by ID."""
        record = await self.ia_config_repo.get_by_id(config_id, school_id)
        if record is None:
            raise ResourceNotFoundError(resource_type="PucIaConfig")
        return IaConfigResponse.model_validate(record)

    async def list_configs(
        self,
        school_id: int,
        academic_year_id: int,
        subject_id: int | None = None,
        include_global: bool = True,
        limit: int = 50,
        offset: int = 0,
    ) -> list[IaConfigResponse]:
        """List IA configs with optional subject filter."""
        filters: dict[str, Any] = {"academic_year_id": academic_year_id}
        if subject_id is not None and not include_global:
            filters["subject_id"] = subject_id
        elif subject_id is not None and include_global:
            # Use the resolution method for both global + subject-specific
            records = await self.ia_config_repo.get_configs_for_subject_resolution(
                school_id, academic_year_id, subject_id,
            )
            return [IaConfigResponse.model_validate(r) for r in records[offset:offset + limit]]

        records = await self.ia_config_repo.list(
            school_id, filters=filters, limit=limit, offset=offset,
        )
        return [IaConfigResponse.model_validate(r) for r in records]

    async def get_effective_configs(
        self,
        school_id: int,
        academic_year_id: int,
        subject_id: int,
    ) -> list[IaConfigResponse]:
        """Return resolved effective configs (subject-specific overrides global)."""
        raw_configs = await self.ia_config_repo.get_configs_for_subject_resolution(
            school_id, academic_year_id, subject_id,
        )
        effective = _resolve_effective_configs(raw_configs)
        return [IaConfigResponse.model_validate(c) for c in effective]

    # ------------------------------------------------------------------
    # Update
    # ------------------------------------------------------------------

    async def update_config(
        self,
        school_id: int,
        config_id: int,
        payload: IaConfigUpdate,
        actor_id: UUID,
    ) -> IaConfigResponse:
        """Update an IA config component."""
        existing = await self.ia_config_repo.get_by_id(config_id, school_id)
        if existing is None:
            raise ResourceNotFoundError(resource_type="PucIaConfig")

        # Validate weightage cap if weightage is changing
        if payload.weightage is not None and payload.weightage != existing.weightage:
            current_total = await self.ia_config_repo.get_total_weightage(
                school_id, existing.academic_year_id, existing.subject_id,
            )
            new_total = current_total - existing.weightage + payload.weightage
            if new_total > _IA_TOTAL_WEIGHTAGE_MAX:
                raise InvalidDataError(
                    message=(
                        f"Updated weightage would push total to {new_total}, "
                        f"exceeding max {_IA_TOTAL_WEIGHTAGE_MAX}."
                    ),
                    details={
                        "current_total": str(current_total),
                        "old_weightage": str(existing.weightage),
                        "new_weightage": str(payload.weightage),
                    },
                )

        update_data = payload.model_dump(exclude_unset=True)
        if not update_data:
            return IaConfigResponse.model_validate(existing)

        try:
            updated = await self.ia_config_repo.update(config_id, school_id, update_data)
            await self.session.commit()
        except Exception:
            await self.session.rollback()
            logger.exception(
                "PUC::IaConfigService::update_config failed school_id=%d config_id=%d",
                school_id,
                config_id,
            )
            raise

        return IaConfigResponse.model_validate(updated)

    # ------------------------------------------------------------------
    # Delete
    # ------------------------------------------------------------------

    async def delete_config(
        self,
        school_id: int,
        config_id: int,
        actor_id: UUID,
    ) -> bool:
        """Delete an IA config. Idempotent — returns True if already gone."""
        existing = await self.ia_config_repo.get_by_id(config_id, school_id)
        if existing is None:
            return True

        # Check if any assessments reference this component_key in same scope.
        # Uses EXISTS — stops at the first matching row, loads no columns.
        assessment_repo = PucAssessmentRepository(self.session)
        if await assessment_repo.exists_for_component(
            school_id=school_id,
            academic_year_id=existing.academic_year_id,
            component_key=existing.component_key,
        ):
            raise InvalidDataError(
                message="Cannot delete IA config with existing assessment records.",
                details={
                    "config_id": config_id,
                    "component_key": existing.component_key,
                },
            )

        try:
            await self.ia_config_repo.delete(config_id, school_id)
            await self.session.commit()
        except Exception:
            await self.session.rollback()
            logger.exception(
                "PUC::IaConfigService::delete_config failed school_id=%d config_id=%d",
                school_id,
                config_id,
            )
            raise

        return True


# ---------------------------------------------------------------------------
# Step 19: IA Computation Service
# ---------------------------------------------------------------------------


class IaComputationResult:
    """Result of IA total computation (used as internal DTO)."""

    __slots__ = (
        "student_id",
        "subject_id",
        "academic_year_id",
        "total_ia_marks",
        "max_possible_marks",
        "components",
        "is_complete",
    )

    def __init__(
        self,
        student_id: int,
        subject_id: int,
        academic_year_id: int,
        total_ia_marks: Decimal,
        max_possible_marks: Decimal,
        components: list[dict[str, Any]],
        is_complete: bool,
    ) -> None:
        self.student_id = student_id
        self.subject_id = subject_id
        self.academic_year_id = academic_year_id
        self.total_ia_marks = total_ia_marks
        self.max_possible_marks = max_possible_marks
        self.components = components
        self.is_complete = is_complete


class PucIaComputationService:
    """Record and compute weighted IA marks.

    Transaction ownership: this service calls ``session.commit()`` on every
    successful mutation.
    """

    __slots__ = ("session", "assessment_repo", "ia_config_repo", "student_subject_repo")

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.assessment_repo = PucAssessmentRepository(session)
        self.ia_config_repo = PucIaConfigRepository(session)
        self.student_subject_repo = PucStudentSubjectRepository(session)

    # ------------------------------------------------------------------
    # Record / Upsert
    # ------------------------------------------------------------------

    async def record_assessment(
        self,
        school_id: int,
        payload: InternalAssessmentCreate,
        actor_id: UUID,
    ) -> InternalAssessmentResponse:
        """Record or update an IA assessment (upsert by natural key)."""
        # Validate component_key exists in effective config
        raw_configs = await self.ia_config_repo.get_configs_for_subject_resolution(
            school_id, payload.academic_year_id, payload.subject_id,
        )
        effective = _resolve_effective_configs(raw_configs)
        config_map = {c.component_key: c for c in effective}

        if payload.component_key not in config_map:
            raise InvalidDataError(
                message=f"Unknown component_key '{payload.component_key}' for this subject.",
                details={
                    "component_key": payload.component_key,
                    "subject_id": payload.subject_id,
                    "valid_keys": list(config_map.keys()),
                },
            )

        config = config_map[payload.component_key]

        # Validate max_marks matches config
        if payload.max_marks != config.max_marks:
            raise InvalidDataError(
                message=(
                    f"max_marks ({payload.max_marks}) does not match IA config "
                    f"max_marks ({config.max_marks}) for component '{payload.component_key}'."
                ),
                details={
                    "expected_max_marks": str(config.max_marks),
                    "provided_max_marks": str(payload.max_marks),
                },
            )

        # Check for existing record (upsert)
        existing = await self.assessment_repo.get_by_natural_key(
            school_id=school_id,
            student_id=payload.student_id,
            academic_year_id=payload.academic_year_id,
            subject_id=payload.subject_id,
            component_key=payload.component_key,
        )

        try:
            if existing is not None:
                # Existing record — check lock
                if existing.is_locked:
                    raise InvalidDataError(
                        message="Assessment is locked and cannot be modified.",
                        details={"assessment_id": existing.id},
                    )

                # Update with audit trail
                change_entry = {
                    "action": "updated",
                    "at": dt.datetime.now(dt.timezone.utc).isoformat(),
                    "by": str(actor_id),
                    "changes": {},
                }
                if payload.marks_obtained != existing.marks_obtained:
                    change_entry["changes"]["marks_obtained"] = {
                        "old": str(existing.marks_obtained) if existing.marks_obtained is not None else None,
                        "new": str(payload.marks_obtained) if payload.marks_obtained is not None else None,
                    }

                change_log = list(existing.change_log or [])
                change_log.append(change_entry)

                update_data: dict[str, Any] = {
                    "marks_obtained": payload.marks_obtained,
                    "last_modified_by": str(actor_id),
                    "change_log": change_log,
                }
                if payload.assessment_date is not None:
                    update_data["assessment_date"] = payload.assessment_date
                if payload.remarks is not None:
                    update_data["remarks"] = payload.remarks

                record = await self.assessment_repo.update(
                    existing.id, school_id, update_data,
                )
            else:
                # New record
                data = payload.model_dump()
                data["school_id"] = school_id
                data["assessed_by"] = str(actor_id)
                data["last_modified_by"] = str(actor_id)
                data["change_log"] = [
                    {
                        "action": "created",
                        "at": dt.datetime.now(dt.timezone.utc).isoformat(),
                        "by": str(actor_id),
                    }
                ]
                record = await self.assessment_repo.create(data)

            await self.session.commit()
        except (InvalidDataError, DuplicateResourceError):
            await self.session.rollback()
            raise
        except Exception:
            await self.session.rollback()
            logger.exception(
                "PUC::IaComputationService::record_assessment failed school_id=%d",
                school_id,
            )
            raise

        return InternalAssessmentResponse.model_validate(record)

    async def record_assessments_bulk(
        self,
        school_id: int,
        payloads: list[InternalAssessmentCreate],
        actor_id: UUID,
    ) -> list[InternalAssessmentResponse]:
        """Batch record assessments for multiple components/students."""
        if not payloads:
            return []

        # Collect unique (academic_year_id, subject_id) pairs for config resolution
        config_cache: dict[tuple[int, int], dict[str, PucIaConfig]] = {}
        for p in payloads:
            key = (p.academic_year_id, p.subject_id)
            if key not in config_cache:
                raw = await self.ia_config_repo.get_configs_for_subject_resolution(
                    school_id, p.academic_year_id, p.subject_id,
                )
                effective = _resolve_effective_configs(raw)
                config_cache[key] = {c.component_key: c for c in effective}

        # Validate all payloads
        for p in payloads:
            cmap = config_cache[(p.academic_year_id, p.subject_id)]
            if p.component_key not in cmap:
                raise InvalidDataError(
                    message=f"Unknown component_key '{p.component_key}' for subject_id={p.subject_id}.",
                    details={"component_key": p.component_key},
                )
            if p.max_marks != cmap[p.component_key].max_marks:
                raise InvalidDataError(
                    message=(
                        f"max_marks mismatch for '{p.component_key}': "
                        f"expected {cmap[p.component_key].max_marks}, got {p.max_marks}."
                    ),
                )

        # Process each (check existing, decide insert vs update)
        results: list[Any] = []
        try:
            for p in payloads:
                existing = await self.assessment_repo.get_by_natural_key(
                    school_id, p.student_id, p.academic_year_id, p.subject_id, p.component_key,
                )
                if existing is not None:
                    if existing.is_locked:
                        raise InvalidDataError(
                            message=f"Assessment for '{p.component_key}' is locked.",
                            details={"student_id": p.student_id, "component_key": p.component_key},
                        )
                    change_log = list(existing.change_log or [])
                    change_log.append({
                        "action": "updated",
                        "at": dt.datetime.now(dt.timezone.utc).isoformat(),
                        "by": str(actor_id),
                    })
                    update_data = {
                        "marks_obtained": p.marks_obtained,
                        "last_modified_by": str(actor_id),
                        "change_log": change_log,
                    }
                    if p.assessment_date is not None:
                        update_data["assessment_date"] = p.assessment_date
                    if p.remarks is not None:
                        update_data["remarks"] = p.remarks
                    record = await self.assessment_repo.update(existing.id, school_id, update_data)
                else:
                    data = p.model_dump()
                    data["school_id"] = school_id
                    data["assessed_by"] = str(actor_id)
                    data["last_modified_by"] = str(actor_id)
                    data["change_log"] = [{
                        "action": "created",
                        "at": dt.datetime.now(dt.timezone.utc).isoformat(),
                        "by": str(actor_id),
                    }]
                    record = await self.assessment_repo.create(data)
                results.append(record)

            await self.session.commit()
        except (InvalidDataError, DuplicateResourceError):
            await self.session.rollback()
            raise
        except Exception:
            await self.session.rollback()
            logger.exception(
                "PUC::IaComputationService::record_assessments_bulk failed school_id=%d",
                school_id,
            )
            raise

        return [InternalAssessmentResponse.model_validate(r) for r in results]

    # ------------------------------------------------------------------
    # Update / Lock
    # ------------------------------------------------------------------

    async def update_assessment(
        self,
        school_id: int,
        assessment_id: int,
        payload: InternalAssessmentUpdate,
        actor_id: UUID,
    ) -> InternalAssessmentResponse:
        """Update an existing IA assessment record."""
        existing = await self.assessment_repo.get_by_id(assessment_id, school_id)
        if existing is None:
            raise ResourceNotFoundError(resource_type="PucInternalAssessment")

        # Check lock — allow unlock if payload explicitly sets is_locked=False
        if existing.is_locked and payload.is_locked is not False:
            raise InvalidDataError(
                message="Assessment is locked. Set is_locked=false to unlock before updating.",
                details={"assessment_id": assessment_id},
            )

        # Validate marks_obtained if provided
        if payload.marks_obtained is not None and payload.marks_obtained > existing.max_marks:
            raise InvalidDataError(
                message=f"marks_obtained ({payload.marks_obtained}) exceeds max_marks ({existing.max_marks}).",
                details={"max_marks": str(existing.max_marks)},
            )

        update_data = payload.model_dump(exclude_unset=True)
        if not update_data:
            return InternalAssessmentResponse.model_validate(existing)

        # Build audit trail
        change_entry: dict[str, Any] = {
            "action": "updated",
            "at": dt.datetime.now(dt.timezone.utc).isoformat(),
            "by": str(actor_id),
            "changes": {},
        }
        for field, new_val in update_data.items():
            old_val = getattr(existing, field, None)
            if old_val != new_val:
                change_entry["changes"][field] = {
                    "old": str(old_val) if old_val is not None else None,
                    "new": str(new_val) if new_val is not None else None,
                }

        change_log = list(existing.change_log or [])
        change_log.append(change_entry)
        update_data["change_log"] = change_log
        update_data["last_modified_by"] = str(actor_id)

        try:
            record = await self.assessment_repo.update(assessment_id, school_id, update_data)
            await self.session.commit()
        except Exception:
            await self.session.rollback()
            logger.exception(
                "PUC::IaComputationService::update_assessment failed school_id=%d id=%d",
                school_id,
                assessment_id,
            )
            raise

        return InternalAssessmentResponse.model_validate(record)

    async def lock_assessment(
        self,
        school_id: int,
        assessment_id: int,
        actor_id: UUID,
    ) -> InternalAssessmentResponse:
        """Lock an assessment (idempotent)."""
        existing = await self.assessment_repo.get_by_id(assessment_id, school_id)
        if existing is None:
            raise ResourceNotFoundError(resource_type="PucInternalAssessment")

        if existing.is_locked:
            return InternalAssessmentResponse.model_validate(existing)

        change_log = list(existing.change_log or [])
        change_log.append({
            "action": "locked",
            "at": dt.datetime.now(dt.timezone.utc).isoformat(),
            "by": str(actor_id),
        })

        try:
            record = await self.assessment_repo.update(
                assessment_id,
                school_id,
                {
                    "is_locked": True,
                    "last_modified_by": str(actor_id),
                    "change_log": change_log,
                },
            )
            await self.session.commit()
        except Exception:
            await self.session.rollback()
            logger.exception(
                "PUC::IaComputationService::lock_assessment failed school_id=%d id=%d",
                school_id,
                assessment_id,
            )
            raise

        return InternalAssessmentResponse.model_validate(record)

    # ------------------------------------------------------------------
    # Read
    # ------------------------------------------------------------------

    async def get_student_ia(
        self,
        school_id: int,
        student_id: int,
        subject_id: int,
        academic_year_id: int,
    ) -> list[InternalAssessmentResponse]:
        """Get all IA records for a student-subject-year."""
        records = await self.assessment_repo.get_student_ia(
            student_id, subject_id, academic_year_id, school_id,
        )
        return [InternalAssessmentResponse.model_validate(r) for r in records]

    # ------------------------------------------------------------------
    # Computation
    # ------------------------------------------------------------------

    async def compute_ia_total(
        self,
        school_id: int,
        student_id: int,
        subject_id: int,
        academic_year_id: int,
    ) -> IaComputationResult:
        """Compute weighted IA total for a student-subject."""
        raw_configs = await self.ia_config_repo.get_configs_for_subject_resolution(
            school_id, academic_year_id, subject_id,
        )
        effective = _resolve_effective_configs(raw_configs)

        if not effective:
            return IaComputationResult(
                student_id=student_id,
                subject_id=subject_id,
                academic_year_id=academic_year_id,
                total_ia_marks=Decimal("0.00"),
                max_possible_marks=Decimal("0.00"),
                components=[],
                is_complete=True,
            )

        assessments = await self.assessment_repo.get_student_ia(
            student_id, subject_id, academic_year_id, school_id,
        )
        assessment_map = {a.component_key: a for a in assessments}

        components: list[dict[str, Any]] = []
        total = Decimal("0.00")
        all_complete = True

        for cfg in effective:
            record = assessment_map.get(cfg.component_key)
            marks_obtained = record.marks_obtained if record else None
            weighted: Decimal | None = None

            if marks_obtained is not None and record is not None:
                weighted = (marks_obtained / record.max_marks) * cfg.weightage
                weighted = weighted.quantize(Decimal("0.01"))
                total += weighted
            else:
                all_complete = False

            components.append({
                "component_key": cfg.component_key,
                "display_name": cfg.display_name,
                "config_max_marks": cfg.max_marks,
                "marks_obtained": marks_obtained,
                "weightage": cfg.weightage,
                "weighted_marks": weighted,
            })

        return IaComputationResult(
            student_id=student_id,
            subject_id=subject_id,
            academic_year_id=academic_year_id,
            total_ia_marks=total,
            max_possible_marks=sum(c.weightage for c in effective),
            components=components,
            is_complete=all_complete,
        )

    async def compute_ia_total_batch(
        self,
        school_id: int,
        student_ids: list[int],
        subject_id: int,
        academic_year_id: int,
    ) -> dict[int, IaComputationResult]:
        """Batch compute IA totals for multiple students (same subject)."""
        if not student_ids:
            return {}

        raw_configs = await self.ia_config_repo.get_configs_for_subject_resolution(
            school_id, academic_year_id, subject_id,
        )
        effective = _resolve_effective_configs(raw_configs)

        if not effective:
            return {
                sid: IaComputationResult(
                    student_id=sid,
                    subject_id=subject_id,
                    academic_year_id=academic_year_id,
                    total_ia_marks=Decimal("0.00"),
                    max_possible_marks=Decimal("0.00"),
                    components=[],
                    is_complete=True,
                )
                for sid in student_ids
            }

        # Batch fetch all IA records
        all_records = await self.assessment_repo.get_batch_student_ia(
            student_ids, subject_id, academic_year_id, school_id,
        )

        # Group by student_id
        by_student: dict[int, dict[str, Any]] = defaultdict(dict)
        for record in all_records:
            by_student[record.student_id][record.component_key] = record

        max_possible = sum(c.weightage for c in effective)
        results: dict[int, IaComputationResult] = {}

        for sid in student_ids:
            assessment_map = by_student.get(sid, {})
            components: list[dict[str, Any]] = []
            total = Decimal("0.00")
            all_complete = True

            for cfg in effective:
                record = assessment_map.get(cfg.component_key)
                marks_obtained = record.marks_obtained if record else None
                weighted: Decimal | None = None

                if marks_obtained is not None and record is not None:
                    weighted = (marks_obtained / record.max_marks) * cfg.weightage
                    weighted = weighted.quantize(Decimal("0.01"))
                    total += weighted
                else:
                    all_complete = False

                components.append({
                    "component_key": cfg.component_key,
                    "display_name": cfg.display_name,
                    "config_max_marks": cfg.max_marks,
                    "marks_obtained": marks_obtained,
                    "weightage": cfg.weightage,
                    "weighted_marks": weighted,
                })

            results[sid] = IaComputationResult(
                student_id=sid,
                subject_id=subject_id,
                academic_year_id=academic_year_id,
                total_ia_marks=total,
                max_possible_marks=max_possible,
                components=components,
                is_complete=all_complete,
            )

        return results


__all__ = [
    "PucIaConfigService",
    "PucIaComputationService",
    "IaComputationResult",
    "compute_weighted_ia_total",
]
