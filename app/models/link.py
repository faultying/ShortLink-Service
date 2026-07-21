from sqlalchemy import Column, Integer, String, Text, DateTime, ForeignKey
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import declarative_base, sessionmaker
from app.core.config import settings
from datetime import datetime
import logging

from app.utils.timezone import now, to_db_datetime

logger = logging.getLogger(__name__)

Base = declarative_base()

engine = create_async_engine(
    settings.DATABASE_URL,
    echo=False,
    future=True,
    pool_size=settings.DB_POOL_SIZE,
    max_overflow=settings.DB_MAX_OVERFLOW,
    pool_recycle=settings.DB_POOL_RECYCLE,
    pool_timeout=settings.DB_POOL_TIMEOUT
)

async_session = sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False
)


class ShortLink(Base):
    __tablename__ = "short_links"

    id = Column(Integer, primary_key=True, autoincrement=True)
    short_code = Column(String(10), unique=True, index=True, nullable=False)
    long_url = Column(Text, nullable=False)
    user_id = Column(Integer, nullable=True)
    created_at = Column(DateTime, default=lambda: to_db_datetime(now()))
    expired_at = Column(DateTime, nullable=True)

    def __repr__(self):
        return f"<ShortLink(short_code={self.short_code}, long_url={self.long_url})>"


class LinkAccessLog(Base):
    __tablename__ = "link_access_logs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    short_code = Column(String(10), index=True, nullable=False)
    ip = Column(String(45), nullable=True)
    user_agent = Column(Text, nullable=True)
    referer = Column(Text, nullable=True)
    accessed_at = Column(DateTime, default=lambda: to_db_datetime(now()))

    def __repr__(self):
        return f"<LinkAccessLog(short_code={self.short_code}, ip={self.ip})>"


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, autoincrement=True)
    username = Column(String(50), unique=True, index=True, nullable=False)
    email = Column(String(100), unique=True, index=True, nullable=False)
    hashed_password = Column(String(255), nullable=False)
    is_active = Column(Integer, default=1)
    created_at = Column(DateTime, default=lambda: to_db_datetime(now()))
    updated_at = Column(DateTime, default=lambda: to_db_datetime(now()), onupdate=lambda: to_db_datetime(now()))

    def __repr__(self):
        return f"<User(username={self.username})>"


async def init_db():
    logger.info("[init_db] Starting database initialization...")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    logger.info("[init_db] Database tables created successfully")
