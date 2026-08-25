"""Read-only administrative repository query tests."""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
from pathlib import Path

from app.database.models import User
from app.database.repository import get_user_statistics, list_users_for_export
from app.database.session import close_database, get_session_factory, init_database


def _database_url(path: Path) -> str:
    return f"sqlite+aiosqlite:///{path.as_posix()}"


def test_empty_user_statistics_and_export(tmp_path: Path) -> None:
    async def run() -> None:
        await init_database(_database_url(tmp_path / "empty.db"))
        try:
            stats = await get_user_statistics(
                now=datetime(2026, 8, 25, 12, tzinfo=timezone.utc)
            )
            assert stats.total_users == 0
            assert stats.new_today == 0
            assert stats.new_last_7_days == 0
            assert stats.new_last_30_days == 0
            assert stats.language_ru == 0
            assert stats.language_en == 0
            assert stats.language_it == 0
            assert stats.first_user_at is None
            assert stats.last_user_at is None
            assert await list_users_for_export() == []
        finally:
            await close_database()

    asyncio.run(run())


def test_user_statistics_and_export_order(tmp_path: Path) -> None:
    async def run() -> None:
        now = datetime(2026, 8, 25, 12, tzinfo=timezone.utc)
        await init_database(_database_url(tmp_path / "users.db"))
        try:
            users = [
                User(
                    telegram_id=303,
                    interface_language="it",
                    created_at=now - timedelta(days=40),
                    updated_at=now - timedelta(days=1),
                ),
                User(
                    telegram_id=202,
                    interface_language="en",
                    created_at=now - timedelta(days=5),
                    updated_at=now,
                ),
                User(
                    telegram_id=101,
                    interface_language="ru",
                    created_at=now - timedelta(hours=1),
                    updated_at=now,
                ),
                User(
                    telegram_id=404,
                    interface_language="ru",
                    created_at=now - timedelta(days=20),
                    updated_at=now,
                ),
            ]
            async with get_session_factory()() as session:
                session.add_all(users)
                await session.commit()

            stats = await get_user_statistics(now=now)
            assert stats.total_users == 4
            assert stats.new_today == 1
            assert stats.new_last_7_days == 2
            assert stats.new_last_30_days == 3
            assert stats.language_ru == 2
            assert stats.language_en == 1
            assert stats.language_it == 1
            assert stats.first_user_at is not None
            assert stats.last_user_at is not None

            exported = await list_users_for_export()
            assert [row.telegram_id for row in exported] == [303, 404, 202, 101]
            assert all(
                set(row.__dict__) == {
                    "telegram_id",
                    "interface_language",
                    "created_at",
                    "updated_at",
                }
                for row in exported
            )
        finally:
            await close_database()

    asyncio.run(run())
