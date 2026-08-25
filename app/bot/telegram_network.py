"""Telegram HTTP session helpers for flaky Windows DNS."""

from __future__ import annotations

import asyncio
import logging
import socket
from typing import Any

from aiohttp import ClientSession
from aiohttp.abc import ResolveResult
from aiohttp.resolver import ThreadedResolver
from aiogram import Bot, Dispatcher
from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.exceptions import TelegramNetworkError

logger = logging.getLogger(__name__)

DEFAULT_DNS_ATTEMPTS = 4
DEFAULT_DNS_DELAY_SECONDS = 0.4
DEFAULT_DNS_LOOKUP_TIMEOUT = 3.0
DEFAULT_POLLING_ATTEMPTS = 5
DEFAULT_POLLING_DELAY_SECONDS = 2.0


class RetryingResolver(ThreadedResolver):
    """Retry getaddrinfo and fall back without AI_ADDRCONFIG on Windows DNS glitches."""

    def __init__(
        self,
        *,
        attempts: int = DEFAULT_DNS_ATTEMPTS,
        delay_seconds: float = DEFAULT_DNS_DELAY_SECONDS,
        lookup_timeout: float = DEFAULT_DNS_LOOKUP_TIMEOUT,
    ) -> None:
        super().__init__()
        self._attempts = max(1, attempts)
        self._delay_seconds = max(0.0, delay_seconds)
        self._lookup_timeout = max(0.2, lookup_timeout)

    async def resolve(
        self,
        host: str,
        port: int = 0,
        family: socket.AddressFamily = socket.AF_INET,
    ) -> list[ResolveResult]:
        last_error: BaseException | None = None
        for attempt in range(1, self._attempts + 1):
            try:
                return await asyncio.wait_for(
                    super().resolve(host, port, family),
                    timeout=self._lookup_timeout,
                )
            except (TimeoutError, OSError) as exc:
                last_error = exc
                logger.warning(
                    "scenario=system action=dns_retry attempt=%s attempts=%s error_type=%s",
                    attempt,
                    self._attempts,
                    type(exc).__name__,
                )
                if attempt >= self._attempts:
                    break
                await asyncio.sleep(self._delay_seconds * attempt)
        try:
            return await asyncio.wait_for(
                self._resolve_without_addrconfig(host, port, family),
                timeout=self._lookup_timeout,
            )
        except (TimeoutError, OSError) as exc:
            last_error = exc
        if last_error is not None:
            raise last_error
        raise socket.gaierror(socket.EAI_NONAME, "getaddrinfo failed")

    async def _resolve_without_addrconfig(
        self,
        host: str,
        port: int,
        family: socket.AddressFamily,
    ) -> list[ResolveResult]:
        infos = await self._loop.getaddrinfo(
            host,
            port,
            type=socket.SOCK_STREAM,
            family=family,
            flags=0,
        )
        hosts: list[Any] = []
        for item_family, _type, proto, _canonname, address in infos:
            if item_family != socket.AF_INET:
                continue
            resolved_host, resolved_port = address
            hosts.append(
                ResolveResult(
                    hostname=host,
                    host=resolved_host,
                    port=resolved_port,
                    family=item_family,
                    proto=proto,
                    flags=socket.AI_NUMERICHOST | socket.AI_NUMERICSERV,
                )
            )
        if not hosts:
            raise socket.gaierror(socket.EAI_NONAME, "getaddrinfo failed")
        logger.warning("scenario=system action=dns_fallback_no_addrconfig")
        return hosts


class TelegramAiohttpSession(AiohttpSession):
    """Aiohttp session that prefers IPv4 and retries DNS lookups."""

    def __init__(
        self,
        *,
        dns_attempts: int = DEFAULT_DNS_ATTEMPTS,
        dns_delay_seconds: float = DEFAULT_DNS_DELAY_SECONDS,
        **kwargs: Any,
    ) -> None:
        super().__init__(**kwargs)
        self._dns_attempts = dns_attempts
        self._dns_delay_seconds = dns_delay_seconds
        self._connector_init["family"] = socket.AF_INET
        self._connector_init["ttl_dns_cache"] = 30

    async def create_session(self) -> ClientSession:
        if self._session is None or self._session.closed or self._should_reset_connector:
            self._connector_init["resolver"] = RetryingResolver(
                attempts=self._dns_attempts,
                delay_seconds=self._dns_delay_seconds,
            )
        return await super().create_session()


def _network_error_kind(exc: BaseException) -> str:
    """Map a Telegram network failure to a safe label. Never includes URLs or tokens."""
    cause = exc.__cause__
    names = " ".join(
        part
        for part in (
            type(exc).__name__,
            type(cause).__name__ if cause is not None else "",
            str(exc),
        )
        if part
    ).lower()
    if "getaddrinfo" in names or "dns" in names:
        return "dns"
    if "timeout" in names:
        return "timeout"
    if "disconnect" in names:
        return "disconnect"
    if "connect" in names:
        return "connect"
    return "network"


def create_bot(token: str) -> Bot:
    """Create a Bot with a DNS-resilient HTTP session."""
    return Bot(token=token, session=TelegramAiohttpSession())


async def start_polling_with_retry(
    dispatcher: Dispatcher,
    bot: Bot,
    *,
    attempts: int = DEFAULT_POLLING_ATTEMPTS,
    delay_seconds: float = DEFAULT_POLLING_DELAY_SECONDS,
) -> None:
    """Start polling and retry transient Telegram DNS/network errors."""
    last_error: BaseException | None = None
    for attempt in range(1, max(1, attempts) + 1):
        try:
            await dispatcher.start_polling(bot)
            return
        except asyncio.CancelledError:
            raise
        except TelegramNetworkError as exc:
            last_error = exc
            logger.warning(
                "scenario=system action=polling_retry attempt=%s attempts=%s "
                "error_type=%s network_kind=%s",
                attempt,
                attempts,
                type(exc).__name__,
                _network_error_kind(exc),
            )
            if attempt >= attempts:
                break
            await asyncio.sleep(max(0.0, delay_seconds) * attempt)
    logger.critical(
        "polling_failed reason=telegram_unreachable attempts=%s",
        attempts,
    )
    raise SystemExit(1) from last_error
