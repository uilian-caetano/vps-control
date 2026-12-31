import sys,unittest
from unittest.mock import patch
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'installer/debian'))
import site_dependency_maintenance as m
from python_dependency_plan import BUNDLE

class DependencyMaintenanceTests(unittest.TestCase):
    def setUp(self):
        self.before={n:'3.13.5-2' for n in BUNDLE}|{'nginx':'1.26.3','libssl3t64':'3.5.1'}
        self.upgrades=[f'Inst {n} [3.13.5-2] (3.13.5-2+deb13u5 Debian-Security:13/stable-security [amd64])' for n in sorted(BUNDLE)]
        self.new=['Inst python3.13-venv (3.13.5-2+deb13u5 Debian-Security:13/stable-security [amd64])',
                  'Inst python3-venv (3.13.5-1 Debian:13/stable [amd64])',
                  'Inst gunicorn (23.0.0-1 Debian:13/stable [all])',
                  'Inst uvicorn (0.32.0-3 Debian:13/stable [all])',
                  'Inst python3-h11 (0.14.0-1 Debian:13/stable [all])']
        self.pam='Inst libpam-pwdfile (2.0-1 Debian:13/stable [amd64])\nConf libpam-pwdfile (2.0-1 Debian:13/stable [amd64])'
    def parse(self,lines=None,before=None):
        return m.simulation('python','\n'.join(self.upgrades+self.new if lines is None else lines),self.before if before is None else before)
    def test_pinned_upgrade_and_new_dependencies(self):
        plan=self.parse()
        self.assertEqual(len(m.exact(plan)),9)
        self.assertIn('python3.13=3.13.5-2+deb13u5',m.exact(plan))
        self.assertEqual(plan,self.parse(list(reversed(self.upgrades+self.new))))
        after=dict(self.before)
        for target in plan['upgrades']+plan['installations']:after[target['name']]=target['to']
        self.assertTrue(m.expected_after(self.before,after,plan))
        for changed in (after|{'nginx':'1.27'},after|{'curl':'7.0'}):
            with self.assertRaises(RuntimeError):m.expected_after(self.before,changed,plan)
    def test_debian_point_release_real_empty_upgrade_marker(self):
        # Exact shape of a Debian 13.8 coordinated runtime simulation.
        upgrades=[l.replace('Debian-Security:13/stable-security','Debian:13.8/stable')
                  + (' []' if 'libpython3.13-minimal ' not in l else '') for l in self.upgrades]
        new=[l.replace('Debian-Security:13/stable-security','Debian:13.8/stable')
             .replace('Debian:13/stable','Debian:13.8/stable') for l in self.new]
        self.assertEqual(self.parse(upgrades+new),self.parse(self.upgrades+self.new))
        for suffix in (' [nginx]', ' [] []', ' [] other', ' [ ]'):
            with self.subTest(suffix=suffix),self.assertRaises(RuntimeError):
                self.parse([upgrades[0].removesuffix(' []')+suffix]+upgrades[1:]+new)
        for origin in ('Other:13.8/stable','Debian:13.8/stable, Other:13.8/stable',
                       'Debian:13.8/stable-backports'):
            with self.subTest(origin=origin),self.assertRaises(RuntimeError):
                self.parse([upgrades[0].replace('Debian:13.8/stable',origin)]+upgrades[1:]+new)
    def test_refuse_extra_origin_scope_and_states(self):
        for lines in (self.upgrades+self.new+['Inst redis-server (7.0 Debian:13/stable [amd64])'],
                      self.upgrades+self.new+['Conf nginx (1.26 Debian:13/stable [amd64])'],
                      self.upgrades+[l.replace('Debian:13/stable','Untrusted:13/stable') for l in self.new],
                      self.upgrades+[l.replace('Debian:13/stable','Debian:13/stable, Untrusted:13/stable') for l in self.new],
                      self.upgrades+[l.replace('Debian:13/stable','Debian:13/stable-backports') for l in self.new],
                      self.upgrades+self.new+['Remv nginx [1.26]'],
                      self.upgrades+self.new+[self.new[-1]]):
            with self.subTest(lines=lines):
                with self.assertRaises(RuntimeError):self.parse(lines)
        with self.assertRaises(RuntimeError):self.parse(before=self.before|{'python3-h11':'0.14.0-1'})
        with self.assertRaises(RuntimeError):self.parse(before=self.before|{'python3.13':'3.13.5-1'})
    def test_only_libpam_pwdfile_allowed(self):
        plan=m.simulation('sftp-password',self.pam,self.before)
        self.assertEqual(m.exact(plan),('libpam-pwdfile=2.0-1',))
        self.assertTrue(m.expected_after(self.before,self.before|{'libpam-pwdfile':'2.0-1'},plan))
        for body in (self.pam+'\nInst libpam0g [1.7] (1.8 Debian:13/stable [amd64])',
                     self.pam+'\nInst python3-h11 (1.0 Debian:13/stable [all])',
                     self.pam.replace('Debian:13','Other:13')):
            with self.assertRaises(RuntimeError):m.simulation('sftp-password',body,self.before)
    def test_libuv_native_dependency_requires_new_uvloop_and_no_upgrade(self):
        library='Inst libuv1t64 (1.50.0-2 Debian:13/stable [amd64])'
        uvloop='Inst python3-uvloop (0.21.0+ds1-3 Debian:13/stable [amd64])'
        plan=self.parse(self.upgrades+self.new+[uvloop,library])
        self.assertIn('libuv1t64=1.50.0-2',m.exact(plan))
        with self.assertRaises(RuntimeError):self.parse(self.upgrades+self.new+[library])
        with self.assertRaises(RuntimeError):self.parse(self.upgrades+self.new+[uvloop,library],self.before|{'libuv1t64':'1.49.0-1'})
        with self.assertRaises(RuntimeError):self.parse(self.upgrades+self.new+[uvloop,library.replace('Inst libuv1t64','Inst libuv1t64 [1.49.0-1]')])
    def test_apply_never_reaches_host_without_confirmation(self):
        with patch.object(m,'check_host') as check:
            for confirm,snapshot,approval in [(False,True,'a'*64),(True,False,'a'*64),(True,True,'wrong')]:
                with self.assertRaises(RuntimeError):m.apply('python',approval,confirm=confirm,snapshot_confirmed=snapshot)
            check.assert_not_called()
