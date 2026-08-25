"""Dispatcher middlewares for operation ids and FSM diagnostics."""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable
from typing import Any

from aiogram import Dispatcher
from aiogram.dispatcher.middlewares.base import BaseMiddleware
from aiogram.fsm.context import FSMContext
from aiogram.types import TelegramObject

from app.logging_config import bind_operation_id, new_operation_id

logger = logging.getLogger(__name__)


class OperationIdMiddleware(BaseMiddleware):
    """Bind a short operation id for the lifetime of one Telegram update."""

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        operation_id = new_operation_id()
        bind_operation_id(operation_id)
        data["operation_id"] = operation_id
        state: FSMContext | None = data.get("state")
        before = await state.get_state() if state is not None else None
        logger.debug(
            "update_received event=%s fsm_state=%s",
            type(event).__name__,
            before,
        )
        result = await handler(event, data)
        after = await state.get_state() if state is not None else None
        if before != after:
            logger.debug("fsm_transition from=%s to=%s", before, after)
        return result


def register_middlewares(dispatcher: Dispatcher) -> None:
    """Attach logging middlewares to the dispatcher."""
    dispatcher.update.outer_middleware(OperationIdMiddleware())
    logger.debug("middleware_registered name=OperationIdMiddleware")
