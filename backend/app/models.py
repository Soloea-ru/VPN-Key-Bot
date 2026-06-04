from sqlalchemy import Column, Integer, String, BigInteger, DateTime, Boolean, Float, Text
from sqlalchemy.ext.declarative import declarative_base
from datetime import datetime

Base = declarative_base()

class User(Base):
    __tablename__ = 'users'

    id = Column(Integer, primary_key=True, autoincrement=True)
    telegram_id = Column(BigInteger, unique=True, nullable=False, index=True)
    username = Column(String(100), nullable=True)
    first_name = Column(String(100), nullable=True)
    last_name = Column(String(100), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    is_active = Column(Boolean, default=True)

class VPNKey(Base):
    __tablename__ = 'vpn_keys'  # 👈 ЭТА СТРОКА ОБЯЗАТЕЛЬНА!
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    user_telegram_id = Column(BigInteger, nullable=False, index=True)
    port = Column(Integer, unique=True, nullable=False)
    email = Column(String(200), unique=True, nullable=False)
    uuid = Column(String(100), unique=True, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    expires_at = Column(DateTime, nullable=False)
    is_active = Column(Boolean, default=True)
    traffic_limit_gb = Column(Float, default=100.0)
    used_traffic_gb = Column(Float, default=0.0)
    connection_string = Column(Text, nullable=True)