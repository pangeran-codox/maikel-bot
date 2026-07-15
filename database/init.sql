-- ============================================================
-- Maikel Bot — Database Schema
-- ============================================================

-- ── Users & Roles ─────────────────────────────────────────
CREATE TABLE IF NOT EXISTS users (
    id            SERIAL PRIMARY KEY,
    username      VARCHAR(100) UNIQUE NOT NULL,
    display_name  VARCHAR(100),
    role          VARCHAR(20) NOT NULL DEFAULT 'guest',
    phone         VARCHAR(20),
    password_hash VARCHAR(64),
    is_active     BOOLEAN DEFAULT true,
    created_at    TIMESTAMP DEFAULT NOW(),
    last_seen     TIMESTAMP
);

ALTER TABLE users
ADD COLUMN IF NOT EXISTS phone VARCHAR(20);

CREATE INDEX IF NOT EXISTS idx_users_phone ON users(phone);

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
    type        VARCHAR(20) DEFAULT 'main',
    public_ip   VARCHAR(100),
    public_ip2  VARCHAR(100),
    created_at  TIMESTAMP DEFAULT NOW(),
    updated_at  TIMESTAMP DEFAULT NOW()
);

ALTER TABLE routers
ADD COLUMN IF NOT EXISTS type VARCHAR(20) DEFAULT 'main';

ALTER TABLE routers
ADD COLUMN IF NOT EXISTS public_ip VARCHAR(100);

ALTER TABLE routers
ADD COLUMN IF NOT EXISTS public_ip2 VARCHAR(100);

<<<<<<< HEAD
-- Kolom di bawah ini dipakai services/router_manager.py & modules/mikrotik/netwatch.py
-- (monitor_mode: active | passive | both — lihat docstring router_manager.py)
ALTER TABLE routers
ADD COLUMN IF NOT EXISTS monitor_mode VARCHAR(20) DEFAULT 'both';

ALTER TABLE routers
ADD COLUMN IF NOT EXISTS ip_type VARCHAR(20) DEFAULT 'none';

ALTER TABLE routers
ADD COLUMN IF NOT EXISTS isp1_name VARCHAR(100);

ALTER TABLE routers
ADD COLUMN IF NOT EXISTS isp2_name VARCHAR(100);

=======
>>>>>>> 4864b1025873199ba947d7993d68c5bb61d7caee
-- ── Lab Router Mapping ────────────────────────────────────
CREATE TABLE IF NOT EXISTS lab_router (
    id          SERIAL PRIMARY KEY,
    lab_id      INTEGER NOT NULL UNIQUE,  -- sama dengan bot_lab_id di Laravel mikrotik_labs
    lab_name    VARCHAR(255) NOT NULL,
    router_name VARCHAR(100) NOT NULL REFERENCES routers(name) ON DELETE CASCADE,
    nat_comment VARCHAR(255) NOT NULL,
    dhcp_server VARCHAR(100) NOT NULL,
    network     VARCHAR(50),              -- "192.168.70.0/24"
    vlan_id     SMALLINT,
    interface   VARCHAR(100),
    is_active   BOOLEAN DEFAULT true,
    created_at  TIMESTAMP DEFAULT NOW(),
    updated_at  TIMESTAMP DEFAULT NOW()
);

ALTER TABLE lab_router ADD COLUMN IF NOT EXISTS network    VARCHAR(50);
ALTER TABLE lab_router ADD COLUMN IF NOT EXISTS vlan_id    SMALLINT;
ALTER TABLE lab_router ADD COLUMN IF NOT EXISTS interface  VARCHAR(100);

CREATE INDEX IF NOT EXISTS idx_lab_router_lab_id ON lab_router(lab_id);
CREATE INDEX IF NOT EXISTS idx_lab_router_router_name ON lab_router(router_name);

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
