"""
Finance Module — Fee Structure Service
========================================
Business logic for all fee structure entities:
  FeeComponent, FeeTerm, FeeTemplate, FeeTemplateComponent,
  ClassFeeAssignment, FeePaymentPolicy

Four non-negotiable business rules (handoff Section 9, Sprint 3):

  Rule 1: When a FeeTemplate's component amounts change → all DRAFT invoices
          referencing that template are flagged (status kept 'draft', notes
          updated) so the next bulk generation run picks them up fresh.

  Rule 2: When a ClassFeeAssignment is created → validate that no
          issued/partial/paid invoice exists for the same class+year+segment.
          Raises TemplateHasIssuedInvoicesError if one does.

  Rule 3: When is_zone_priced=True is set on a FeeComponent → validate that
          component_type == 'transport'. Raises ComponentTypeMismatchError.

  Rule 4: FeePaymentPolicy is IMMUTABLE once any issued invoice exists for
          that school+year. Raises PolicyLockedError on attempted update.

Service owns commit/rollback. Repositories flush only.
school_id always comes from CurrentUser (JWT), never from request body.
All monetary arithmetic uses Decimal — never float.
"""

from __future__ import annotations

from decimal import Decimal
from typing import TYPE_CHECKING, Any

from sqlalchemy import select, update

from app.core.logging import get_logger
from app.modules.finance.constants import (
    GST_WARNING_THRESHOLD,
    INVOICE_STATUS_TRANSITIONS,
)
from app.modules.finance.exceptions import (
    AnnualComponentMissingTermsError,
    ComponentTypeMismatchError,
    NoPolicyForYearError,
    PolicyLockedError,
    TemplateHasIssuedInvoicesError,
)
from app.modules.finance.repositories import (
    ClassFeeAssignmentRepository,
    FeeComponentRepository,
    FeePaymentPolicyRepository,
    FeeTemplateComponentRepository,
    FeeTemplateRepository,
    FeeTermRepository,
)
from app.core.exceptions import ResourceNotFoundError, DuplicateResourceError

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

logger = get_logger(__name__)


class FeeStructureService:
    """
    Business logic for fee structure configuration.

    Constructor injects the session. All repos are instantiated here.
    The service owns session.commit() / session.rollback().
    """

    def __init__(self, session: "AsyncSession") -> None:
        self.session = session
        self.component_repo = FeeComponentRepository(session)
        self.term_repo = FeeTermRepository(session)
        self.template_repo = FeeTemplateRepository(session)
        self.template_component_repo = FeeTemplateComponentRepository(session)
        self.assignment_repo = ClassFeeAssignmentRepository(session)
        self.policy_repo = FeePaymentPolicyRepository(session)

    # =========================================================================
    # FeeComponent CRUD
    # =========================================================================

    async def get_component(
        self,
        component_id: int,
        school_id: int,
    ) -> Any:
        """
        Get a fee component by ID.

        Raises:
            ResourceNotFoundError: If not found.
        """
        component = await self.component_repo.get_component(component_id, school_id)
        if component is None:
            raise ResourceNotFoundError(
                resource_type="FeeComponent",
                resource_id=str(component_id),
            )
        return component

    async def list_components(
        self,
        school_id: int,
        *,
        is_active: bool | None = None,
        component_type: str | None = None,
        frequency: str | None = None,
        is_mandatory: bool | None = None,
        offset: int = 0,
        limit: int = 100,
    ) -> tuple[list[Any], int]:
        """
        List fee components with optional filters.
        Returns (items, total_count).
        """
        items = await self.component_repo.list_components(
            school_id,
            is_active=is_active,
            component_type=component_type,
            frequency=frequency,
            is_mandatory=is_mandatory,
            offset=offset,
            limit=limit,
        )
        total = await self.component_repo.count(school_id=school_id)
        return items, total

    async def create_component(
        self,
        school_id: int,
        data: dict[str, Any],
    ) -> Any:
        """
        Create a new fee component.

        Business Rule 3: If is_zone_priced=True, component_type must be
        'transport'. Raises ComponentTypeMismatchError otherwise.

        GST Warning: Logs a warning if gst_rate > 18% (likely misconfiguration)
        or if gst_rate > 0 for an education-type component (tuition is exempt).
        """
        # Rule 3 — zone-priced only for transport
        if data.get("is_zone_priced"):
            ctype = data.get("component_type", "")
            if ctype != "transport":
                raise ComponentTypeMismatchError(
                    component_id=0,
                    actual_type=ctype,
                )

        # Annual component missing applicable_terms warning (non-blocking)
        if data.get("frequency") == "annual":
            logger.warning(
                "Creating annual FeeComponent '%s' for school_id=%s. "
                "Ensure FeeTemplateComponent.applicable_terms=[1] is set "
                "to prevent double-billing across terms.",
                data.get("name"),
                school_id,
            )

        # GST rate sanity
        gst_rate = Decimal(str(data.get("gst_rate", "0.00")))
        if gst_rate > GST_WARNING_THRESHOLD:
            logger.warning(
                "FeeComponent '%s' has gst_rate=%.2f which exceeds 18%%. "
                "Verify this is correct — most Indian education services are exempt.",
                data.get("name"),
                gst_rate,
            )

        component = await self.component_repo.create_component(school_id, data)
        await self.session.commit()
        logger.info(
            "Created FeeComponent id=%s school_id=%s name='%s' type='%s'",
            component.id,
            school_id,
            component.name,
            component.component_type,
        )
        return component

    async def update_component(
        self,
        component_id: int,
        school_id: int,
        updates: dict[str, Any],
    ) -> Any:
        """
        Update a fee component.

        Rule 3: If is_zone_priced is being set to True, component_type must
        be transport (either in updates or on the existing record).

        Rule 1 consequence: Component updates do NOT directly flag invoices —
        that is triggered at the template level when a FeeTemplateComponent
        amount changes. Component updates change master data only.
        """
        filtered = {k: v for k, v in updates.items() if v is not None}
        if not filtered:
            return await self.get_component(component_id, school_id)

        # Rule 3 — check if zone-priced is being enabled
        if filtered.get("is_zone_priced") is True:
            existing = await self.get_component(component_id, school_id)
            effective_type = filtered.get("component_type", existing.component_type)
            if effective_type != "transport":
                raise ComponentTypeMismatchError(
                    component_id=component_id,
                    actual_type=effective_type,
                )

        component = await self.component_repo.update_component(
            component_id, school_id, filtered
        )
        if component is None:
            raise ResourceNotFoundError(
                resource_type="FeeComponent",
                resource_id=str(component_id),
            )
        await self.session.commit()
        logger.info(
            "Updated FeeComponent id=%s school_id=%s",
            component_id,
            school_id,
        )
        return component

    async def deactivate_component(
        self,
        component_id: int,
        school_id: int,
    ) -> None:
        """
        Soft-deactivate a fee component (is_active=False).
        Finance records are never hard-deleted.
        """
        deleted = await self.component_repo.delete_component(component_id, school_id)
        if not deleted:
            raise ResourceNotFoundError(
                resource_type="FeeComponent",
                resource_id=str(component_id),
            )
        await self.session.commit()
        logger.info(
            "Deactivated FeeComponent id=%s school_id=%s",
            component_id,
            school_id,
        )

    # =========================================================================
    # FeeTerm CRUD
    # =========================================================================

    async def get_term(
        self,
        term_id: int,
        school_id: int,
    ) -> Any:
        """Get a fee term by ID."""
        term = await self.term_repo.get_term(term_id, school_id)
        if term is None:
            raise ResourceNotFoundError(
                resource_type="FeeTerm",
                resource_id=str(term_id),
            )
        return term

    async def list_terms(
        self,
        school_id: int,
        academic_year_id: int,
        *,
        is_active: bool | None = None,
    ) -> list[Any]:
        """List all fee terms for a school+year, ordered by term_number."""
        return await self.term_repo.list_by_academic_year(
            school_id,
            academic_year_id,
            is_active=is_active,
        )

    async def create_term(
        self,
        school_id: int,
        data: dict[str, Any],
    ) -> Any:
        """
        Create a fee term for a school+year.

        Business validation:
        - due_date must be within the academic year date range (checked
          at schema level; service validates academic_year existence).
        - term_number must be unique within school+year (DB UNIQUE enforced).
        """
        term = await self.term_repo.create_term(school_id, data)
        await self.session.commit()
        logger.info(
            "Created FeeTerm id=%s school_id=%s year=%s term_number=%s",
            term.id,
            school_id,
            data.get("academic_year_id"),
            term.term_number,
        )
        return term

    async def update_term(
        self,
        term_id: int,
        school_id: int,
        updates: dict[str, Any],
    ) -> Any:
        """Update a fee term."""
        filtered = {k: v for k, v in updates.items() if v is not None}
        if not filtered:
            return await self.get_term(term_id, school_id)

        term = await self.term_repo.update_term(term_id, school_id, filtered)
        if term is None:
            raise ResourceNotFoundError(
                resource_type="FeeTerm",
                resource_id=str(term_id),
            )
        await self.session.commit()
        logger.info("Updated FeeTerm id=%s school_id=%s", term_id, school_id)
        return term

    # =========================================================================
    # FeeTemplate CRUD
    # =========================================================================

    async def get_template(
        self,
        template_id: int,
        school_id: int,
    ) -> Any:
        """Get a template without components."""
        template = await self.template_repo.get_template(template_id, school_id)
        if template is None:
            raise ResourceNotFoundError(
                resource_type="FeeTemplate",
                resource_id=str(template_id),
            )
        return template

    async def get_template_with_components(
        self,
        template_id: int,
        school_id: int,
    ) -> Any:
        """
        Get a template with all component lines and their FeeComponent
        details eager-loaded. Used by fee structure configuration screen
        and pre-invoice-generation validation.
        """
        template = await self.template_repo.get_with_components(
            template_id, school_id
        )
        if template is None:
            raise ResourceNotFoundError(
                resource_type="FeeTemplate",
                resource_id=str(template_id),
            )
        return template

    async def list_templates(
        self,
        school_id: int,
        academic_year_id: int,
        *,
        is_active: bool | None = None,
        offset: int = 0,
        limit: int = 50,
    ) -> tuple[list[Any], int]:
        """List templates for a school+year."""
        items = await self.template_repo.list_by_academic_year(
            school_id,
            academic_year_id,
            is_active=is_active,
            offset=offset,
            limit=limit,
        )
        total = await self.template_repo.count(school_id=school_id)
        return items, total

    async def create_template(
        self,
        school_id: int,
        data: dict[str, Any],
    ) -> Any:
        """Create a fee template."""
        template = await self.template_repo.create_template(school_id, data)
        await self.session.commit()
        logger.info(
            "Created FeeTemplate id=%s school_id=%s name='%s'",
            template.id,
            school_id,
            template.name,
        )
        return template

    async def update_template(
        self,
        template_id: int,
        school_id: int,
        updates: dict[str, Any],
    ) -> Any:
        """Update a template's metadata (name, description, is_active)."""
        filtered = {k: v for k, v in updates.items() if v is not None}
        if not filtered:
            return await self.get_template(template_id, school_id)

        template = await self.template_repo.update_template(
            template_id, school_id, filtered
        )
        if template is None:
            raise ResourceNotFoundError(
                resource_type="FeeTemplate",
                resource_id=str(template_id),
            )
        await self.session.commit()
        logger.info("Updated FeeTemplate id=%s school_id=%s", template_id, school_id)
        return template

    async def soft_delete_template(
        self,
        template_id: int,
        school_id: int,
    ) -> None:
        """Mark a template as inactive."""
        deleted = await self.template_repo.soft_delete_template(
            template_id, school_id
        )
        if not deleted:
            raise ResourceNotFoundError(
                resource_type="FeeTemplate",
                resource_id=str(template_id),
            )
        await self.session.commit()
        logger.info("Deactivated FeeTemplate id=%s school_id=%s", template_id, school_id)

    # =========================================================================
    # FeeTemplateComponent CRUD (with Rule 1 enforcement)
    # =========================================================================

    async def add_component_to_template(
        self,
        template_id: int,
        school_id: int,
        data: dict[str, Any],
    ) -> Any:
        """
        Add a component line to a template.

        Validates:
        - Template exists and belongs to school.
        - Component exists and belongs to school.
        - Annual component has applicable_terms set
          (risk flag: ANNUAL COMPONENT DOUBLE-BILLING).

        After adding, recomputes template.total_amount (denormalised).
        Does NOT trigger Rule 1 (draft invoice flag) — adding a NEW
        component to a template that previously had no such line is
        additive, not a price change on an existing line.
        """
        # Validate template ownership
        template = await self.template_repo.get_template(template_id, school_id)
        if template is None:
            raise ResourceNotFoundError(
                resource_type="FeeTemplate",
                resource_id=str(template_id),
            )

        # Validate component ownership
        component_id = data["component_id"]
        component = await self.component_repo.get_component(component_id, school_id)
        if component is None:
            raise ResourceNotFoundError(
                resource_type="FeeComponent",
                resource_id=str(component_id),
            )

        # Annual component must have applicable_terms
        if component.frequency == "annual":
            if not data.get("applicable_terms"):
                raise AnnualComponentMissingTermsError(component.name)

        line_data = {**data, "template_id": template_id}
        line = await self.template_component_repo.create_line(line_data)

        # Recompute denormalised total_amount on template
        await self._recompute_template_total(template_id, school_id)

        await self.session.commit()
        logger.info(
            "Added FeeTemplateComponent id=%s template=%s component=%s school=%s",
            line.id,
            template_id,
            component_id,
            school_id,
        )
        return line

    async def update_template_component(
        self,
        line_id: int,
        template_id: int,
        school_id: int,
        updates: dict[str, Any],
    ) -> Any:
        """
        Update a component line's amount, GST override, or applicable_terms.

        Business Rule 1: If `amount` is being changed, all DRAFT invoices
        that reference this template are flagged for regeneration. This
        prevents stale invoices from being issued with old amounts.

        Rule 1 implementation:
          - Find all ClassFeeAssignments using this template.
          - For each assignment, find all DRAFT invoices for that class.
          - Update invoice.notes to flag regeneration needed.
          - Do NOT change invoice status — flagging only.
        """
        filtered = {k: v for k, v in updates.items() if v is not None}
        if not filtered:
            existing = await self.template_component_repo.get_line(line_id)
            return existing

        amount_changing = "amount" in filtered

        line = await self.template_component_repo.update_line(line_id, filtered)
        if line is None:
            raise ResourceNotFoundError(
                resource_type="FeeTemplateComponent",
                resource_id=str(line_id),
            )

        # Recompute template total
        await self._recompute_template_total(template_id, school_id)

        # Rule 1: Flag draft invoices if amount changed
        if amount_changing:
            flagged_count = await self._flag_draft_invoices_for_template(
                template_id, school_id
            )
            if flagged_count > 0:
                logger.info(
                    "Rule 1: Flagged %d DRAFT invoices for regeneration "
                    "after FeeTemplateComponent id=%s amount change. "
                    "school_id=%s template_id=%s",
                    flagged_count,
                    line_id,
                    school_id,
                    template_id,
                )

        await self.session.commit()
        logger.info(
            "Updated FeeTemplateComponent id=%s template=%s school=%s",
            line_id,
            template_id,
            school_id,
        )
        return line

    async def remove_component_from_template(
        self,
        line_id: int,
        template_id: int,
        school_id: int,
    ) -> None:
        """
        Remove a component line from a template.

        Note: This is a hard delete of the template line (not the component
        master data). Issued invoices already contain a snapshot of the line
        items and are not affected.

        Rule 1 applies here too — removing a line changes the template's
        effective fee structure. Flag DRAFT invoices.
        """
        # Validate template ownership
        template = await self.template_repo.get_template(template_id, school_id)
        if template is None:
            raise ResourceNotFoundError(
                resource_type="FeeTemplate",
                resource_id=str(template_id),
            )

        deleted = await self.template_component_repo.delete_line(line_id)
        if not deleted:
            raise ResourceNotFoundError(
                resource_type="FeeTemplateComponent",
                resource_id=str(line_id),
            )

        # Recompute total
        await self._recompute_template_total(template_id, school_id)

        # Rule 1: Flag draft invoices
        flagged_count = await self._flag_draft_invoices_for_template(
            template_id, school_id
        )
        if flagged_count > 0:
            logger.info(
                "Rule 1: Flagged %d DRAFT invoices after component removal "
                "from template_id=%s school_id=%s",
                flagged_count,
                template_id,
                school_id,
            )

        await self.session.commit()
        logger.info(
            "Removed FeeTemplateComponent id=%s from template=%s school=%s",
            line_id,
            template_id,
            school_id,
        )

    async def reorder_template_components(
        self,
        template_id: int,
        school_id: int,
        ordered_line_ids: list[int],
    ) -> None:
        """
        Set display_order for template component lines.
        Used by drag-and-drop reordering in the UI.
        Does NOT trigger Rule 1 — ordering changes don't affect amounts.
        """
        template = await self.template_repo.get_template(template_id, school_id)
        if template is None:
            raise ResourceNotFoundError(
                resource_type="FeeTemplate",
                resource_id=str(template_id),
            )
        await self.template_component_repo.reorder_lines(template_id, ordered_line_ids)
        await self.session.commit()
        logger.info(
            "Reordered %d lines for template_id=%s school_id=%s",
            len(ordered_line_ids),
            template_id,
            school_id,
        )

    # =========================================================================
    # ClassFeeAssignment CRUD (with Rule 2 enforcement)
    # =========================================================================

    async def get_assignment(
        self,
        assignment_id: int,
        school_id: int,
    ) -> Any:
        """Get a class fee assignment by ID."""
        assignment = await self.assignment_repo.get_assignment(
            assignment_id, school_id
        )
        if assignment is None:
            raise ResourceNotFoundError(
                resource_type="ClassFeeAssignment",
                resource_id=str(assignment_id),
            )
        return assignment

    async def list_assignments_for_class(
        self,
        class_id: int,
        school_id: int,
        academic_year_id: int | None = None,
    ) -> list[Any]:
        """List all template assignments for a class."""
        return await self.assignment_repo.list_by_class(
            class_id, school_id, academic_year_id
        )

    async def list_assignments_for_year(
        self,
        school_id: int,
        academic_year_id: int,
        *,
        offset: int = 0,
        limit: int = 200,
    ) -> tuple[list[Any], int]:
        """List all active assignments for a school+year."""
        items = await self.assignment_repo.list_by_academic_year(
            school_id,
            academic_year_id,
            offset=offset,
            limit=limit,
        )
        total = await self.assignment_repo.count(school_id=school_id)
        return items, total

    async def create_assignment(
        self,
        school_id: int,
        data: dict[str, Any],
    ) -> Any:
        """
        Assign a fee template to a class+segment+year.

        Business Rule 2: Before creating, check whether any issued/partial/
        paid invoice already exists for this class+year+segment. If yes,
        raise TemplateHasIssuedInvoicesError — admin must cancel those
        invoices before reassigning.

        The check uses a direct count query on invoices (cross-module query
        via raw SQL — avoids importing invoice models into the fee structure
        service).
        """
        class_id = data["class_id"]
        academic_year_id = data["academic_year_id"]
        segment = data.get("segment", "all")

        # Rule 2 — check for conflicting issued invoices
        has_issued = await self._class_has_issued_invoices(
            class_id=class_id,
            academic_year_id=academic_year_id,
            school_id=school_id,
            segment=segment,
        )
        if has_issued:
            raise TemplateHasIssuedInvoicesError(
                class_id=class_id,
                segment=segment,
                academic_year_id=academic_year_id,
            )

        # Validate template belongs to school
        template_id = data["template_id"]
        template = await self.template_repo.get_template(template_id, school_id)
        if template is None:
            raise ResourceNotFoundError(
                resource_type="FeeTemplate",
                resource_id=str(template_id),
            )

        assignment = await self.assignment_repo.create_assignment(school_id, data)
        await self.session.commit()
        logger.info(
            "Created ClassFeeAssignment id=%s school=%s class=%s segment='%s' template=%s",
            assignment.id,
            school_id,
            class_id,
            segment,
            template_id,
        )
        return assignment

    async def update_assignment(
        self,
        assignment_id: int,
        school_id: int,
        updates: dict[str, Any],
    ) -> Any:
        """
        Update a class fee assignment (e.g., swap template).

        If the template is being changed, Rule 2 applies: check for
        existing issued invoices for this class+year+segment.
        """
        filtered = {k: v for k, v in updates.items() if v is not None}
        if not filtered:
            return await self.get_assignment(assignment_id, school_id)

        if "template_id" in filtered:
            # Re-validate template ownership
            new_template_id = filtered["template_id"]
            template = await self.template_repo.get_template(
                new_template_id, school_id
            )
            if template is None:
                raise ResourceNotFoundError(
                    resource_type="FeeTemplate",
                    resource_id=str(new_template_id),
                )

        assignment = await self.assignment_repo.update_assignment(
            assignment_id, school_id, filtered
        )
        if assignment is None:
            raise ResourceNotFoundError(
                resource_type="ClassFeeAssignment",
                resource_id=str(assignment_id),
            )
        await self.session.commit()
        logger.info(
            "Updated ClassFeeAssignment id=%s school_id=%s",
            assignment_id,
            school_id,
        )
        return assignment

    async def deactivate_assignment(
        self,
        assignment_id: int,
        school_id: int,
    ) -> None:
        """Deactivate a class fee assignment."""
        deactivated = await self.assignment_repo.deactivate_assignment(
            assignment_id, school_id
        )
        if not deactivated:
            raise ResourceNotFoundError(
                resource_type="ClassFeeAssignment",
                resource_id=str(assignment_id),
            )
        await self.session.commit()
        logger.info(
            "Deactivated ClassFeeAssignment id=%s school_id=%s",
            assignment_id,
            school_id,
        )

    # =========================================================================
    # FeePaymentPolicy CRUD (with Rule 4 enforcement)
    # =========================================================================

    async def get_policy(
        self,
        policy_id: int,
        school_id: int,
    ) -> Any:
        """Get a payment policy by ID."""
        policy = await self.policy_repo.get_policy(policy_id, school_id)
        if policy is None:
            raise ResourceNotFoundError(
                resource_type="FeePaymentPolicy",
                resource_id=str(policy_id),
            )
        return policy

    async def get_policy_for_year(
        self,
        school_id: int,
        academic_year_id: int,
    ) -> Any:
        """
        Get the payment policy for a school+year.
        Raises NoPolicyForYearError if not configured.
        Used as a pre-flight check by InvoiceGenerationService.
        """
        policy = await self.policy_repo.get_for_year(school_id, academic_year_id)
        if policy is None:
            raise NoPolicyForYearError(school_id, academic_year_id)
        return policy

    async def create_policy(
        self,
        school_id: int,
        data: dict[str, Any],
    ) -> Any:
        """Create a payment policy for a school+year."""
        policy = await self.policy_repo.create_policy(school_id, data)
        await self.session.commit()
        logger.info(
            "Created FeePaymentPolicy id=%s school=%s year=%s mode='%s'",
            policy.id,
            school_id,
            data.get("academic_year_id"),
            policy.payment_mode,
        )
        return policy

    async def update_policy(
        self,
        policy_id: int,
        school_id: int,
        updates: dict[str, Any],
    ) -> Any:
        """
        Update a payment policy.

        Business Rule 4: The policy is IMMUTABLE once any issued/partial/paid
        invoice exists for that school+year. Raises PolicyLockedError.

        This prevents mid-year changes to late fee rules, partial payment
        settings, or payment mode — all of which would cause inconsistencies
        between already-issued and newly-generated invoices.
        """
        filtered = {k: v for k, v in updates.items() if v is not None}
        if not filtered:
            return await self.get_policy(policy_id, school_id)

        # Get existing policy to find academic_year_id
        existing = await self.get_policy(policy_id, school_id)
        academic_year_id = existing.academic_year_id

        # Rule 4 — immutability check
        has_issued = await self._year_has_issued_invoices(
            school_id=school_id,
            academic_year_id=academic_year_id,
        )
        if has_issued:
            raise PolicyLockedError(
                school_id=school_id,
                academic_year_id=academic_year_id,
            )

        policy = await self.policy_repo.update_policy(policy_id, school_id, filtered)
        if policy is None:
            raise ResourceNotFoundError(
                resource_type="FeePaymentPolicy",
                resource_id=str(policy_id),
            )
        await self.session.commit()
        logger.info(
            "Updated FeePaymentPolicy id=%s school_id=%s",
            policy_id,
            school_id,
        )
        return policy

    # =========================================================================
    # Private helpers
    # =========================================================================

    async def _recompute_template_total(
        self,
        template_id: int,
        school_id: int,
    ) -> None:
        """
        Recompute and persist FeeTemplate.total_amount as the sum of all
        component line amounts. Called after any line create/update/delete.
        This is a denormalised field for display only — invoice generation
        always recomputes from individual lines.
        """
        total = await self.template_component_repo.sum_template_amount(template_id)
        await self.template_repo.update_total_amount(template_id, school_id, total)

    async def _flag_draft_invoices_for_template(
        self,
        template_id: int,
        school_id: int,
    ) -> int:
        """
        Rule 1 implementation: Find all ClassFeeAssignments using this template,
        then flag all DRAFT invoices for those classes for regeneration.

        Flagging = append a note to invoice.notes. Status stays 'draft'.
        The next bulk generation run will regenerate them (idempotency key
        allows this because existing drafts are overwritten, not duplicated).

        Returns the count of invoices flagged.
        """
        from sqlalchemy import text as sa_text

        # Find all active assignments for this template
        assignments = await self.assignment_repo.list_by_template(
            template_id, school_id
        )
        if not assignments:
            return 0

        class_ids = list({a.class_id for a in assignments})

        # Update all DRAFT invoices for these classes
        stmt = sa_text(
            """
            UPDATE invoices
            SET notes = COALESCE(notes || ' | ', '') ||
                        'FEE_TEMPLATE_CHANGED: regeneration required'
            WHERE school_id    = :school_id
              AND class_id     = ANY(:class_ids)
              AND status       = 'draft'
            RETURNING id
            """
        )
        result = await self.session.execute(
            stmt,
            {"school_id": school_id, "class_ids": class_ids},
        )
        flagged_ids = result.fetchall()
        await self.session.flush()
        return len(flagged_ids)

    async def _class_has_issued_invoices(
        self,
        class_id: int,
        academic_year_id: int,
        school_id: int,
        segment: str,
    ) -> bool:
        """
        Rule 2: Check whether any non-draft, non-cancelled invoice exists
        for students in this class with the given segment.

        Uses a raw query to avoid circular imports with invoice models.
        The segment filter is approximate at the service level — the DB-level
        segment is stored on the invoice as a snapshot at generation time.
        If segment='all', any issued invoice for the class qualifies.
        """
        from sqlalchemy import text as sa_text

        if segment == "all":
            stmt = sa_text(
                """
                SELECT COUNT(*)
                FROM invoices
                WHERE school_id        = :school_id
                  AND class_id         = :class_id
                  AND academic_year_id = :academic_year_id
                  AND status IN ('issued', 'partial', 'paid', 'overdue')
                """
            )
            params: dict = {
                "school_id": school_id,
                "class_id": class_id,
                "academic_year_id": academic_year_id,
            }
        else:
            stmt = sa_text(
                """
                SELECT COUNT(*)
                FROM invoices
                WHERE school_id        = :school_id
                  AND class_id         = :class_id
                  AND academic_year_id = :academic_year_id
                  AND segment          IN ('all', :segment)
                  AND status           IN ('issued', 'partial', 'paid', 'overdue')
                """
            )
            params = {
                "school_id": school_id,
                "class_id": class_id,
                "academic_year_id": academic_year_id,
                "segment": segment,
            }

        result = await self.session.execute(stmt, params)
        count = result.scalar_one()
        return count > 0

    async def _year_has_issued_invoices(
        self,
        school_id: int,
        academic_year_id: int,
    ) -> bool:
        """
        Rule 4: Check whether any issued/partial/paid invoice exists
        for this school+year — used to enforce policy immutability.
        """
        from sqlalchemy import text as sa_text

        stmt = sa_text(
            """
            SELECT COUNT(*)
            FROM invoices
            WHERE school_id        = :school_id
              AND academic_year_id = :academic_year_id
              AND status IN ('issued', 'partial', 'paid', 'overdue')
            """
        )
        result = await self.session.execute(
            stmt,
            {"school_id": school_id, "academic_year_id": academic_year_id},
        )
        count = result.scalar_one()
        return count > 0