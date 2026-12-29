import sqlite3
from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"installer/debian"))
from site_publication_inventory import snapshot,dns_ready

class InventoryTests(unittest.TestCase):
    def setUp(self):
        self.db=sqlite3.connect(":memory:");self.addCleanup(self.db.close)
        self.db.executescript("CREATE TABLE sites(id,created_at,primary_domain,local_only,state,slug); CREATE TABLE site_domains(site_id,domain); INSERT INTO sites VALUES(1,100,'sample.example.net',0,'reserved','sample'); INSERT INTO site_domains VALUES(1,'sample.example.net');")

    def test_snapshot_dns_readiness(self):
        target,state,occupied=snapshot(self.db,"sample")
        self.assertEqual(state,"reserved");self.assertEqual(occupied,set())
        answers={target.site.domain:{"domain":target.site.domain,"A":{"status":"resolvido","addresses":["8.8.8.8"]},"AAAA":{"status":"sem_registro","addresses":[]}}}
        self.assertTrue(dns_ready(target,{"8.8.8.8"},answers))
        self.assertFalse(dns_ready(target,{"1.1.1.1"},answers))
        with self.assertRaises(ValueError):dns_ready(target,{"8.8.8.8"},{})

    def test_alias_or_identity_change(self):
        first=snapshot(self.db,"sample")[0]
        self.db.execute("INSERT INTO site_domains VALUES(1,'alias.example.net')")
        second=snapshot(self.db,"sample")[0]
        self.assertNotEqual(first.fingerprint,second.fingerprint)
        self.db.execute("INSERT INTO site_domains VALUES(2,'alias.example.net')")
        with self.assertRaises(RuntimeError):snapshot(self.db,"sample")
