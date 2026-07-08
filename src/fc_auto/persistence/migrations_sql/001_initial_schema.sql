PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS schema_migrations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    version TEXT NOT NULL UNIQUE,
    applied_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS profiles (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    position INTEGER NOT NULL CHECK(position >= 1),
    action_type TEXT NOT NULL CHECK(action_type IN ('BUY', 'SELL')),
    quantity INTEGER NOT NULL CHECK(quantity >= 1),
    reset_start TEXT NOT NULL,
    reset_end TEXT NOT NULL,
    retry_interval_ms INTEGER NOT NULL CHECK(retry_interval_ms >= 0),
    max_retry INTEGER NOT NULL CHECK(max_retry >= 1),
    stop_when_success INTEGER NOT NULL CHECK(stop_when_success IN (0, 1)),
    speed_mode TEXT NOT NULL CHECK(speed_mode IN ('SLOW', 'NORMAL', 'FAST', 'SUPER_FAST')),
    is_active INTEGER NOT NULL DEFAULT 1 CHECK(is_active IN (0, 1)),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS profile_regions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    profile_id INTEGER,
    region_name TEXT NOT NULL,
    x INTEGER NOT NULL CHECK(x >= 0),
    y INTEGER NOT NULL CHECK(y >= 0),
    width INTEGER NOT NULL CHECK(width >= 1),
    height INTEGER NOT NULL CHECK(height >= 1),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    FOREIGN KEY(profile_id) REFERENCES profiles(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS workflow_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    profile_id INTEGER,
    action_type TEXT NOT NULL CHECK(action_type IN ('BUY', 'SELL')),
    status TEXT NOT NULL CHECK(status IN ('RUNNING', 'SUCCESS', 'FAILED', 'STOPPED')),
    started_at TEXT NOT NULL,
    ended_at TEXT,
    stop_reason TEXT,
    last_price INTEGER,
    current_price INTEGER,
    target_price INTEGER,
    retry_count INTEGER NOT NULL DEFAULT 0 CHECK(retry_count >= 0),
    error_message TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    FOREIGN KEY(profile_id) REFERENCES profiles(id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS workflow_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    workflow_run_id INTEGER NOT NULL,
    event_type TEXT NOT NULL,
    state TEXT,
    level TEXT NOT NULL,
    message TEXT NOT NULL,
    metadata_json TEXT,
    created_at TEXT NOT NULL,
    FOREIGN KEY(workflow_run_id) REFERENCES workflow_runs(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS ocr_results (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    workflow_run_id INTEGER,
    region_name TEXT NOT NULL,
    raw_text TEXT,
    normalized_text TEXT,
    numeric_value INTEGER,
    confidence REAL,
    engine_name TEXT,
    screenshot_path TEXT,
    created_at TEXT NOT NULL,
    FOREIGN KEY(workflow_run_id) REFERENCES workflow_runs(id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS app_settings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    key TEXT NOT NULL UNIQUE,
    value TEXT,
    value_type TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS error_reports (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    workflow_run_id INTEGER,
    error_type TEXT NOT NULL,
    error_message TEXT NOT NULL,
    stack_trace TEXT,
    state TEXT,
    screenshot_path TEXT,
    created_at TEXT NOT NULL,
    FOREIGN KEY(workflow_run_id) REFERENCES workflow_runs(id) ON DELETE SET NULL
);
