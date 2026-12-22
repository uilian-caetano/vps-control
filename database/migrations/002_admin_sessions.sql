CREATE TABLE administrator_sessions (
    token_hash TEXT PRIMARY KEY,
    administrator_id INTEGER REFERENCES administrators(id) ON DELETE CASCADE,
    csrf_token TEXT NOT NULL,
    expires_at INTEGER NOT NULL,
    absolute_at INTEGER NOT NULL,
    CHECK (expires_at <= absolute_at)
);

CREATE INDEX administrator_sessions_expiration ON administrator_sessions (expires_at);
CREATE INDEX administrator_sessions_owner ON administrator_sessions (administrator_id);
