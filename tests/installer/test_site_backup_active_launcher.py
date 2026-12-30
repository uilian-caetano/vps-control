"""Read-only transient unit termination proof used before parent recovery."""
import sys,tempfile,unittest,subprocess
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"installer/debian"))
import site_backup_active_launcher as l
from site_hosting_transaction import TransactionError

class Tests(unittest.TestCase):
    def test_loaded_inactive_or_collected_exact_unit(self):
        with tempfile.TemporaryDirectory() as d:
            cgroup=Path(d)/"child"
            for code,output in (
                (0,"LoadState=loaded\nActiveState=inactive\nMainPID=0\n"),
                (0,"LoadState=loaded\nActiveState=failed\nMainPID=0\n"),
                (1,"LoadState=not-found\nActiveState=inactive\n"),
                (0,"LoadState=not-found\nActiveState=inactive\nMainPID=0\n"),
            ):
                with self.subTest(output=output),patch.object(l,"CGROUP",cgroup),patch.object(l.subprocess,"run",return_value=subprocess.CompletedProcess([],code,output,"")) as run:
                    self.assertTrue(l.child_stopped())
                    self.assertIn(l.NAME,run.call_args.args[0])
    def test_running_unknown_or_extra_cgroup_refused(self):
        with tempfile.TemporaryDirectory() as d:
            cgroup=Path(d)/"child"
            for code,output in (
                (0,"LoadState=loaded\nActiveState=active\nMainPID=42\n"),
                (0,"LoadState=loaded\nActiveState=inactive\nMainPID=42\n"),
                (0,"LoadState=loaded\nActiveState=inactive\n"),
                (1,"LoadState=not-found\nActiveState=inactive\nUnknown=x\n"),
                (1,"LoadState=not-found\n"),
            ):
                with self.subTest(output=output),patch.object(l,"CGROUP",cgroup),patch.object(l.subprocess,"run",return_value=subprocess.CompletedProcess([],code,output,"")):
                    with self.assertRaises(TransactionError):l.child_stopped()
            cgroup.mkdir();(cgroup/"cgroup.procs").write_text("42\n")
            with patch.object(l,"CGROUP",cgroup),patch.object(l.subprocess,"run",return_value=subprocess.CompletedProcess([],0,"LoadState=loaded\nActiveState=inactive\nMainPID=0\n","")):
                with self.assertRaises(TransactionError):l.child_stopped()
            with patch.object(l,"CGROUP",cgroup),patch.object(l.subprocess,"run",return_value=subprocess.CompletedProcess([],1,"LoadState=not-found\nActiveState=inactive\n","")):
                with self.assertRaises(TransactionError):l.child_stopped()
if __name__=="__main__":unittest.main()
