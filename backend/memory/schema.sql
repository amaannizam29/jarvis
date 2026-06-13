-- Enable pgvector
CREATE EXTENSION IF NOT EXISTS vector;

-- ============================================================
-- USERS
-- ============================================================

CREATE TABLE IF NOT EXISTS users (
    id         SERIAL PRIMARY KEY,
    name       TEXT NOT NULL,
    email      TEXT UNIQUE NOT NULL,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

-- ============================================================
-- MEMORIES
-- ============================================================

CREATE TABLE IF NOT EXISTS memories (
    id            SERIAL PRIMARY KEY,
    user_id       INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    content       TEXT NOT NULL,
    category      TEXT,                          -- e.g. 'fact', 'preference', 'event'
    embedding     vector(384),                  -- local NVIDIA fastembed bge-small-en-v1.5, 384 dims
    created_at    TIMESTAMPTZ DEFAULT NOW(),
    last_accessed TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_memories_user_id
    ON memories(user_id);

CREATE INDEX IF NOT EXISTS idx_memories_created_at
    ON memories(created_at DESC);

CREATE INDEX IF NOT EXISTS idx_memories_category
    ON memories(user_id, category);

-- IVFFlat index for approximate nearest-neighbor search on embeddings.
-- lists=100 is a reasonable default; tune upward as the table grows.
CREATE INDEX IF NOT EXISTS idx_memories_embedding
    ON memories USING ivfflat (embedding vector_cosine_ops)
    WITH (lists = 100);

-- ============================================================
-- CONVERSATIONS
-- ============================================================

CREATE TABLE IF NOT EXISTS conversations (
    id         SERIAL PRIMARY KEY,
    user_id    INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    messages   JSONB NOT NULL DEFAULT '[]',     -- [{role, content, ts}, ...]
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_conversations_user_id
    ON conversations(user_id);

CREATE INDEX IF NOT EXISTS idx_conversations_created_at
    ON conversations(created_at DESC);

-- GIN index enables fast JSONB containment and path queries
CREATE INDEX IF NOT EXISTS idx_conversations_messages_gin
    ON conversations USING gin(messages);

-- ============================================================
-- TASKS
-- ============================================================

CREATE TABLE IF NOT EXISTS tasks (
    id         SERIAL PRIMARY KEY,
    user_id    INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    title      TEXT NOT NULL,
    due_date   DATE,
    priority   TEXT DEFAULT 'medium' CHECK (priority IN ('low', 'medium', 'high')),
    completed  BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_tasks_user_id
    ON tasks(user_id);

CREATE INDEX IF NOT EXISTS idx_tasks_due_date
    ON tasks(user_id, due_date ASC NULLS LAST);

CREATE INDEX IF NOT EXISTS idx_tasks_completed
    ON tasks(user_id, completed);

-- ============================================================
-- EVENTS
-- ============================================================

CREATE TABLE IF NOT EXISTS events (
    id         SERIAL PRIMARY KEY,
    user_id    INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    title      TEXT NOT NULL,
    start_time TIMESTAMPTZ NOT NULL,
    end_time   TIMESTAMPTZ,
    location   TEXT,
    source     TEXT                              -- e.g. 'google_calendar', 'manual'
);

CREATE INDEX IF NOT EXISTS idx_events_user_id
    ON events(user_id);

CREATE INDEX IF NOT EXISTS idx_events_start_time
    ON events(user_id, start_time ASC);

-- ============================================================
-- SEMANTIC SEARCH FUNCTION
-- Returns top-k memories for a given user ordered by cosine similarity.
--
-- Usage:
--   SELECT * FROM semantic_search(
--       p_user_id   => 1,
--       p_embedding => '[0.1, 0.2, ...]'::vector,
--       p_top_k     => 5,
--       p_category  => NULL    -- or 'fact', 'preference', etc.
--   );
-- ============================================================

CREATE OR REPLACE FUNCTION semantic_search(
    p_user_id   INTEGER,
    p_embedding vector(384),
    p_top_k     INTEGER DEFAULT 5,
    p_category  TEXT    DEFAULT NULL
)
RETURNS TABLE (
    id            INTEGER,
    content       TEXT,
    category      TEXT,
    similarity    FLOAT,
    created_at    TIMESTAMPTZ,
    last_accessed TIMESTAMPTZ
)
LANGUAGE sql STABLE
AS $$
    SELECT
        m.id,
        m.content,
        m.category,
        1 - (m.embedding <=> p_embedding) AS similarity,
        m.created_at,
        m.last_accessed
    FROM memories m
    WHERE
        m.user_id = p_user_id
        AND m.embedding IS NOT NULL
        AND (p_category IS NULL OR m.category = p_category)
    ORDER BY m.embedding <=> p_embedding
    LIMIT p_top_k;
$$;

-- ============================================================
-- AUTO-UPDATE last_accessed ON READ
-- Trigger fires when semantic_search result rows are touched;
-- call this manually after retrieval or use the UPDATE below.
--
-- Convenience function: update last_accessed for retrieved memories.
-- Call after semantic_search: SELECT update_last_accessed(ARRAY[id1, id2, ...]);
-- ============================================================

CREATE OR REPLACE FUNCTION update_last_accessed(p_ids INTEGER[])
RETURNS VOID
LANGUAGE sql
AS $$
    UPDATE memories
    SET last_accessed = NOW()
    WHERE id = ANY(p_ids);
$$;

-- ============================================================
-- AGENT LOGS (powers dashboard /agent-logs feed)
-- ============================================================

CREATE TABLE IF NOT EXISTS agent_logs (
    id          SERIAL PRIMARY KEY,
    timestamp   TIMESTAMPTZ DEFAULT NOW(),
    agent       TEXT,
    action      TEXT,
    result      TEXT,
    duration_ms INTEGER
);

CREATE INDEX IF NOT EXISTS idx_agent_logs_timestamp
    ON agent_logs(timestamp DESC);

-- Seed a default user so user_id=1 FK constraints are satisfied out of the box.
INSERT INTO users (id, name, email)
VALUES (1, 'Sahil', 'sahil@example.com')
ON CONFLICT (id) DO NOTHING;

-- Phase 3: structured long-term memory
CREATE TABLE IF NOT EXISTS profile (
    user_id    INTEGER PRIMARY KEY,
    data       JSONB NOT NULL,
    updated_at TIMESTAMPTZ DEFAULT NOW()
);
CREATE TABLE IF NOT EXISTS applications (
    id SERIAL PRIMARY KEY, user_id INTEGER NOT NULL, company TEXT, role TEXT,
    status TEXT DEFAULT 'applied', notes TEXT DEFAULT '', created_at TIMESTAMPTZ DEFAULT NOW()
);
CREATE TABLE IF NOT EXISTS contacts (
    id SERIAL PRIMARY KEY, user_id INTEGER NOT NULL, name TEXT, relation TEXT,
    detail TEXT DEFAULT '', created_at TIMESTAMPTZ DEFAULT NOW()
);
CREATE TABLE IF NOT EXISTS projects (
    id SERIAL PRIMARY KEY, user_id INTEGER NOT NULL, name TEXT,
    detail TEXT DEFAULT '', created_at TIMESTAMPTZ DEFAULT NOW()
);

-- Google integration
CREATE TABLE IF NOT EXISTS app_settings (key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS google_credentials (
    user_id INTEGER PRIMARY KEY, token_enc TEXT NOT NULL, updated_at TIMESTAMPTZ DEFAULT NOW()
);

-- Career OS
CREATE TABLE IF NOT EXISTS jobs (
    id SERIAL PRIMARY KEY, source TEXT NOT NULL, external_id TEXT NOT NULL,
    company TEXT, title TEXT, location TEXT, url TEXT, description TEXT, posted_at TEXT,
    score INTEGER DEFAULT 0, matched_skills TEXT[] DEFAULT '{}', missing_skills TEXT[] DEFAULT '{}',
    status TEXT DEFAULT 'new', created_at TIMESTAMPTZ DEFAULT NOW(),
    UNIQUE (source, external_id)
);
CREATE INDEX IF NOT EXISTS jobs_score_idx ON jobs (score DESC);

-- University Copilot
CREATE TABLE IF NOT EXISTS assignments (
    id SERIAL PRIMARY KEY, user_id INTEGER NOT NULL,
    title TEXT, course TEXT, due_date DATE, status TEXT DEFAULT 'open',
    notes TEXT DEFAULT '', created_at TIMESTAMPTZ DEFAULT NOW()
);
