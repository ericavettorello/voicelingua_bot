"""User repository operations."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import timedelta
from datetime import datetime, timezone

from sqlalchemy import func, select

from app.database.models import User
from app.database.session import get_session_factory
from app.locales.translator import is_supported_language

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class UserExportRow:
    """Read-only user fields allowed in the administrative CSV."""

    telegram_id: int
    interface_language: str
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True)
class UserStatistics:
    """Aggregated user counts without individual Telegram IDs."""

    total_users: int
    new_today: int
    new_last_7_days: int
    new_last_30_days: int
    language_ru: int
    language_en: int
    language_it: int
    first_user_at: datetime | None
    last_user_at: datetime | None


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


async def get_user_by_telegram_id(telegram_id: int) -> User | None:
    """Return a user by Telegram ID, or None if the user does not exist."""
    logger.debug("sqlite_read operation=get_user_by_telegram_id")
    try:
        async with get_session_factory()() as session:
            return await session.get(User, telegram_id)
    except Exception:
        logger.exception("sqlite_read_failed operation=get_user_by_telegram_id")
        raise


async def get_user_language(telegram_id: int) -> str | None:
    """Return the saved interface language, or None if the user is unknown."""
    user = await get_user_by_telegram_id(telegram_id)
    if user is None:
        return None
    return user.interface_language


async def create_user(telegram_id: int, interface_language: str) -> User:
    """Create a new user with the selected interface language."""
    if not is_supported_language(interface_language):
        raise ValueError(f"Unsupported interface language: {interface_language}")

    now = _utcnow()
    user = User(
        telegram_id=telegram_id,
        interface_language=interface_language,
        created_at=now,
        updated_at=now,
    )
    logger.debug("sqlite_write operation=create_user")
    async with get_session_factory()() as session:
        try:
            session.add(user)
            await session.commit()
            await session.refresh(user)
        except Exception:
            await session.rollback()
            logger.exception("sqlite_write_failed operation=create_user")
            raise
    logger.debug("sqlite_write_ok operation=create_user")
    return user


async def set_user_language(telegram_id: int, interface_language: str) -> User:
    """Create a user or update the saved interface language."""
    if not is_supported_language(interface_language):
        raise ValueError(f"Unsupported interface language: {interface_language}")

    now = _utcnow()
    logger.debug("sqlite_write operation=set_user_language")
    async with get_session_factory()() as session:
        try:
            user = await session.get(User, telegram_id)
            if user is None:
                user = User(
                    telegram_id=telegram_id,
                    interface_language=interface_language,
                    created_at=now,
                    updated_at=now,
                )
                session.add(user)
            else:
                user.interface_language = interface_language
                user.updated_at = now
            await session.commit()
            await session.refresh(user)
        except Exception:
            await session.rollback()
            logger.exception("sqlite_write_failed operation=set_user_language")
            raise
    logger.debug("sqlite_write_ok operation=set_user_language")
    return user


async def list_users_for_export() -> list[UserExportRow]:
    """Return only CSV-approved user columns in stable order."""
    logger.debug("sqlite_read operation=list_users_for_export")
    try:
        async with get_session_factory()() as session:
            result = await session.execute(
                select(
                    User.telegram_id,
                    User.interface_language,
                    User.created_at,
                    User.updated_at,
                ).order_by(User.created_at.asc(), User.telegram_id.asc())
            )
            return [
                UserExportRow(
                    telegram_id=int(row.telegram_id),
                    interface_language=str(row.interface_language),
                    created_at=row.created_at,
                    updated_at=row.updated_at,
                )
                for row in result.all()
            ]
    except Exception:
        logger.exception("sqlite_read_failed operation=list_users_for_export")
        raise


async def get_user_statistics(*, now: datetime | None = None) -> UserStatistics:
    """Run aggregate SQL queries without loading user rows into memory."""
    current = now or _utcnow()
    start_today = current.replace(hour=0, minute=0, second=0, microsecond=0)
    start_7_days = current - timedelta(days=7)
    start_30_days = current - timedelta(days=30)
    logger.debug("sqlite_read operation=get_user_statistics")
    try:
        async with get_session_factory()() as session:
            total = await session.scalar(select(func.count()).select_from(User))
            today = await session.scalar(
                select(func.count()).select_from(User).where(User.created_at >= start_today)
            )
            last_7 = await session.scalar(
                select(func.count()).select_from(User).where(User.created_at >= start_7_days)
            )
            last_30 = await session.scalar(
                select(func.count()).select_from(User).where(User.created_at >= start_30_days)
            )
            language_rows = (
                await session.execute(
                    select(User.interface_language, func.count())
                    .group_by(User.interface_language)
                )
            ).all()
            first_user = await session.scalar(select(func.min(User.created_at)))
            last_user = await session.scalar(select(func.max(User.created_at)))
    except Exception:
        logger.exception("sqlite_read_failed operation=get_user_statistics")
        raise

    language_counts = {str(language): int(count) for language, count in language_rows}
    return UserStatistics(
        total_users=int(total or 0),
        new_today=int(today or 0),
        new_last_7_days=int(last_7 or 0),
        new_last_30_days=int(last_30 or 0),
        language_ru=language_counts.get("ru", 0),
        language_en=language_counts.get("en", 0),
        language_it=language_counts.get("it", 0),
        first_user_at=first_user,
        last_user_at=last_user,
    )
