"""SQLAlchemy async engine — SQLite locally, PostgreSQL on Railway."""
from __future__ import annotations

import logging
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase
from app.core.config import settings

logger = logging.getLogger(__name__)

_url = settings.async_database_url

# SQLite needs check_same_thread=False; PostgreSQL needs pool config
if settings.is_sqlite:
    connect_args = {"check_same_thread": False}
    engine = create_async_engine(
        _url,
        echo=False,
        connect_args=connect_args,
    )
else:
    engine = create_async_engine(
        _url,
        echo=False,
        pool_size=5,
        max_overflow=10,
        pool_pre_ping=True,       # auto-reconnect on Railway restarts
        pool_recycle=300,
    )

logger.info(f"Database engine: {'SQLite' if settings.is_sqlite else 'PostgreSQL'}")

AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autocommit=False,
    autoflush=False,
)


class Base(DeclarativeBase):
    pass


async def get_db():
    async with AsyncSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()
