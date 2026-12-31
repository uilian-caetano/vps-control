ALTER TABLE administrator_sessions ADD COLUMN recovery_failures INTEGER NOT NULL DEFAULT 0
    CHECK (recovery_failures BETWEEN 0 AND 5);

CREATE TABLE administrator_totp (
    administrator_id INTEGER PRIMARY KEY REFERENCES administrators(id) ON DELETE CASCADE,
    encrypted_secret TEXT NOT NULL,
    last_step INTEGER NOT NULL CHECK (last_step >= 0)
);

CREATE TABLE administrator_mfa_challenges (
    token_hash TEXT PRIMARY KEY REFERENCES administrator_sessions(token_hash) ON DELETE CASCADE,
    administrator_id INTEGER NOT NULL REFERENCES administrators(id) ON DELETE CASCADE,
    enrollment_secret TEXT,
    failures INTEGER NOT NULL DEFAULT 0 CHECK (failures BETWEEN 0 AND 4)
);

CREATE INDEX administrator_mfa_challenges_owner ON administrator_mfa_challenges (administrator_id);

CREATE TABLE administrator_recovery_codes (
    administrator_id INTEGER NOT NULL REFERENCES administrators(id) ON DELETE CASCADE,
    code_hash TEXT NOT NULL,
    PRIMARY KEY (administrator_id, code_hash)
);

CREATE TABLE administrator_mfa_events (
    id INTEGER PRIMARY KEY,
    administrator_id INTEGER NOT NULL REFERENCES administrators(id) ON DELETE RESTRICT,
    event TEXT NOT NULL CHECK (event IN ('totp_enrolled', 'recovery_code_used', 'recovery_codes_replaced', 'cli_recovery')),
    occurred_at INTEGER NOT NULL
);

-- Existing cookies belong to the password-only authentication flow.
DELETE FROM administrator_sessions;
