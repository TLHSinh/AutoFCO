docs/06_database.md

1. Database Choice

Use SQLite as the local database.

Reason:

Simple local storage.
No server required.
Easy backup.
Works well for personal desktop app.
Good enough for profiles, logs, workflow runs, OCR results, and settings. 2. Database Location

Default database path:

data/app.sqlite3

The path may be configurable.

Local database file must not be committed to Git.

3. Database Responsibilities

The database stores:

User profiles.
Workflow runs.
Workflow events.
OCR results.
App settings.
Region configuration.
Error metadata.

The database should not store large raw screenshots by default.
Screenshots should be saved as files, and the database stores their file paths.

4. Migration Rules

All schema changes must use SQL migration files.

Migration folder:

src/fc_auto/persistence/migrations_sql/

Example:

001_initial_schema.sql
002_add_screenshots.sql
003_add_plugins.sql

The app must track applied migrations.

5. Required Tables
   5.1 schema_migrations

Tracks applied migrations.

Columns:

id INTEGER PRIMARY KEY AUTOINCREMENT
version TEXT NOT NULL UNIQUE
applied_at TEXT NOT NULL
5.2 profiles

Stores user automation profiles.

Columns:

id INTEGER PRIMARY KEY AUTOINCREMENT
name TEXT NOT NULL
position INTEGER NOT NULL
action_type TEXT NOT NULL
quantity INTEGER NOT NULL
reset_start TEXT NOT NULL
reset_end TEXT NOT NULL
retry_interval_ms INTEGER NOT NULL
max_retry INTEGER NOT NULL
stop_when_success INTEGER NOT NULL
speed_mode TEXT NOT NULL
is_active INTEGER NOT NULL DEFAULT 1
created_at TEXT NOT NULL
updated_at TEXT NOT NULL

Validation:

position >= 1
quantity >= 1
retry_interval_ms >= 0
max_retry >= 1
action_type IN ('BUY', 'SELL')
speed_mode IN ('SLOW', 'NORMAL', 'FAST', 'SUPER_FAST')
5.3 profile_regions

Stores screen regions for each profile or global profile.

Columns:

id INTEGER PRIMARY KEY AUTOINCREMENT
profile_id INTEGER
region_name TEXT NOT NULL
x INTEGER NOT NULL
y INTEGER NOT NULL
width INTEGER NOT NULL
height INTEGER NOT NULL
created_at TEXT NOT NULL
updated_at TEXT NOT NULL
FOREIGN KEY(profile_id) REFERENCES profiles(id) ON DELETE CASCADE

Common region names:

favorite_list
player_row_area
buy_button
sell_button
cancel_button
buy_window
sell_window
max_price
min_price
price_input
order_table
success_popup
error_popup
5.4 workflow_runs

Stores each workflow execution.

Columns:

id INTEGER PRIMARY KEY AUTOINCREMENT
profile_id INTEGER
action_type TEXT NOT NULL
status TEXT NOT NULL
started_at TEXT NOT NULL
ended_at TEXT
stop_reason TEXT
last_price INTEGER
current_price INTEGER
target_price INTEGER
retry_count INTEGER NOT NULL DEFAULT 0
error_message TEXT
created_at TEXT NOT NULL
updated_at TEXT NOT NULL
FOREIGN KEY(profile_id) REFERENCES profiles(id) ON DELETE SET NULL

Possible status:

RUNNING
SUCCESS
FAILED
STOPPED

Possible stop reason:

BUY_SUCCESS
SELL_SUCCESS
RESET_WINDOW_ENDED
USER_STOP
EMERGENCY_STOP
MAX_RETRY_EXCEEDED
OCR_FAILURE
UI_STATE_UNKNOWN
SAFETY_VIOLATION
CRITICAL_ERROR
5.5 workflow_events

Stores detailed workflow event history.

Columns:

id INTEGER PRIMARY KEY AUTOINCREMENT
workflow_run_id INTEGER NOT NULL
event_type TEXT NOT NULL
state TEXT
level TEXT NOT NULL
message TEXT NOT NULL
metadata_json TEXT
created_at TEXT NOT NULL
FOREIGN KEY(workflow_run_id) REFERENCES workflow_runs(id) ON DELETE CASCADE

Examples of event type:

WorkflowStarted
ResetWindowEntered
BasePriceRead
PriceUnchanged
PriceChanged
OrderSubmitted
SuccessVerified
WorkflowStopped
WorkflowFailed
5.6 ocr_results

Stores OCR results for debugging and traceability.

Columns:

id INTEGER PRIMARY KEY AUTOINCREMENT
workflow_run_id INTEGER
region_name TEXT NOT NULL
raw_text TEXT
normalized_text TEXT
numeric_value INTEGER
confidence REAL
engine_name TEXT
screenshot_path TEXT
created_at TEXT NOT NULL
FOREIGN KEY(workflow_run_id) REFERENCES workflow_runs(id) ON DELETE SET NULL
5.7 app_settings

Stores key-value app settings.

Columns:

id INTEGER PRIMARY KEY AUTOINCREMENT
key TEXT NOT NULL UNIQUE
value TEXT
value_type TEXT NOT NULL
updated_at TEXT NOT NULL

Examples:

emergency_stop_hotkey
default_speed_mode
ocr_confidence_threshold
log_retention_days
screenshot_on_error
5.8 error_reports

Stores critical error information.

Columns:

id INTEGER PRIMARY KEY AUTOINCREMENT
workflow_run_id INTEGER
error_type TEXT NOT NULL
error_message TEXT NOT NULL
stack_trace TEXT
state TEXT
screenshot_path TEXT
created_at TEXT NOT NULL
FOREIGN KEY(workflow_run_id) REFERENCES workflow_runs(id) ON DELETE SET NULL 6. Initial Schema Draft

Migration file:

001_initial_schema.sql

Should create:

schema_migrations
profiles
profile_regions
workflow_runs
workflow_events
ocr_results
app_settings
error_reports 7. Repository Layer

Required repositories:

ProfileRepository
WorkflowRunRepository
WorkflowEventRepository
OcrResultRepository
AppSettingsRepository
ErrorReportRepository

Repositories must expose clear methods.

Example:

ProfileRepository

- create_profile
- get_profile
- list_profiles
- update_profile
- delete_profile

WorkflowRunRepository

- create_run
- mark_success
- mark_failed
- mark_stopped
- update_retry_count

WorkflowEventRepository

- append_event
- list_events_by_run

OcrResultRepository

- save_result
- list_results_by_run

8. Data Retention

Logs and workflow events may grow over time.

Future cleanup policy:

Keep recent workflow runs.
Allow user to export logs.
Allow user to delete old logs.
Allow user to clear OCR results.
Keep profiles unless user deletes them. 9. Backup and Export

The app should support:

Export logs.
Export workflow run report.
Export profile config.
Backup database manually. 10. Database Testing Requirements

Tests must cover:

Database creation.
Migration runner.
Foreign key behavior.
Profile CRUD.
Workflow run lifecycle.
Event append.
OCR result insert.
Error report insert.
