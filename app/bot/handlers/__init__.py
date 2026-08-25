"""Bot message and command handlers."""

import logging

from aiogram import Dispatcher

from app.bot.handlers.admin import router as admin_router
from app.bot.handlers.document_summary import router as document_summary_router
from app.bot.handlers.document_translation import router as document_translation_router
from app.bot.handlers.errors import register_error_handler
from app.bot.handlers.language import router as language_router
from app.bot.handlers.menu import router as menu_router
from app.bot.handlers.start import router as start_router
from app.bot.handlers.summary import router as summary_router
from app.bot.handlers.transcription import router as transcription_router
from app.bot.handlers.translation import router as translation_router

logger = logging.getLogger(__name__)


def register_handlers(dispatcher: Dispatcher) -> None:
    """Attach all routers to the dispatcher."""
    register_error_handler(dispatcher)
    routers = (
        start_router,
        admin_router,
        transcription_router,
        document_translation_router,
        translation_router,
        document_summary_router,
        summary_router,
        language_router,
        menu_router,
    )
    for router in routers:
        dispatcher.include_router(router)
        logger.debug("router_registered name=%s", router.name)
    logger.info("routers_registered count=%s", len(routers))
