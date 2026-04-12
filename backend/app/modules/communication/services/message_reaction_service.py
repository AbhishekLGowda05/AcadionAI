"""
Communication Module — MessageReaction Service
===============================================

MessageReactionService orchestrates all business logic for emoji reactions
on announcements.

Responsibilities:
    - Enforce school-scoped access on every operation
    - Prevent duplicate reactions (UNIQUE per user per announcement)
    - Delegate all SQL to MessageReactionRepository and AnnouncementRepository
    - Own the transaction boundary (commit after successful mutation)
    - Return Pydantic response schemas — never ORM instances

Reaction counter:
    reaction_count on the announcements table is maintained by a DB trigger.
    This service never touches that counter directly — the trigger fires on
    INSERT and DELETE of message_reactions rows automatically.

Upsert semantics:
    Adding a reaction when one already exists for this user performs an UPDATE
    (emoji change), not delete + insert. This preserves the trigger's count
    accuracy — the trigger only fires on INSERT/DELETE, not UPDATE.
"""

from __future__ import annotations

from app.core.exceptions import ResourceNotFoundError
from app.core.logging import get_logger
from app.modules.communication.repositories.announcement_repository import (
    AnnouncementRepository,
)
from app.modules.communication.repositories.message_reaction_repository import (
    MessageReactionRepository,
)
from app.modules.communication.schemas.message_reaction import ReactionResponse

logger = get_logger(__name__)


class MessageReactionService:

    def __init__(self, session) -> None:
        self.session = session
        self.repo = MessageReactionRepository(session)
        self.announcement_repo = AnnouncementRepository(session)

    # ------------------------------------------------------------------
    # Add or change reaction
    # ------------------------------------------------------------------

    async def add_reaction(
        self,
        announcement_id: int,
        reaction: str,
        user_id: str,
        school_id: int,
    ) -> ReactionResponse:
        """
        Add a new reaction or change an existing one on an announcement.

        If the user has already reacted with a different emoji, the existing
        reaction row is updated in place (UPDATE, not delete + insert) so the
        DB trigger does not double-count the reaction_count.

        If the user submits the same emoji they have already reacted with,
        the UPDATE is a no-op at the DB level — the row is returned unchanged.

        Validates that the announcement exists and belongs to the school
        before writing any reaction row.
        """
        sid = int(school_id)

        logger.info(
            "Adding reaction: announcement_id=%s user_id=%s reaction=%r school_id=%s",
            announcement_id,
            user_id,
            reaction,
            sid,
        )

        # Validate announcement ownership before writing reaction
        announcement = await self.announcement_repo.get_announcement_by_id(
            announcement_id,
            sid,
        )

        if announcement is None:
            raise ResourceNotFoundError(
                resource_type="Announcement",
                resource_id=str(announcement_id),
            )

        instance = await self.repo.add_or_update_reaction(
            message_id=announcement_id,
            user_id=user_id,
            reaction=reaction,
            school_id=sid,
        )
        await self.session.commit()

        logger.info(
            "Reaction saved: id=%s announcement_id=%s user_id=%s reaction=%r",
            instance.id,
            announcement_id,
            user_id,
            reaction,
        )

        return ReactionResponse.model_validate(instance)

    # ------------------------------------------------------------------
    # Remove reaction
    # ------------------------------------------------------------------

    async def remove_reaction(
        self,
        announcement_id: int,
        user_id: str,
        school_id: int,
    ) -> None:
        """
        Remove the authenticated user's reaction from an announcement.

        Validates that the announcement exists and belongs to the school
        before attempting the delete. If the user has no reaction on this
        announcement, raises ResourceNotFoundError — the caller surfaces
        this as a 404 so the client knows the DELETE was a no-op.
        """
        sid = int(school_id)

        logger.info(
            "Removing reaction: announcement_id=%s user_id=%s school_id=%s",
            announcement_id,
            user_id,
            sid,
        )

        # Validate announcement ownership
        announcement = await self.announcement_repo.get_announcement_by_id(
            announcement_id,
            sid,
        )

        if announcement is None:
            raise ResourceNotFoundError(
                resource_type="Announcement",
                resource_id=str(announcement_id),
            )

        deleted = await self.repo.remove_reaction(
            message_id=announcement_id,
            user_id=user_id,
            school_id=sid,
        )

        if not deleted:
            raise ResourceNotFoundError(
                resource_type="MessageReaction",
                resource_id=f"announcement={announcement_id} user={user_id}",
            )

        await self.session.commit()

        logger.info(
            "Reaction removed: announcement_id=%s user_id=%s",
            announcement_id,
            user_id,
        )

    # ------------------------------------------------------------------
    # List reactions for an announcement
    # ------------------------------------------------------------------

    async def get_reactions(
        self,
        announcement_id: int,
        school_id: int,
    ) -> list[ReactionResponse]:
        """
        Return all reactions for an announcement.

        Validates announcement ownership before querying reactions so
        a caller cannot enumerate reactions on another school's announcement
        by guessing its ID.
        """
        sid = int(school_id)

        logger.info(
            "Fetching reactions: announcement_id=%s school_id=%s",
            announcement_id,
            sid,
        )

        announcement = await self.announcement_repo.get_announcement_by_id(
            announcement_id,
            sid,
        )

        if announcement is None:
            raise ResourceNotFoundError(
                resource_type="Announcement",
                resource_id=str(announcement_id),
            )

        instances = await self.repo.get_reactions_for_message(
            message_id=announcement_id,
            school_id=sid,
        )

        return [ReactionResponse.model_validate(r) for r in instances]