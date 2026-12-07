"""
database.py - Работа с базой данных PostgreSQL
"""

from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker
from sqlalchemy import select, update, and_
from datetime import datetime, timedelta

from app.models import User, VPNKey, Base
from app.config import Config


# echo=False: SQLAlchemy echo dumps bound params, including connection_string / UUIDs.
if not Config.DATABASE_URL:
    raise RuntimeError("DATABASE_URL is required")

engine = create_async_engine(Config.DATABASE_URL, echo=False)
AsyncSessionLocal = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


async def init_db():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


async def get_db():
    async with AsyncSessionLocal() as session:
        yield session


async def get_or_create_user(telegram_id: int, username: str = None, 
                             first_name: str = None, last_name: str = None):
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(User).where(User.telegram_id == telegram_id)
        )
        user = result.scalar_one_or_none()
        
        if not user:
            user = User(
                telegram_id=telegram_id,
                username=username,
                first_name=first_name,
                last_name=last_name
            )
            session.add(user)
            await session.commit()
            await session.refresh(user)
        
        return user


async def get_user_keys(telegram_id: int):
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(VPNKey)
            .where(
                and_(
                    VPNKey.user_telegram_id == telegram_id,
                    VPNKey.is_active == True
                )
            )
            .order_by(VPNKey.created_at.desc())
        )
        return result.scalars().all()


async def create_vpn_key_record(telegram_id: int, port: int, email: str, 
                                uuid: str, days: int = 30, 
                                traffic_limit_gb: float = 100.0, 
                                connection_string: str = ""):
    async with AsyncSessionLocal() as session:
        vpn_key = VPNKey(
            user_telegram_id=telegram_id,
            port=port,
            email=email,
            uuid=uuid,
            expires_at=datetime.utcnow() + timedelta(days=days),
            traffic_limit_gb=traffic_limit_gb,
            connection_string=connection_string
        )
        session.add(vpn_key)
        await session.commit()
        await session.refresh(vpn_key)
        return vpn_key


async def deactivate_key(key_id: int):
    async with AsyncSessionLocal() as session:
        await session.execute(
            update(VPNKey)
            .where(VPNKey.id == key_id)
            .values(is_active=False)
        )
        await session.commit()



async def get_used_ports():
    """Получить список всех портов, которые сейчас используются активными ключами"""
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(VPNKey.port).where(VPNKey.is_active == True)
        )
        ports = result.scalars().all()
        return list(ports)


async def get_available_port():
    used_ports = await get_used_ports()
    used_ports_set = set(used_ports)
    
    for port in range(Config.MIN_PORT, Config.MAX_PORT + 1):
        if Config.is_port_allowed(port) and port not in used_ports_set:
            return port
    
    return None

async def get_allowed_ports_list():
    """Получить список всех разрешённых портов (для информации)"""
    return Config.get_allowed_ports()


async def get_available_ports_count():
    """Получить количество свободных портов"""
    used_ports = await get_used_ports()
    used_set = set(used_ports)
    
    available = 0
    for port in range(Config.MIN_PORT, Config.MAX_PORT + 1):
        if Config.is_port_allowed(port) and port not in used_set:
            available += 1
    
    return available