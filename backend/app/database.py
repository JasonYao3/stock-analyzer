from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from sqlalchemy.orm import DeclarativeBase
from app.config import settings

engine = create_async_engine(settings.database_url, echo=settings.debug)
async_session = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


async def get_db() -> AsyncSession:
    async with async_session() as session:
        yield session


async def init_db():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        # Lightweight auto-migration: add columns introduced in newer
        # versions without forcing a DB wipe. SQLite-specific: ALTER TABLE
        # ... ADD COLUMN is cheap and safe.
        await conn.run_sync(_add_missing_columns)


def _add_missing_columns(sync_conn):
    """Idempotently add new columns to existing tables (SQLite)."""
    from sqlalchemy import inspect, text

    insp = inspect(sync_conn)
    expected: dict[str, list[tuple[str, str]]] = {
        # table_name: [(column_name, sql_type), ...]
        "analysis_runs": [
            ("price_at_run", "FLOAT"),
            ("realized_price_30d", "FLOAT"),
            ("realized_price_90d", "FLOAT"),
            ("realized_return_30d", "FLOAT"),
            ("realized_return_90d", "FLOAT"),
            ("target_hit_30d", "BOOLEAN"),
            ("stop_hit_30d", "BOOLEAN"),
            ("target_hit_90d", "BOOLEAN"),
            ("stop_hit_90d", "BOOLEAN"),
            ("evaluated_at", "DATETIME"),
        ],
    }
    for table, cols in expected.items():
        if table not in insp.get_table_names():
            continue
        existing = {c["name"] for c in insp.get_columns(table)}
        for col_name, col_type in cols:
            if col_name not in existing:
                sync_conn.execute(
                    text(f"ALTER TABLE {table} ADD COLUMN {col_name} {col_type}")
                )
