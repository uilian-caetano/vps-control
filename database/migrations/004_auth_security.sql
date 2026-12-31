CREATE TABLE authentication_budgets (
    scope TEXT NOT NULL,
    subject_key TEXT NOT NULL,
    expires_at INTEGER NOT NULL,
    attempts INTEGER NOT NULL CHECK (attempts > 0),
    PRIMARY KEY (scope, subject_key)
) WITHOUT ROWID;

CREATE INDEX authentication_budgets_expiration ON authentication_budgets (expires_at);

CREATE TABLE security_audit_events (
    id INTEGER PRIMARY KEY,
    administrator_id INTEGER REFERENCES administrators(id) ON DELETE SET NULL,
    event TEXT NOT NULL CHECK (event IN (
        'password_accepted', 'password_rejected', 'mfa_accepted', 'mfa_rejected',
        'recovery_rejected', 'recovery_codes_rejected', 'logout', 'sessions_revoked',
        'limit_reached', 'totp_enrolled', 'recovery_code_used', 'recovery_codes_replaced', 'cli_recovery'
    )),
    occurred_at INTEGER NOT NULL,
    origin_key TEXT CHECK (origin_key IS NULL OR length(origin_key) = 64)
);

INSERT INTO security_audit_events (id, administrator_id, event, occurred_at)
SELECT id, administrator_id, event, occurred_at FROM administrator_mfa_events;

CREATE INDEX security_audit_events_retention ON security_audit_events (occurred_at, id);
DROP TABLE administrator_mfa_events;
