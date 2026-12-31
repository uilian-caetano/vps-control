"""Pure schema-5→6 migration contract; not an automatic updater action.

The caller must acquire maintenance/queue locks, verify two compatible
installed code revisions and a private backup, and obtain a distinct
administrative confirmation for the exact plan digest. This module has no
CLI or filesystem/service writes; SQLite changes are one transaction.
"""
import hashlib,json
from site_hosting_transaction import require
from site_publication_inventory import snapshot

APPLICATION_ID=0x56505343
COLUMNS=("id","slug","primary_domain","php_version","local_only","state","created_by","created_at")
DOMAIN_COLUMNS=("id","site_id","domain","created_at")
ADD_RUNTIME=("ALTER TABLE sites ADD COLUMN runtime TEXT NOT NULL DEFAULT 'php' "
             "CHECK (runtime IN ('php','python-wsgi','python-asgi'))")
SITE_SQL="""CREATE TABLE sites (
    id INTEGER PRIMARY KEY,
    slug TEXT NOT NULL COLLATE NOCASE UNIQUE,
    primary_domain TEXT NOT NULL COLLATE NOCASE UNIQUE,
    php_version TEXT NOT NULL CHECK (php_version = '8.4'),
    local_only INTEGER NOT NULL CHECK (local_only IN (0, 1)),
    state TEXT NOT NULL DEFAULT 'draft' CHECK (state IN ('draft', 'active', 'reserved')),
    created_by INTEGER NOT NULL REFERENCES administrators(id),
    created_at INTEGER NOT NULL
)"""
DOMAIN_SQL="""CREATE TABLE site_domains (
    id INTEGER PRIMARY KEY,
    site_id INTEGER NOT NULL REFERENCES sites(id) ON DELETE CASCADE,
    domain TEXT NOT NULL COLLATE NOCASE UNIQUE,
    created_at INTEGER NOT NULL
)"""
INDEX_SQL="CREATE INDEX site_domains_site_id ON site_domains(site_id)"


def canonical_sql(value):
    require(isinstance(value,str),"schema divergente")
    return " ".join(value.strip().rstrip(";").split())


def validate_db(db,version):
    require(db.execute("PRAGMA application_id").fetchone()==(APPLICATION_ID,)
            and db.execute("PRAGMA user_version").fetchone()==(version,)
            and db.execute("PRAGMA foreign_keys").fetchone()==(1,)
            and db.execute("PRAGMA integrity_check").fetchall()==[("ok",)]
            and db.execute("PRAGMA foreign_key_check").fetchone() is None,
            "SQLite invalido ou integridade divergente")
    site_cols=tuple(row[1] for row in db.execute("PRAGMA table_info(sites)"))
    domain_cols=tuple(row[1] for row in db.execute("PRAGMA table_info(site_domains)"))
    require(site_cols==COLUMNS+(("runtime",) if version==6 else ()) and domain_cols==DOMAIN_COLUMNS,
            "colunas inesperadas")
    if version==5:
        expected={"sites":SITE_SQL,"site_domains":DOMAIN_SQL,"site_domains_site_id":INDEX_SQL}
        for name,sql in expected.items():
            row=db.execute("SELECT sql FROM sqlite_master WHERE name=?",(name,)).fetchone()
            require(row is not None and canonical_sql(row[0])==canonical_sql(sql),"definicao SQLite divergente")
        require(not db.execute("SELECT 1 FROM sqlite_master WHERE type='trigger' AND tbl_name IN ('sites','site_domains')").fetchone(),
                "gatilho de inventario inesperado")
    else:
        runtime=db.execute("PRAGMA table_info(sites)").fetchall()[-1]
        require(runtime[1:6]==("runtime","TEXT",1,"'php'",0),"coluna runtime divergente")


def evidence(db):
    """Only inventory rows and fingerprints; no account/session credentials."""
    sites=db.execute("SELECT "+",".join(COLUMNS)+" FROM sites ORDER BY id LIMIT 101").fetchall()
    domains=db.execute("SELECT "+",".join(DOMAIN_COLUMNS)+" FROM site_domains ORDER BY id LIMIT 1001").fetchall()
    require(len(sites)<=100 and len(domains)<=1000,"inventario excede limite")
    fingerprints=[]
    for row in sites:
        target,state,_=snapshot(db,row[1])
        require(target.runtime=="php","migracao inicial nao admite runtime existente")
        fingerprints.append((target.fingerprint,state))
    return {"sites":sites,"domains":domains,"fingerprints":fingerprints}


def plan(db):
    validate_db(db,5);value=evidence(db)
    material={"from":5,"to":6,"sql":ADD_RUNTIME,"inventory":value}
    digest=hashlib.sha256(json.dumps(material,sort_keys=True,separators=(",",":")).encode("ascii")).hexdigest()
    return {"from":5,"to":6,"sites":len(value["sites"]),"domains":len(value["domains"]),"digest":digest}


def apply_in_transaction(db,expected_digest):
    """Apply only inside the caller's locked and backed-up transaction."""
    require(db.in_transaction,"transacao de migracao obrigatoria")
    expected=plan(db)
    require(expected["digest"]==expected_digest,"plano de migracao mudou")
    before=evidence(db)
    db.execute(ADD_RUNTIME)
    db.execute("PRAGMA user_version=6")
    validate_db(db,6)
    require(evidence(db)==before and db.execute("SELECT count(*) FROM sites WHERE runtime!='php'").fetchone()==(0,),
            "inventario ou identidade alterada")
    return {**expected,"status":"done"}


def migrate(db,expected_digest):
    """Transactional compare of approved inventory; rollback on any mismatch."""
    require(not db.in_transaction,"transacao externa inesperada")
    try:
        db.execute("BEGIN IMMEDIATE")
        result=apply_in_transaction(db,expected_digest)
        db.commit()
        return result
    except BaseException:
        db.rollback();raise
