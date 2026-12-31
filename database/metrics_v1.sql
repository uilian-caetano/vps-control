CREATE TABLE samples (
    minute INTEGER PRIMARY KEY,
    sampled_at INTEGER NOT NULL CHECK (minute = sampled_at / 60),
    payload TEXT NOT NULL CHECK (length(payload) <= 8192)
) STRICT
