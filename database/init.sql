-- ============================================================
-- Maikel Bot — Database Schema
-- ============================================================

-- ── Users & Roles ─────────────────────────────────────────
CREATE TABLE IF NOT EXISTS users (
    id            SERIAL PRIMARY KEY,
    username      VARCHAR(100) UNIQUE NOT NULL,
    display_name  VARCHAR(100),
    role          VARCHAR(20) NOT NULL DEFAULT 'guest',
    password_hash VARCHAR(64),
    is_active     BOOLEAN DEFAULT true,
    created_at    TIMESTAMP DEFAULT NOW(),
    last_seen     TIMESTAMP
);

INSERT INTO users (username, display_name, role)
VALUES ('owner', 'Abang', 'owner')
ON CONFLICT (username) DO NOTHING;

-- ── Sessions ──────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS sessions (
    id             SERIAL PRIMARY KEY,
    session_id     VARCHAR(100) UNIQUE NOT NULL,
    user_id        INTEGER REFERENCES users(id) ON DELETE SET NULL,
    authenticated  BOOLEAN DEFAULT false,
    login_attempts INTEGER DEFAULT 0,
    locked_until   TIMESTAMP,
    created_at     TIMESTAMP DEFAULT NOW(),
    updated_at     TIMESTAMP DEFAULT NOW()
);

-- ── Chat History ──────────────────────────────────────────
CREATE TABLE IF NOT EXISTS chat_history (
    id         SERIAL PRIMARY KEY,
    session_id VARCHAR(100) NOT NULL,
    role       VARCHAR(20) NOT NULL,
    content    TEXT NOT NULL,
    module     VARCHAR(50),
    created_at TIMESTAMP DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_chat_session ON chat_history(session_id);
CREATE INDEX IF NOT EXISTS idx_chat_created ON chat_history(created_at);

-- ── Auth Log ──────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS auth_log (
    id         SERIAL PRIMARY KEY,
    session_id VARCHAR(100),
    event      VARCHAR(50) NOT NULL,
    detail     TEXT,
    ip_address VARCHAR(50),
    created_at TIMESTAMP DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_auth_session ON auth_log(session_id);
CREATE INDEX IF NOT EXISTS idx_auth_created ON auth_log(created_at);

-- ── Routers ───────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS routers (
    id          SERIAL PRIMARY KEY,
    name        VARCHAR(100) UNIQUE NOT NULL,
    host        VARCHAR(100) NOT NULL,
    port        INTEGER DEFAULT 8728,
    username    VARCHAR(100) DEFAULT 'admin',
    password    VARCHAR(255) NOT NULL,
    location    VARCHAR(255),
    description TEXT,
    is_active   BOOLEAN DEFAULT true,
    created_at  TIMESTAMP DEFAULT NOW(),
    updated_at  TIMESTAMP DEFAULT NOW()
);

-- ── Session Router ────────────────────────────────────────
CREATE TABLE IF NOT EXISTS session_router (
    session_id    VARCHAR(100) PRIMARY KEY,
    active_router VARCHAR(100),
    updated_at    TIMESTAMP DEFAULT NOW()
);

-- ── Views ─────────────────────────────────────────────────
CREATE OR REPLACE VIEW v_recent_chats AS
SELECT
    session_id,
    COUNT(*) AS total_messages,
    MAX(created_at) AS last_activity,
    COUNT(CASE WHEN role = 'user' THEN 1 END) AS user_messages,
    COUNT(CASE WHEN role = 'assistant' THEN 1 END) AS bot_messages
FROM chat_history
GROUP BY session_id
ORDER BY last_activity DESC;

CREATE OR REPLACE VIEW v_auth_summary AS
SELECT
    DATE(created_at) AS date,
    COUNT(CASE WHEN event = 'LOGIN_SUCCESS' THEN 1 END) AS success,
    COUNT(CASE WHEN event = 'LOGIN_FAILED'  THEN 1 END) AS failed,
    COUNT(CASE WHEN event = 'LOCKED'        THEN 1 END) AS locked
FROM auth_log
GROUP BY DATE(created_at)
ORDER BY date DESC;