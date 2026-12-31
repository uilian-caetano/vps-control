import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'installer/debian'))
from python_dependency_plan import propose,BUNDLE

class PythonDependencyPlanTests(unittest.TestCase):
    def setUp(self):
        self.upgrades=[f'Inst {name} [3.13.5-2] (3.13.5-2+deb13u5 Debian:13/stable [amd64])' for name in sorted(BUNDLE)]
        self.new=['Inst python3.13-venv (3.13.5-2+deb13u5 Debian:13/stable [amd64])',
                  'Inst python3-venv (3.13.5-1 Debian:13/stable [amd64])',
                  'Inst gunicorn (23.0.0-1 Debian:13/stable [all])','Inst uvicorn (0.32.0-3 Debian:13/stable [all])']
    def test_exact_coordinated_upgrade_plan_is_bound_to_hash(self):
        first=propose('\n'.join(self.upgrades+self.new),is_upgrade=lambda a,b:True)
        self.assertEqual({x['name'] for x in first['upgrades']},BUNDLE)
        self.assertEqual(len(first['fingerprint']),64)
        again=propose('\n'.join(reversed(self.upgrades+self.new)),is_upgrade=lambda a,b:True)
        self.assertEqual(first,again)
        modified=propose('\n'.join(self.upgrades+[line.replace('23.0.0-1','23.0.0-2') for line in self.new]),is_upgrade=lambda a,b:True)
        self.assertNotEqual(first['fingerprint'],modified['fingerprint'])
    def test_reject_partial_unknown_downgrade_and_removal(self):
        for lines in (self.upgrades[:-1]+self.new,
                      self.upgrades+self.new+['Inst openssh-server [1] (2 Debian:13 [amd64])'],
                      self.upgrades+self.new+['Remv nginx [1]'],
                      [l.replace('3.13.5-2+deb13u5','3.14.1-1') for l in self.upgrades]+self.new,
                      self.upgrades+[l.replace('3.13.5-2+deb13u5','3.13.5-2+deb13u4') for l in self.new]):
            with self.assertRaises(RuntimeError):propose('\n'.join(lines),is_upgrade=lambda a,b:True)
        with self.assertRaises(RuntimeError):propose('\n'.join(self.upgrades+self.new),is_upgrade=lambda a,b:False)
    def test_no_upgrade_fresh_install(self):
        self.assertEqual(propose('\n'.join(self.new))['upgrades'],[])
