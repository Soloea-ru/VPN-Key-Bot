from __future__ import annotations

from collections.abc import AsyncIterator
from datetime import datetime, timedelta

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from bot.models import AccessRequest, AwgPeer, Base, User

# echo=False: bound-параметры (ключи, conf) не должны попадать в логи.
_engine = None
_session_factory: async_sessionmaker[AsyncSession] | None = None


def configure_engine(database_url: str) -> None:
    global _engine, _session_factory
    if not database_url:
        raise RuntimeError("DATABASE_URL is required")
    _engine = create_async_engine(database_url, echo=False)
    _session_factory = async_sessionmaker(_engine, expire_on_commit=False)


def session_factory() -> async_sessionmaker[AsyncSession]:
    if _session_factory is None:
        raise RuntimeError("database engine is not configured")
    return _session_factory


async def init_db() -> None:
    if _engine is None:
        raise RuntimeError("database engine is not configured")
    async with _engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


async def get_session() -> AsyncIterator[AsyncSession]:
    factory = session_factory()
    async with factory() as session:
        yield session


async def get_user(session: AsyncSession, telegram_id: int) -> User | None:
    result = await session.execute(select(User).where(User.telegram_id == int(telegram_id)))
    return result.scalar_one_or_none()


async def get_user_for_update(session: AsyncSession, telegram_id: int) -> User | None:
    result = await session.execute(
        select(User).where(User.telegram_id == int(telegram_id)).with_for_update()
    )
    return result.scalar_one_or_none()


async def insert_pending(
    session: AsyncSession,
    telegram_id: int,
    username: str | None,
    first_name: str | None,
) -> User:
    user = User(
        telegram_id=int(telegram_id),
        username=username,
        first_name=first_name,
        status="pending",
    )
    session.add(user)
    request = AccessRequest(telegram_id=int(telegram_id))
    session.add(request)
    await session.flush()
    return user


async def update_status_if(
    session: AsyncSession,
    telegram_id: int,
    expected: str,
    new_status: str,
    decided_by: int,
) -> int:
    result = await session.execute(
        update(User)
        .where(User.telegram_id == int(telegram_id), User.status == expected)
        .values(
            status=new_status,
            decided_at=datetime.utcnow(),
            decided_by=int(decided_by),
        )
    )
    return int(result.rowcount or 0)


async def open_access_request(session: AsyncSession, telegram_id: int) -> AccessRequest | None:
    result = await session.execute(
        select(AccessRequest)
        .where(
            AccessRequest.telegram_id == int(telegram_id),
            AccessRequest.resolved_at.is_(None),
        )
        .order_by(AccessRequest.id.desc())
    )
    return result.scalars().first()


async def save_admin_message_id(
    session: AsyncSession, request_id: int, message_id: int
) -> None:
    await session.execute(
        update(AccessRequest)
        .where(AccessRequest.id == request_id)
        .values(admin_message_id=int(message_id))
    )


async def resolve_access_request(
    session: AsyncSession, telegram_id: int, resolution: str
) -> AccessRequest | None:
    request = await open_access_request(session, telegram_id)
    if request is None:
        return None
    request.resolved_at = datetime.utcnow()
    request.resolution = resolution
    return request


async def list_pending_users(session: AsyncSession) -> list[User]:
    result = await session.execute(select(User).where(User.status == "pending"))
    return list(result.scalars().all())


async def active_client_ips(session: AsyncSession) -> set[str]:
    result = await session.execute(select(AwgPeer.client_ip).where(AwgPeer.is_active.is_(True)))
    return set(result.scalars().all())


async def active_peer_count(session: AsyncSession, telegram_id: int) -> int:
    result = await session.execute(
        select(AwgPeer).where(
            AwgPeer.telegram_id == int(telegram_id),
            AwgPeer.is_active.is_(True),
        )
    )
    return len(list(result.scalars().all()))


async def list_active_peers(session: AsyncSession, telegram_id: int) -> list[AwgPeer]:
    result = await session.execute(
        select(AwgPeer).where(
            AwgPeer.telegram_id == int(telegram_id),
            AwgPeer.is_active.is_(True),
        )
    )
    return list(result.scalars().all())


def denied_cooldown_active(user: User, hours: int) -> bool:
    if user.status != "denied" or user.decided_at is None:
        return False
    return datetime.utcnow() < user.decided_at + timedelta(hours=hours)
