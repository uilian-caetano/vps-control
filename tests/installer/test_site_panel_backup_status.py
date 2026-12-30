import os,sys,tempfile,unittest
from pathlib import Path
from datetime import datetime,timezone
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'installer/debian'))
from site_panel_backup_status import archives,project,status,ArchiveReview

class BackupStatusTests(unittest.TestCase):
    def test_exact_archive_metadata_no_content(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);now=int(datetime(2026,12,30,tzinfo=timezone.utc).timestamp())
            p=root/'panel-20261230-000000-abcdef123456.enc';p.write_bytes(b'fixture');p.chmod(0o600);os.utime(p,(now,now))
            self.assertEqual(archives(root,owner=os.geteuid(),now=now),[{'created_at':now,'mtime':now,'bytes':7}])
            p.chmod(0o644)
            with self.assertRaises(ValueError):archives(root,owner=os.geteuid(),now=now)
    def test_service_success_correlated_archive_only(self):
        timer={'LoadState':'loaded','ActiveState':'active','UnitFileState':'enabled'}
        service={'LoadState':'loaded','ActiveState':'inactive','Result':'success','ExecMainStatus':'0',
                 'ExecMainStartTimestampMonotonic':'900000000','ExecMainExitTimestampMonotonic':'950000000'}
        rows=[{'created_at':9910,'mtime':9940,'bytes':100}]
        self.assertEqual(project(rows,service,timer,now=10000,mono=1000)['status'],'recent')
        self.assertEqual(project([{'created_at':8000,'mtime':8000,'bytes':100}],service,timer,now=10000,mono=1000)['status'],'unknown')
        self.assertEqual(project(rows,{**service,'Result':'exit-code'},timer,now=10000,mono=1000)['status'],'review')
    def test_missing_and_running_not_verified(self):
        self.assertEqual(project([],{ 'LoadState':'not-found'},{},now=10000,mono=1000)['status'],'not-installed')
        self.assertEqual(project([],{ 'LoadState':'loaded','ActiveState':'activating'},{'LoadState':'loaded'},now=10000,mono=1000)['status'],'running')
    def test_failure_category_does_not_expose_private_data(self):
        def fail(*args):raise PermissionError("private fixture filename")
        self.assertEqual(status(read_unit=fail)['status'],'service-query')
        svc={'LoadState':'loaded','ActiveState':'inactive'}
        timer={'LoadState':'loaded','ActiveState':'active','UnitFileState':'enabled'}
        def read_timer_failure(name,props):
            if 'timer' in name:fail()
            return svc
        self.assertEqual(status(read_unit=read_timer_failure)['status'],'timer-query')
        result=status(read_unit=lambda name,props:timer if 'timer' in name else svc,read_archives=fail)
        self.assertEqual(result['status'],'archive-inventory')
        self.assertTrue(result['timer_ready']);self.assertIsNone(result['latest_at'])
        self.assertNotIn('private',repr(result))
    def test_strict_inventory_fixed_reason(self):
        svc={'LoadState':'loaded','ActiveState':'inactive'}
        timer={'LoadState':'loaded','ActiveState':'active','UnitFileState':'enabled'}
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);now=int(datetime(2026,12,30,tzinfo=timezone.utc).timestamp())
            def check(code):
                result=status(read_unit=lambda name,props:timer if 'timer' in name else svc,
                              read_archives=lambda:archives(root,owner=os.geteuid(),now=now))
                self.assertEqual(result['status'],code);self.assertTrue(result['timer_ready'])
                self.assertIsNone(result['latest_at'])
            root.chmod(0o755);check('archive-directory');root.chmod(0o700)
            p=root/'unknown-private-name';p.touch();check('archive-unknown-entry');p.unlink()
            p=root/('verify-'+'a'*16+'.sqlite3-wal');p.touch();check('archive-intermediate');p.unlink()
            p=root/'panel-20261230-000000-abcdef123456.enc';p.write_bytes(b'fixture');p.chmod(0o644);check('archive-metadata')
            p.chmod(0o600);os.utime(p,(now-1000,now-1000));check('archive-time')
            p.unlink()
            for i in range(8):
                p=root/f'panel-20261230-000000-{i:012x}.enc';p.write_bytes(b'fixture');p.chmod(0o600);os.utime(p,(now,now))
            check('archive-retention')
    def test_unknown_entry_never_hides_review_but_known_metadata_is_projected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);now=int(datetime(2026,12,30,tzinfo=timezone.utc).timestamp())
            p=root/'panel-20261230-000000-abcdef123456.enc';p.write_bytes(b'fixture');p.chmod(0o600);os.utime(p,(now,now))
            foreign=root/'unknown-private-name';foreign.symlink_to('/nonexistent')
            with self.assertRaises(ArchiveReview):archives(root,owner=os.geteuid(),now=now)
            timer={'LoadState':'loaded','ActiveState':'active','UnitFileState':'enabled'}
            svc={'LoadState':'loaded','ActiveState':'inactive','Result':'success','ExecMainStatus':'0',
                 'ExecMainStartTimestampMonotonic':'900000000','ExecMainExitTimestampMonotonic':'950000000'}
            result=status(read_unit=lambda name,props:timer if 'timer' in name else svc,
                          read_archives=lambda:archives(root,owner=os.geteuid(),now=now),
                          clock=lambda:now,monotonic=lambda:1000)
            self.assertEqual(result['status'],'archive-unknown-entry-recent')
            self.assertEqual(result['count'],1);self.assertNotIn('unknown-private-name',repr(result))
            self.assertTrue(foreign.is_symlink())
            p.chmod(0o644)
            result=status(read_unit=lambda name,props:timer if 'timer' in name else svc,
                          read_archives=lambda:archives(root,owner=os.geteuid(),now=now))
            self.assertEqual(result['status'],'archive-metadata')
            self.assertIsNone(result['latest_at'])
if __name__=='__main__':unittest.main()
