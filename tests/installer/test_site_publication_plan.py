import sys
from pathlib import Path
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"installer/debian"))
from site_publication_plan import PublicationTarget,next_stage
from site_specs import SiteSpec

class PublicationPlanTests(unittest.TestCase):
    def target(self,local=False):
        site=SiteSpec("sample","sample.test" if local else "sample.example.net",local=local)
        return PublicationTarget(1,100,site,(site.domain,))

    def test_automatic_public_sequence(self):
        t=self.target()
        for state,facts,stage in (("draft",(False,False,False,False),"reserve"),
                                  ("reserved",(True,False,False,False),"dns"),
                                  ("reserved",(True,True,False,False),"http"),
                                  ("active",(True,True,True,False),"ssl"),
                                  ("active",(True,True,True,True),"complete")):
            self.assertEqual(next_stage(t,state,**dict(zip(("account","dns","http","ssl"),facts))),stage)

    def test_local_never_publishes(self):
        self.assertEqual(next_stage(self.target(True),"reserved",account=True,dns=False,http=False,ssl=False),"complete")
        with self.assertRaises(ValueError):
            next_stage(self.target(True),"reserved",account=True,dns=True,http=False,ssl=False)

    def test_refuses_divergent_evidence(self):
        for state,facts in (("active",(True,False,True,False)),("active",(True,True,False,False)),
                            ("reserved",(False,False,False,False)),("draft",(False,True,False,False)),
                            ("reserved",(True,True,True,False)),("active",(True,True,False,True))):
            with self.subTest(state=state,facts=facts),self.assertRaises(ValueError):
                next_stage(self.target(),state,**dict(zip(("account","dns","http","ssl"),facts)))

    def test_identity_binds_every_name_and_creation(self):
        t=self.target()
        self.assertNotEqual(t.fingerprint,PublicationTarget(2,t.created_at,t.site,t.names).fingerprint)
        self.assertNotEqual(t.fingerprint,PublicationTarget(t.id,t.created_at+1,t.site,t.names).fingerprint)
        self.assertNotEqual(t.fingerprint,PublicationTarget(t.id,t.created_at,t.site,("alias.example.net",t.site.domain)).fingerprint)
        with self.assertRaises(ValueError):PublicationTarget(t.id,t.created_at,t.site,("alias.example.net",))

    def test_runtime_bound_identity_without_legacy_drift(self):
        t=self.target()
        self.assertEqual(t.fingerprint,"0fde535504477067730485198515d85dca8c0fb35e52214f4a46cbdc0a58be12")
        for runtime in ("python-wsgi","python-asgi"):
            candidate=PublicationTarget(t.id,t.created_at,t.site,t.names,runtime)
            self.assertNotEqual(candidate.fingerprint,t.fingerprint)
            with self.assertRaises(ValueError):next_stage(candidate,"draft",account=False,dns=False,http=False,ssl=False)
        self.assertNotEqual(PublicationTarget(t.id,t.created_at,t.site,t.names,"python-wsgi").fingerprint,
                            PublicationTarget(t.id,t.created_at,t.site,t.names,"python-asgi").fingerprint)

    def test_python_sequence_requires_independent_runtime_evidence(self):
        t=self.target()
        from site_publication_plan import successor
        py=PublicationTarget(t.id,t.created_at,t.site,t.names,"python-asgi")
        for state,facts,stage in (
            ("draft",(False,False,False,False,False),"reserve"),
            ("reserved",(True,False,False,False,False),"runtime"),
            ("reserved",(True,True,False,False,False),"runtime"),
            ("reserved",(True,False,False,False,True),"dns"),
            ("reserved",(True,True,False,False,True),"http"),
            ("active",(True,True,True,False,True),"ssl"),
            ("active",(True,True,True,True,True),"complete")):
            self.assertEqual(next_stage(py,state,**dict(zip(("account","dns","http","ssl","runtime_ready"),facts))),stage)
        with self.assertRaises(ValueError):next_stage(py,"active",account=True,dns=True,http=True,ssl=False,runtime_ready=False)
        with self.assertRaises(ValueError):next_stage(py,"draft",account=False,dns=False,http=False,ssl=False,runtime_ready=True)
        self.assertEqual(successor(py,"reserve"),"runtime")
        local=self.target(True);py=PublicationTarget(local.id,local.created_at,local.site,local.names,"python-wsgi")
        self.assertEqual(successor(py,"runtime"),"complete")
        self.assertEqual(next_stage(py,"reserved",account=True,dns=False,http=False,ssl=False,runtime_ready=True),"complete")
