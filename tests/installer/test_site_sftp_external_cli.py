import unittest,sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"installer/debian"))
from site_sftp_external_cli import command,UNIT,SCRIPT,status
from site_sftp_external_block import busy
class CLI(unittest.TestCase):
    def setUp(self):
        self.args=SimpleNamespace(slug="alpha",address="192.0.2.10",client="192.0.2.11",seconds=60,approval="a"*64,confirm=True,snapshot=True,console=True)
    def test_fixed_transient(self):
        argv=command(self.args,"1"*32)
        self.assertIn("--unit="+UNIT,argv)
        self.assertIn("--property=RuntimeMaxSec=150",argv)
        self.assertIn("--property=ExecStopPost=/usr/bin/python3 -I -B "+SCRIPT+" recover "+"1"*32,argv)
        self.assertIn("--property=Restart=no",argv)
    def test_explicit_approval(self):
        for k,v in (("confirm",False),("snapshot",False),("console",False),("approval","bad"),("seconds",601),("client","0.0.0.0")):
            row=SimpleNamespace(**{**vars(self.args),k:v})
            with self.assertRaises(ValueError):command(row,"1"*32)
    def test_blocker(self):
        for values,want in (((False,False),False),((True,),True),((False,True),True)):
            with patch("site_sftp_external_block.os.path.lexists",side_effect=values):self.assertEqual(busy(),want)

    def test_terminal_journal_is_not_final_receipt(self):
        for phase in ("closed","rolled_back"):
            job="1"*32
            with patch("site_sftp_external_cli.root"),patch("site_sftp_external_cli.os.path.lexists",return_value=True),patch("site_sftp_external_cli.load",return_value={"row":{"phase":phase}}):
                self.assertEqual(status(job),{"status":"closing","job":job})
