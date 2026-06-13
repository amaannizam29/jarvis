"""Single asyncpg connection pool shared by the whole app.

Opening a new connection per query is slow; this pool reuses 2-10
connections. Call get_pool() anywhere; close_pool() on shutdown.
"""
import asyncpg

from config import settings

_pool: asyncpg.Pool | None = None


async def get_pool() -> asyncpg.Pool:
    global _pool
    if _pool is None:
        _pool = await asyncpg.create_pool(
            settings.database_url,
            min_size=2,
            max_size=10,
            command_timeout=30,
        )
    return _pool


async def close_pool() -> None:
    global _pool
    if _pool is not None:
        await _pool.close()
        _pool = None


async def log_agent_action(agent: str, action: str, result: str, duration_ms: int) -> None:
    """Write one row to agent_logs (powers the dashboard activity feed)."""
    try:
        pool = await get_pool()
        async with pool.acquire() as conn:
            await conn.execute(
                """
                INSERT INTO agent_logs (agent, action, result, duration_ms)
                VALUES ($1, $2, $3, $4)
                """,
                agent, action[:500], result[:50], duration_ms,
            )
    except Exception as e:
        print(f"[agent_logs] write failed: {e}")


STRUCTURED_DDL = """
CREATE TABLE IF NOT EXISTS profile (
    user_id    INTEGER PRIMARY KEY,
    data       JSONB NOT NULL,
    updated_at TIMESTAMPTZ DEFAULT NOW()
);
CREATE TABLE IF NOT EXISTS applications (
    id         SERIAL PRIMARY KEY,
    user_id    INTEGER NOT NULL,
    company    TEXT,
    role       TEXT,
    status     TEXT DEFAULT 'applied',
    notes      TEXT DEFAULT '',
    created_at TIMESTAMPTZ DEFAULT NOW()
);
CREATE TABLE IF NOT EXISTS contacts (
    id         SERIAL PRIMARY KEY,
    user_id    INTEGER NOT NULL,
    name       TEXT,
    relation   TEXT,
    detail     TEXT DEFAULT '',
    created_at TIMESTAMPTZ DEFAULT NOW()
);
CREATE TABLE IF NOT EXISTS projects (
    id         SERIAL PRIMARY KEY,
    user_id    INTEGER NOT NULL,
    name       TEXT,
    detail     TEXT DEFAULT '',
    created_at TIMESTAMPTZ DEFAULT NOW()
);
"""


async def ensure_structured_tables() -> None:
    """Create the Phase 3 structured tables if they do not exist (safe to re-run)."""
    try:
        pool = await get_pool()
        async with pool.acquire() as conn:
            await conn.execute(STRUCTURED_DDL)
        print("[db] structured tables ready")
    except Exception as e:
        print(f"[db] structured table setup failed: {e}")


SETTINGS_DDL = """
CREATE TABLE IF NOT EXISTS app_settings (
    key   TEXT PRIMARY KEY,
    value TEXT
);
CREATE TABLE IF NOT EXISTS google_credentials (
    user_id    INTEGER PRIMARY KEY,
    token_enc  TEXT NOT NULL,
    updated_at TIMESTAMPTZ DEFAULT NOW()
);
"""


async def ensure_google_tables() -> None:
    try:
        pool = await get_pool()
        async with pool.acquire() as conn:
            await conn.execute(SETTINGS_DDL)
        print("[db] settings + google_credentials tables ready")
    except Exception as e:
        print(f"[db] google table setup failed: {e}")


async def get_setting(key: str):
    pool = await get_pool()
    async with pool.acquire() as conn:
        row = await conn.fetchrow("SELECT value FROM app_settings WHERE key=$1", key)
    return row["value"] if row else None


async def set_setting(key: str, value: str) -> None:
    pool = await get_pool()
    async with pool.acquire() as conn:
        await conn.execute(
            "INSERT INTO app_settings (key, value) VALUES ($1,$2) "
            "ON CONFLICT (key) DO UPDATE SET value=EXCLUDED.value", key, value)


JOBS_DDL = """
CREATE TABLE IF NOT EXISTS jobs (
    id             SERIAL PRIMARY KEY,
    source         TEXT NOT NULL,
    external_id    TEXT NOT NULL,
    company        TEXT,
    title          TEXT,
    location       TEXT,
    url            TEXT,
    description    TEXT,
    posted_at      TEXT,
    score          INTEGER DEFAULT 0,
    matched_skills TEXT[] DEFAULT '{}',
    missing_skills TEXT[] DEFAULT '{}',
    status         TEXT DEFAULT 'new',
    created_at     TIMESTAMPTZ DEFAULT NOW(),
    UNIQUE (source, external_id)
);
CREATE INDEX IF NOT EXISTS jobs_score_idx ON jobs (score DESC);
"""


async def ensure_jobs_table() -> None:
    try:
        pool = await get_pool()
        async with pool.acquire() as conn:
            await conn.execute(JOBS_DDL)
        print("[db] jobs table ready")
    except Exception as e:
        print(f"[db] jobs table setup failed: {e}")


APP_COLUMNS_DDL = """
ALTER TABLE applications ADD COLUMN IF NOT EXISTS job_id INTEGER;
ALTER TABLE applications ADD COLUMN IF NOT EXISTS cv_text TEXT;
ALTER TABLE applications ADD COLUMN IF NOT EXISTS cover_text TEXT;
ALTER TABLE applications ADD COLUMN IF NOT EXISTS ats_score INTEGER DEFAULT 0;
ALTER TABLE applications ADD COLUMN IF NOT EXISTS ats_missing TEXT[] DEFAULT '{}';
"""


async def ensure_applications_columns() -> None:
    try:
        pool = await get_pool()
        async with pool.acquire() as conn:
            await conn.execute(APP_COLUMNS_DDL)
        print("[db] applications columns ready")
    except Exception as e:
        print(f"[db] applications column setup failed: {e}")


UNIVERSITY_DDL = """
CREATE TABLE IF NOT EXISTS assignments (
    id SERIAL PRIMARY KEY, user_id INTEGER NOT NULL,
    title TEXT, course TEXT, due_date DATE, status TEXT DEFAULT 'open',
    notes TEXT DEFAULT '', created_at TIMESTAMPTZ DEFAULT NOW()
);
"""


async def ensure_university_tables() -> None:
    try:
        pool = await get_pool()
        async with pool.acquire() as conn:
            await conn.execute(UNIVERSITY_DDL)
        print("[db] assignments table ready")
    except Exception as e:
        print(f"[db] assignments setup failed: {e}")
