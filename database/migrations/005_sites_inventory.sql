CREATE TABLE sites (
    id INTEGER PRIMARY KEY,
    slug TEXT NOT NULL COLLATE NOCASE UNIQUE,
    primary_domain TEXT NOT NULL COLLATE NOCASE UNIQUE,
    php_version TEXT NOT NULL CHECK (php_version = '8.4'),
    local_only INTEGER NOT NULL CHECK (local_only IN (0, 1)),
    state TEXT NOT NULL DEFAULT 'draft' CHECK (state IN ('draft', 'active', 'reserved')),
    created_by INTEGER NOT NULL REFERENCES administrators(id),
    created_at INTEGER NOT NULL
);

CREATE TABLE site_domains (
    id INTEGER PRIMARY KEY,
    site_id INTEGER NOT NULL REFERENCES sites(id) ON DELETE CASCADE,
    domain TEXT NOT NULL COLLATE NOCASE UNIQUE,
    created_at INTEGER NOT NULL
);

CREATE INDEX site_domains_site_id ON site_domains(site_id);
