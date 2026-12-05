"""Schema definitions shared by the runtime and the offline upgrade."""

SCHEMA_VERSION = 8

SERVERS_SCHEMA = """
    CREATE TABLE IF NOT EXISTS servers (
        scope_id TEXT NOT NULL,
        server_id INTEGER NOT NULL CHECK (server_id > 0),
        name TEXT NOT NULL CHECK (length(trim(name)) > 0),
        host TEXT NOT NULL DEFAULT '',
        source_kind TEXT NOT NULL DEFAULT 'external'
            CHECK (source_kind IN ('external', 'managed')),
        managed_instance TEXT,
        created_time INTEGER NOT NULL,
        last_success_time INTEGER,
        last_failed_time INTEGER,
        failed_count INTEGER NOT NULL DEFAULT 0 CHECK (failed_count >= 0),
        deleted_time INTEGER,
        CHECK (
            (source_kind = 'external' AND managed_instance IS NULL
             AND host IS NOT NULL AND length(trim(host)) > 0)
            OR
            (source_kind = 'managed' AND managed_instance IS NOT NULL
             AND length(trim(managed_instance)) > 0 AND host IS NOT NULL)
        ),
        PRIMARY KEY (scope_id, server_id),
        FOREIGN KEY (scope_id) REFERENCES scopes(scope_id) ON DELETE CASCADE
    ) WITHOUT ROWID
"""

SERVER_INDEX_STATEMENTS = (
    """
    CREATE UNIQUE INDEX IF NOT EXISTS idx_servers_active_scope_name
    ON servers(scope_id, name COLLATE NOCASE)
    WHERE deleted_time IS NULL
    """,
    """
    CREATE UNIQUE INDEX IF NOT EXISTS idx_servers_active_scope_host
    ON servers(scope_id, host COLLATE NOCASE)
    WHERE deleted_time IS NULL AND length(trim(host)) > 0
    """,
    """
    CREATE UNIQUE INDEX IF NOT EXISTS idx_servers_active_scope_managed
    ON servers(scope_id, managed_instance)
    WHERE deleted_time IS NULL AND managed_instance IS NOT NULL
    """,
)
