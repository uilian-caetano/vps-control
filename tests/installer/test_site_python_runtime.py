import sys,json,os,sqlite3,tempfile,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'installer/debian'))
from site_python_runtime import record_for,check_record,configured_budget,verify_data
from site_publication_inventory import snapshot

class PythonRuntimeInventoryTests(unittest.TestCase):
    def setUp(self):
        self.db=sqlite3.connect(':memory:');self.addCleanup(self.db.close)
        self.db.executescript("""PRAGMA user_version=6; CREATE TABLE sites(id INTEGER PRIMARY KEY, created_at INTEGER,primary_domain TEXT,local_only INTEGER,state TEXT,slug TEXT,runtime TEXT); CREATE TABLE site_domains(site_id INTEGER,domain TEXT);
        INSERT INTO sites VALUES(1,100,'one.test',1,'reserved','one','python-wsgi'),(2,101,'two.example.net',0,'reserved','two','python-asgi'),(3,102,'three.test',1,'reserved','three','php');
        INSERT INTO site_domains VALUES(1,'one.test'),(2,'two.example.net'),(3,'three.test');""")
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        root=Path(self.temp.name);self.registry=root/'registry';self.registry.mkdir(mode=0o700);self.units=root/'units';self.units.mkdir(mode=0o700)
    def save(self,slug,phase='active'):
        target=snapshot(self.db,slug)[0];record=record_for(target,phase);path=self.registry/(slug+'.json');path.write_text(json.dumps(record));path.chmod(0o600)
        for name,body in record['units'].items():(self.units/name).write_text(body)
        return target,record
    def budget(self):
        return configured_budget(self.db,registry=self.registry,unit_dir=self.units,proof=lambda t,v,**kw:check_record(t,v).memory,empty=lambda *a,**kw:True)
    def test_count_reserved_and_active_python_socket_once(self):
        one,record=self.save('one')
        self.assertEqual(self.budget(),[192])
        self.save('two');self.db.execute("UPDATE sites SET state='active' WHERE slug='two'")
        self.assertEqual(self.budget(),[192,192])
        with self.assertRaises(RuntimeError):check_record(one,{**record,'memory_mib':96})
    def test_refuse_partial_or_legacy_resources(self):
        self.save('one','review')
        with self.assertRaises(RuntimeError):self.budget()
    def test_refuse_orphan_unit_and_missing_active(self):
        (self.units/'vps-python-foreign.socket').touch()
        with self.assertRaises(RuntimeError):self.budget()
        (self.units/'vps-python-foreign.socket').unlink()
        self.db.execute("UPDATE sites SET state='active' WHERE slug='two'")
        with self.assertRaises(RuntimeError):self.budget()
    def test_reject_modified_runtime_identity(self):
        target,record=self.save('one')
        self.db.execute("UPDATE sites SET runtime='python-asgi' WHERE slug='one'")
        with self.assertRaises(RuntimeError):self.budget()
    def test_python_data_directory_must_exist_and_remain_private(self):
        data=self.registry/'data'
        with self.assertRaises(OSError):verify_data(data,os.geteuid())
        data.mkdir(mode=0o700)
        self.assertTrue(verify_data(data,os.geteuid()))
        evidence=data/'existing.sqlite3';evidence.write_bytes(b'synthetic data')
        self.assertTrue(verify_data(data,os.geteuid()))
        self.assertEqual(evidence.read_bytes(),b'synthetic data')
        data.chmod(0o750)
        with self.assertRaises(RuntimeError):verify_data(data,os.geteuid())
        data.chmod(0o700)
        link=self.registry/'link';link.symlink_to(data)
        with self.assertRaises(RuntimeError):verify_data(link,os.geteuid())

class SocketFixture:
    def __init__(self,fail=False,rollback_fail=False):self.fail=fail;self.rollback_fail=rollback_fail;self.events=[]
    def preflight(self,target,unit_dir):self.events.append('preflight')
    def start(self,app,definitions,unit_dir):
        self.events.append('start')
        if self.fail:raise RuntimeError('synthetic start failure')
        return True
    def verify(self,app,definitions,unit_dir):self.events.append('verify');return True
    def stop(self,app,definitions,written,unit_dir):
        self.events.append('stop')
        if self.rollback_fail:raise RuntimeError('synthetic stop failure')
        return True
    def after_remove(self,target,unit_dir):self.events.append('prove-empty');return True


class PythonSocketTransactionTests(unittest.TestCase):
    def setUp(self):
        from site_publication_plan import PublicationTarget,SiteSpec
        from site_python_runtime import install_prepared_socket
        self.install=install_prepared_socket;self.target=PublicationTarget(1,100,SiteSpec('demo','demo.test',local=True),('demo.test',),'python-asgi')
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        root=Path(self.temp.name);self.registry=root/'registry';self.units=root/'units';self.units.mkdir(mode=0o700)
    def record(self):
        return json.loads((self.registry/'demo.json').read_text())
    def test_commit_after_verified_start(self):
        fixture=SocketFixture()
        self.install(self.target,runtime=fixture,registry=self.registry,unit_dir=self.units)
        self.assertEqual(self.record(),record_for(self.target,'active'))
        self.assertEqual(fixture.events,['preflight','start','verify'])
        self.assertEqual(len(list(self.units.iterdir())),2)
        with self.assertRaises(RuntimeError):self.install(self.target,runtime=fixture,registry=self.registry,unit_dir=self.units)
    def test_rollback_then_explicit_retry(self):
        fixture=SocketFixture(fail=True)
        with self.assertRaises(RuntimeError):self.install(self.target,runtime=fixture,registry=self.registry,unit_dir=self.units)
        self.assertEqual(self.record(),record_for(self.target,'rolled_back'))
        self.assertFalse(list(self.units.iterdir()))
        self.assertEqual(fixture.events,['preflight','start','stop','prove-empty'])
        with self.assertRaises(RuntimeError):self.install(self.target,runtime=fixture,registry=self.registry,unit_dir=self.units)
        self.install(self.target,runtime=SocketFixture(),registry=self.registry,unit_dir=self.units,retry=True)
        self.assertEqual(self.record(),record_for(self.target,'active'))
    def test_inconclusive_rollback_is_not_replayed(self):
        fixture=SocketFixture(fail=True,rollback_fail=True)
        with self.assertRaises(RuntimeError):self.install(self.target,runtime=fixture,registry=self.registry,unit_dir=self.units)
        self.assertEqual(self.record(),record_for(self.target,'review'))
        self.assertEqual(len(list(self.units.iterdir())),2)
        with self.assertRaises(RuntimeError):self.install(self.target,runtime=SocketFixture(),registry=self.registry,unit_dir=self.units,retry=True)
