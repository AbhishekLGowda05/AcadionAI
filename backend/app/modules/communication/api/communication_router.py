from fastapi import APIRouter

from .announcement_router import router as announcement_router
from .reaction_router import router as reaction_router
from .ticket_router import router as ticket_router
from .ticket_message_router import router as ticket_message_router
from .ticket_participant_router import router as ticket_participant_router

router = APIRouter()

router.include_router(announcement_router, prefix="/announcements")
router.include_router(reaction_router, prefix="/announcements")
router.include_router(ticket_router, prefix="/tickets")
router.include_router(ticket_message_router, prefix="/tickets")
router.include_router(ticket_participant_router, prefix="/tickets")