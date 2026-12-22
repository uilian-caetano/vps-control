CREATE TABLE administrators (
    id INTEGER PRIMARY KEY,
    username TEXT NOT NULL COLLATE NOCASE UNIQUE,
    password_hash TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE administrator_bootstrap (
    singleton INTEGER NOT NULL PRIMARY KEY CHECK (singleton = 1),
    completed_at TEXT NOT NULL
);
