"""
Communication Module — MessageReaction Repository
==================================================

MessageReactionRepository — upsert, remove, and list reactions

Critical rules:
    - All queries scoped by school_id (multi-tenancy, non-negotiable)
    - Upsert uses SELECT-then-UPDATE-or-INSERT to avoid IntegrityError
      from the UNIQUE(message_id, user_id) DB constraint
    - reaction_count on announcements is maintained by a DB trigger —
      this repository never touches that counter directly
    - No business logic, no permission checks
    - Flush only — service layer owns commit/rollback
"""

from __future__ import annotations

from sqlalchemy import delete, select

from app.modules.communication.models.message_reaction import MessageReaction


class MessageReactionRepository:

    def __init__(self, session) -> None:
        self.session = session

    # ------------------------------------------------------------------
    # Write methods
    # ------------------------------------------------------------------

    async def add_or_update_reaction(
        self,
        message_id: int,
        user_id: str,
        reaction: str,
        school_id: int,
    ) -> MessageReaction:
        """
        Add a new reaction or update an existing one.

        Uses SELECT-first to respect the UNIQUE(message_id, user_id)
        DB constraint without relying on exception handling:

            - Existing row found → UPDATE reaction emoji in place.
              UPDATE preserves the row id, which keeps the DB trigger
              for announcements.reaction_count correct.
            - No existing row → INSERT new reaction.

        Returns the final ORM instance (inserted or updated).
        """
        # Check for existing reaction from this user on this message
        stmt = select(MessageReaction).where(
            MessageReaction.message_id == message_id,
            MessageReaction.user_id == user_id,
            MessageReaction.school_id == school_id,
        )
        result = await self.session.execute(stmt)
        existing = result.scalar_one_or_none()

        if existing is not None:
            # UPDATE — change emoji, preserve row identity for trigger
            existing.reaction = reaction
            await self.session.flush()
            return existing

        # INSERT — first reaction from this user on this message
        instance = MessageReaction(
            message_id=message_id,
            user_id=user_id,
            reaction=reaction,
            school_id=school_id,
        )
        self.session.add(instance)
        await self.session.flush()
        await self.session.refresh(instance)
        return instance

    async def remove_reaction(
        self,
        message_id: int,
        user_id: str,
        school_id: int,
    ) -> bool:
        """
        Delete the reaction for this user on this message.

        Returns True if a row was deleted, False if no reaction existed.
        The DB trigger handles decrementing announcements.reaction_count.
        """
        stmt = delete(MessageReaction).where(
            MessageReaction.message_id == message_id,
            MessageReaction.user_id == user_id,
            MessageReaction.school_id == school_id,
        )
        result = await self.session.execute(stmt)
        await self.session.flush()
        return result.rowcount > 0

    # ------------------------------------------------------------------
    # Read methods
    # ------------------------------------------------------------------

    async def get_reactions_for_message(
        self,
        message_id: int,
        school_id: int,
    ) -> list[MessageReaction]:
        """
        Fetch all reactions for a given announcement (message_id).

        Used by the announcement detail endpoint to render the
        per-emoji breakdown (e.g. 👍 × 12, ❤️ × 5).

        Ordered by created_at ascending so the first reactor appears first.
        """
        stmt = (
            select(MessageReaction)
            .where(
                MessageReaction.message_id == message_id,
                MessageReaction.school_id == school_id,
            )
            .order_by(MessageReaction.created_at.asc())
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def get_user_reaction(
        self,
        message_id: int,
        user_id: str,
        school_id: int,
    ) -> MessageReaction | None:
        """
        Fetch the current user's reaction on a specific announcement.

        Used by the service layer to include the caller's own reaction
        in the announcement detail response (so the frontend can
        highlight the active emoji button).

        Returns None if the user has not reacted.
        """
        stmt = select(MessageReaction).where(
            MessageReaction.message_id == message_id,
            MessageReaction.user_id == user_id,
            MessageReaction.school_id == school_id,
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()