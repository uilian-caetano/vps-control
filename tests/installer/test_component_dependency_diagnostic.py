import subprocess,sys,unittest
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/"agent/src"),str(ROOT/"installer/debian")]
import component_worker
import site_dependency_maintenance as maintenance
class Tests(unittest.TestCase):
    def test_readonly_apt_exception_is_sanitized(self):
        for exc in (subprocess.TimeoutExpired(["apt","secret"],10),subprocess.CalledProcessError(1,["apt","secret"],stderr="private token"),OSError("private path")):
            with patch.object(maintenance,"run",side_effect=exc) as run:
                with self.assertRaises(RuntimeError) as result:maintenance.simulate_readonly("python3-venv")
                self.assertEqual(run.call_args.args[-3:],("-s","install","python3-venv"))
                self.assertEqual(component_worker.dependency_reason(result.exception,"plan"),"apt-command")
                self.assertNotIn("private",str(result.exception))
    def test_closed_reasons_only(self):
        for msg,code in [
          ("origem APT fora de Debian 13","apt-origin"),("runtime Python precisa atualizar como conjunto","apt-runtime"),
          ("instalacao fora do escopo ou pacote existente: hidden","apt-scope"),
          ("plano APT invalido","apt-format"),("simulacao com versoes fixadas mudou","apt-recheck"),
          ("any secret","plan")]:
            self.assertEqual(component_worker.dependency_reason(RuntimeError(msg),"plan"),code)
if __name__=="__main__":unittest.main()
