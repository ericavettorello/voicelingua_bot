"""Tests for Telegram DNS retries. No live Telegram or OpenAI calls."""

from __future__ import annotations

import asyncio
import socket
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from aiogram.exceptions import TelegramNetworkError

from app.bot.telegram_network import (
    RetryingResolver,
    TelegramAiohttpSession,
    create_bot,
    start_polling_with_retry,
)


def test_resolver_retries_transient_getaddrinfo_failure() -> None:
    calls = {"n": 0}

    async def fake_getaddrinfo(*args: object, **kwargs: object):
        calls["n"] += 1
        if calls["n"] == 1:
            raise socket.gaierror(11001, "getaddrinfo failed")
        return [(socket.AF_INET, socket.SOCK_STREAM, 0, "", ("149.154.166.110", 443))]

    async def run() -> None:
        resolver = RetryingResolver(attempts=3, delay_seconds=0)
        resolver._loop.getaddrinfo = fake_getaddrinfo  # type: ignore[method-assign]
        result = await resolver.resolve("api.telegram.org", 443)
        await resolver.close()
        assert result[0]["host"] == "149.154.166.110"
        assert calls["n"] == 2

    asyncio.run(run())


def test_resolver_falls_back_without_addrconfig() -> None:
    calls = {"n": 0}

    async def fake_getaddrinfo(*args: object, **kwargs: object):
        calls["n"] += 1
        flags = kwargs.get("flags", args[4] if len(args) > 4 else None)
        if flags:
            raise socket.gaierror(11001, "getaddrinfo failed")
        return [(socket.AF_INET, socket.SOCK_STREAM, 0, "", ("149.154.166.110", 443))]

    async def run() -> None:
        resolver = RetryingResolver(attempts=2, delay_seconds=0)
        resolver._loop.getaddrinfo = fake_getaddrinfo  # type: ignore[method-assign]
        result = await resolver.resolve("api.telegram.org", 443)
        await resolver.close()
        assert result[0]["host"] == "149.154.166.110"
        assert calls["n"] >= 3

    asyncio.run(run())


def test_polling_retries_then_starts() -> None:
    dispatcher = SimpleNamespace(
        start_polling=AsyncMock(
            side_effect=[TelegramNetworkError(method=None, message="dns"), None]
        )
    )
    bot = SimpleNamespace()

    async def run() -> None:
        await start_polling_with_retry(
            dispatcher,  # type: ignore[arg-type]
            bot,  # type: ignore[arg-type]
            attempts=3,
            delay_seconds=0,
        )

    asyncio.run(run())
    assert dispatcher.start_polling.await_count == 2


def test_polling_gives_up_after_retries() -> None:
    dispatcher = SimpleNamespace(
        start_polling=AsyncMock(
            side_effect=TelegramNetworkError(method=None, message="dns")
        )
    )

    async def run() -> None:
        await start_polling_with_retry(
            dispatcher,  # type: ignore[arg-type]
            SimpleNamespace(),  # type: ignore[arg-type]
            attempts=3,
            delay_seconds=0,
        )

    with pytest.raises(SystemExit) as error:
        asyncio.run(run())
    assert error.value.code == 1
    assert dispatcher.start_polling.await_count == 3


def test_resolver_retries_after_lookup_timeout() -> None:
    calls = {"n": 0}

    async def fake_getaddrinfo(*args: object, **kwargs: object):
        calls["n"] += 1
        flags = kwargs.get("flags", args[4] if len(args) > 4 else None)
        if flags:
            await asyncio.sleep(1)
            raise socket.gaierror(11001, "getaddrinfo failed")
        return [(socket.AF_INET, socket.SOCK_STREAM, 0, "", ("149.154.166.110", 443))]

    async def run() -> None:
        resolver = RetryingResolver(attempts=1, delay_seconds=0, lookup_timeout=0.05)
        resolver._loop.getaddrinfo = fake_getaddrinfo  # type: ignore[method-assign]
        result = await resolver.resolve("api.telegram.org", 443)
        await resolver.close()
        assert result[0]["host"] == "149.154.166.110"

    asyncio.run(run())


def test_network_error_kind_timeout() -> None:
    from app.bot.telegram_network import _network_error_kind

    error = TelegramNetworkError(method=None, message="Request timeout error")
    assert _network_error_kind(error) == "timeout"


def test_create_bot_uses_ipv4_session() -> None:
    bot = create_bot("123456:TEST")
    try:
        assert isinstance(bot.session, TelegramAiohttpSession)
        assert bot.session._connector_init["family"] == socket.AF_INET
    finally:
        asyncio.run(bot.session.close())
