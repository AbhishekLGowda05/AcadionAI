"""
Base Repository — Abstract CRUD Foundation

Provides a generic, reusable data-access layer that all concrete
repositories can extend.  Eliminates repetitive boilerplate for:

- Single-record retrieval (``get``)
- Paginated listing (``list``)
- Existence checks (``exists``)
- Count queries (``count``)
- Creation with duplicate detection (``create``)
- Update by primary key (``update``)
- Deletion — soft or hard (``delete``)
- Bulk create / update helpers

**Soft-delete awareness**
    Models that include ``SoftDeleteMixin`` (``is_deleted`` / ``deleted_at``
    columns) are automatically excluded from queries unless the caller
    explicitly passes ``include_deleted=True``.

**Standardised error translation**
    ``IntegrityError`` from the database layer is caught and re-raised as
    ``DuplicateResourceError`` — a domain exception that the service and
    API layers can handle cleanly.

**Transaction discipline**
    All mutations use ``session.flush()`` — the service layer owns the
    ``commit`` / ``rollback`` boundary.

Usage::

    from app.db.base_repository import BaseRepository

    class StudentRepository(BaseRepository[Student]):
        model = Student
        pk_field = "id"
        school_id_field = "school_id"      # enables multi-tenant filtering
        supports_soft_delete = True         # model has SoftDeleteMixin

        # … add domain-specific query methods …
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, Generic, TypeVar

from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError

from app.core.exceptions import DuplicateResourceError

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession
    from sqlalchemy.sql import Select

# Generic type for the ORM model class
ModelT = TypeVar("ModelT")


class BaseRepository(Generic[ModelT]):
    """
    Async generic base repository.

    Class attributes (override in subclasses)
    ------------------------------------------
    model : type[ModelT]
        The SQLAlchemy ORM model class.
    pk_field : str
        Name of the primary-key column (default ``"id"``).
    school_id_field : str | None
        Name of the ``school_id`` column for multi-tenant filtering.
        Set to ``None`` for global (non-tenant-scoped) tables.
    supports_soft_delete : bool
        ``True`` if the model includes ``SoftDeleteMixin``
        (``is_deleted`` / ``deleted_at``).
    default_order_field : str
        Column name for default ordering in ``list`` queries.
        Defaults to ``"created_at"``.
    default_order_desc : bool
        ``True`` to sort descending (newest first).  Default ``True``.
    """

    model: type[ModelT]
    pk_field: str = "id"
    school_id_field: str | None = None
    supports_soft_delete: bool = False
    default_order_field: str = "created_at"
    default_order_desc: bool = True

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _pk_column(self):
        """Return the SQLAlchemy column for the primary key."""
        return getattr(self.model, self.pk_field)

    def _base_query(
        self,
        include_deleted: bool = False,
    ) -> Select:
        """
        Build a base SELECT with optional soft-delete filter.

        Args:
            include_deleted: If ``False`` (default) and the model supports
                soft-delete, adds ``WHERE is_deleted = false``.

        Returns:
            SQLAlchemy ``Select`` statement.
        """
        stmt = select(self.model)
        if self.supports_soft_delete and not include_deleted:
            stmt = stmt.where(self.model.is_deleted.is_(False))
        return stmt

    def _apply_school_filter(
        self,
        stmt: Select,
        school_id: int | None,
    ) -> Select:
        """
        Apply ``school_id`` filter if the model is tenant-scoped.

        Args:
            stmt: Existing statement.
            school_id: Tenant isolation key.

        Returns:
            Statement with school filter applied (no-op for global tables).
        """
        if self.school_id_field is not None and school_id is not None:
            col = getattr(self.model, self.school_id_field)
            stmt = stmt.where(col == school_id)
        return stmt

    def _apply_ordering(
        self,
        stmt: Select,
        order_field: str | None = None,
        order_desc: bool | None = None,
    ) -> Select:
        """
        Apply ORDER BY clause.

        Args:
            stmt: Existing statement.
            order_field: Column name to order by (uses class default if ``None``).
            order_desc: Descending order (uses class default if ``None``).

        Returns:
            Statement with ordering applied.
        """
        field = order_field or self.default_order_field
        desc = order_desc if order_desc is not None else self.default_order_desc
        col = getattr(self.model, field, None)
        if col is not None:
            stmt = stmt.order_by(col.desc() if desc else col.asc())
        return stmt

    def _apply_pagination(
        self,
        stmt: Select,
        limit: int = 50,
        offset: int = 0,
    ) -> Select:
        """Apply LIMIT / OFFSET pagination."""
        return stmt.limit(limit).offset(offset)

    def _translate_integrity_error(
        self,
        exc: IntegrityError,
        resource_type: str | None = None,
        conflicting_field: str | None = None,
    ) -> DuplicateResourceError:
        """
        Translate a database ``IntegrityError`` into a domain exception.

        Args:
            exc: The caught ``IntegrityError``.
            resource_type: Human-readable entity name (e.g. ``"School"``).
            conflicting_field: Hint about which field caused the conflict.

        Returns:
            ``DuplicateResourceError`` ready to be raised.
        """
        name = resource_type or self.model.__name__
        return DuplicateResourceError(
            resource_type=name,
            conflicting_field=conflicting_field,
            details={"original_error": str(exc)},
        )

    # ------------------------------------------------------------------
    # CRUD — Get
    # ------------------------------------------------------------------

    async def get(
        self,
        pk_value: Any,
        *,
        school_id: int | None = None,
        include_deleted: bool = False,
    ) -> ModelT | None:
        """
        Retrieve a single record by primary key.

        Args:
            pk_value: Primary-key value.
            school_id: Tenant isolation key (required for school-scoped models).
            include_deleted: Include soft-deleted rows.

        Returns:
            Model instance or ``None``.
        """
        stmt = self._base_query(include_deleted=include_deleted)
        stmt = stmt.where(self._pk_column() == pk_value)
        stmt = self._apply_school_filter(stmt, school_id)
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    # ------------------------------------------------------------------
    # CRUD — List
    # ------------------------------------------------------------------

    async def list(
        self,
        *,
        school_id: int | None = None,
        limit: int = 50,
        offset: int = 0,
        include_deleted: bool = False,
        filters: dict[str, Any] | None = None,
        order_field: str | None = None,
        order_desc: bool | None = None,
    ) -> list[ModelT]:
        """
        Paginated listing with optional filters.

        Args:
            school_id: Tenant isolation key.
            limit: Maximum rows.
            offset: Rows to skip.
            include_deleted: Include soft-deleted rows.
            filters: ``{column_name: value}`` equality filters.
            order_field: Column to order by.
            order_desc: Descending sort.

        Returns:
            List of model instances.
        """
        stmt = self._base_query(include_deleted=include_deleted)
        stmt = self._apply_school_filter(stmt, school_id)

        if filters:
            for col_name, value in filters.items():
                col = getattr(self.model, col_name, None)
                if col is not None and value is not None:
                    stmt = stmt.where(col == value)

        stmt = self._apply_ordering(stmt, order_field, order_desc)
        stmt = self._apply_pagination(stmt, limit, offset)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    # ------------------------------------------------------------------
    # CRUD — Create
    # ------------------------------------------------------------------

    async def create(
        self,
        data: dict[str, Any],
        *,
        resource_type: str | None = None,
        conflicting_field: str | None = None,
    ) -> ModelT:
        """
        Create a new record.

        Args:
            data: Column → value mapping for the new row.
            resource_type: Entity name for error messages.
            conflicting_field: Hint for duplicate detection errors.

        Returns:
            Newly created model instance.

        Raises:
            DuplicateResourceError: On unique-constraint violation.
        """
        try:
            instance = self.model(**data)
            self.session.add(instance)
            await self.session.flush()
            await self.session.refresh(instance)
            return instance
        except IntegrityError as exc:
            # ✅ ADD THIS DEBUG
            print(f"DEBUG: IntegrityError details: {exc}")
            print(f"DEBUG: Original exception: {exc.orig}")
            await self.session.rollback()
            raise self._translate_integrity_error(
                exc, resource_type, conflicting_field,
            ) from exc

    # ------------------------------------------------------------------
    # CRUD — Update
    # ------------------------------------------------------------------

    async def update(
        self,
        pk_value: Any,
        updates: dict[str, Any],
        *,
        school_id: int | None = None,
        include_deleted: bool = False,
    ) -> ModelT | None:
        """
        Update an existing record by primary key.

        Args:
            pk_value: Primary-key value.
            updates: Column → value mapping of fields to change.
            school_id: Tenant isolation key.
            include_deleted: Allow updating soft-deleted rows.

        Returns:
            Updated model instance, or ``None`` if not found.
        """
        instance = await self.get(
            pk_value, school_id=school_id, include_deleted=include_deleted,
        )
        if instance is None:
            return None

        for key, value in updates.items():
            setattr(instance, key, value)

        await self.session.flush()
        await self.session.refresh(instance)
        return instance

    # ------------------------------------------------------------------
    # CRUD — Delete (soft or hard)
    # ------------------------------------------------------------------

    async def delete(
        self,
        pk_value: Any,
        *,
        school_id: int | None = None,
        hard: bool = False,
    ) -> bool:
        """
        Delete a record.

        For models with ``SoftDeleteMixin``, this performs a soft-delete
        (sets ``is_deleted = True`` and ``deleted_at``).  Pass
        ``hard=True`` to force a physical DELETE.

        Models without soft-delete always perform a hard delete.

        Args:
            pk_value: Primary-key value.
            school_id: Tenant isolation key.
            hard: Force physical deletion.

        Returns:
            ``True`` if a row was deleted, ``False`` if not found.
        """
        if self.supports_soft_delete and not hard:
            # Soft delete
            instance = await self.get(pk_value, school_id=school_id)
            if instance is None:
                return False
            instance.soft_delete()
            await self.session.flush()
            return True

        # Hard delete
        stmt = delete(self.model).where(self._pk_column() == pk_value)
        if self.school_id_field is not None and school_id is not None:
            col = getattr(self.model, self.school_id_field)
            stmt = stmt.where(col == school_id)
        result = await self.session.execute(stmt)
        await self.session.flush()
        return result.rowcount > 0

    # ------------------------------------------------------------------
    # Exists
    # ------------------------------------------------------------------

    async def exists(
        self,
        pk_value: Any,
        *,
        school_id: int | None = None,
        include_deleted: bool = False,
    ) -> bool:
        """
        Check whether a record exists.

        Args:
            pk_value: Primary-key value.
            school_id: Tenant isolation key.
            include_deleted: Include soft-deleted rows.

        Returns:
            ``True`` if the record exists.
        """
        stmt = (
            select(func.count())
            .select_from(self.model)
            .where(self._pk_column() == pk_value)
        )
        if self.supports_soft_delete and not include_deleted:
            stmt = stmt.where(self.model.is_deleted.is_(False))
        if self.school_id_field is not None and school_id is not None:
            col = getattr(self.model, self.school_id_field)
            stmt = stmt.where(col == school_id)
        result = await self.session.execute(stmt)
        return result.scalar_one() > 0

    async def exists_by(
        self,
        *,
        school_id: int | None = None,
        include_deleted: bool = False,
        **filters: Any,
    ) -> bool:
        """
        Check existence by arbitrary column filters.

        Example::

            await repo.exists_by(school_id=1, slug="academics")

        Args:
            school_id: Tenant isolation key.
            include_deleted: Include soft-deleted rows.
            **filters: ``column=value`` equality checks.

        Returns:
            ``True`` if at least one matching record exists.
        """
        stmt = select(func.count()).select_from(self.model)
        if self.supports_soft_delete and not include_deleted:
            stmt = stmt.where(self.model.is_deleted.is_(False))
        if self.school_id_field is not None and school_id is not None:
            col = getattr(self.model, self.school_id_field)
            stmt = stmt.where(col == school_id)
        for col_name, value in filters.items():
            col = getattr(self.model, col_name, None)
            if col is not None:
                stmt = stmt.where(col == value)
        result = await self.session.execute(stmt)
        return result.scalar_one() > 0

    # ------------------------------------------------------------------
    # Count
    # ------------------------------------------------------------------

    async def count(
        self,
        *,
        school_id: int | None = None,
        include_deleted: bool = False,
        filters: dict[str, Any] | None = None,
    ) -> int:
        """
        Count records matching the given criteria.

        Args:
            school_id: Tenant isolation key.
            include_deleted: Include soft-deleted rows.
            filters: ``{column_name: value}`` equality filters.

        Returns:
            Number of matching records.
        """
        stmt = select(func.count()).select_from(self.model)
        if self.supports_soft_delete and not include_deleted:
            stmt = stmt.where(self.model.is_deleted.is_(False))
        stmt = self._apply_school_filter(stmt, school_id)

        if filters:
            for col_name, value in filters.items():
                col = getattr(self.model, col_name, None)
                if col is not None and value is not None:
                    stmt = stmt.where(col == value)

        result = await self.session.execute(stmt)
        return result.scalar_one()

    # ------------------------------------------------------------------
    # Bulk Operations
    # ------------------------------------------------------------------

    async def bulk_create(
        self,
        items: list[dict[str, Any]],
        *,
        resource_type: str | None = None,
    ) -> list[ModelT]:
        """
        Create multiple records in a single flush.

        Args:
            items: List of column → value dicts.
            resource_type: Entity name for error messages.

        Returns:
            List of newly created model instances.

        Raises:
            DuplicateResourceError: If any row violates a unique constraint.
        """
        try:
            instances = [self.model(**data) for data in items]
            self.session.add_all(instances)
            await self.session.flush()
            for inst in instances:
                await self.session.refresh(inst)
            return instances
        except IntegrityError as exc:
            await self.session.rollback()
            raise self._translate_integrity_error(
                exc, resource_type,
            ) from exc

    async def bulk_update(
        self,
        updates: list[dict[str, Any]],
        *,
        school_id: int | None = None,
    ) -> list[ModelT]:
        """
        Update multiple records identified by their primary key.

        Each dict in ``updates`` **must** contain the primary-key field.
        All other keys are treated as column updates.

        Args:
            updates: List of ``{pk_field: …, col: new_value, …}`` dicts.
            school_id: Tenant isolation key (applied to each lookup).

        Returns:
            List of updated model instances (skips records not found).
        """
        results: list[ModelT] = []
        for item in updates:
            pk_value = item.get(self.pk_field)
            if pk_value is None:
                continue
            fields = {k: v for k, v in item.items() if k != self.pk_field}
            updated = await self.update(
                pk_value, fields, school_id=school_id,
            )
            if updated is not None:
                results.append(updated)
        return results
