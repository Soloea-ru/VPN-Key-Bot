from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    DateTime,
    Index,
    Integer,
    String,
    Text,
    text,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"

    telegram_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    username: Mapped[str | None] = mapped_column(String(100), nullable=True)
    first_name: Mapped[str | None] = mapped_column(String(100), nullable=True)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="pending")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    decided_by: Mapped[int | None] = mapped_column(BigInteger, nullable=True)


class AccessRequest(Base):
    __tablename__ = "access_requests"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    telegram_id: Mapped[int] = mapped_column(BigInteger, nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    resolution: Mapped[str | None] = mapped_column(String(16), nullable=True)
    admin_message_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)


class AwgPeer(Base):
    __tablename__ = "awg_peers"
    __table_args__ = (
        Index(
            "uq_awg_peers_active_slot",
            "telegram_id",
            "slot",
            unique=True,
            postgresql_where=text("is_active IS TRUE"),
        ),
        Index(
            "uq_awg_peers_active_ip",
            "client_ip",
            unique=True,
            postgresql_where=text("is_active IS TRUE"),
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    telegram_id: Mapped[int] = mapped_column(BigInteger, nullable=False, index=True)
    slot: Mapped[int] = mapped_column(Integer, nullable=False)
    device_label: Mapped[str | None] = mapped_column(String(64), nullable=True)
    client_public_key: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    client_private_key: Mapped[str] = mapped_column(Text, nullable=False, default="")
    preshared_key: Mapped[str] = mapped_column(Text, nullable=False, default="")
    client_ip: Mapped[str] = mapped_column(String(32), nullable=False)
    conf_text: Mapped[str] = mapped_column(Text, nullable=False, default="")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
