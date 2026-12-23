CREATE TABLE checks (
    target TEXT NOT NULL CHECK(target IN ('http','https')),
    minute INTEGER NOT NULL,
    checked INTEGER NOT NULL CHECK(minute = checked / 60),
    outcome TEXT NOT NULL CHECK(outcome IN ('ok','http','protocol','timeout','offline','tls','expired','config')),
    expires INTEGER,
    elapsed_ms INTEGER NOT NULL,
    PRIMARY KEY(target,minute)
) STRICT, WITHOUT ROWID
