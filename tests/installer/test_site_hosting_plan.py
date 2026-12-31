"""Validate inert public HTTP plans before any privileged activation."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "installer/debian"))
from site_hosting_plan import plan,match_http_plan
from site_publication_runner import rollback_record
from site_specs import SiteSpec


def dns(name, a=None, aaaa=None):
    a = ["8.8.8.8"] if a is None else a
    aaaa = [] if aaaa is None else aaaa
    return {"domain": name, "A": {"status": "resolvido" if a else "sem_registro", "addresses": a},
            "AAAA": {"status": "resolvido" if aaaa else "sem_registro", "addresses": aaaa}}


class HostingPlanTests(unittest.TestCase):
    def setUp(self):
        self.site = SiteSpec("alpha", "alpha.example.com")
        self.names = ["www.alpha.example.com", self.site.domain]
        self.answers = {name: dns(name) for name in self.names}

    def test_aliases_share_php_pool_and_are_exact(self):
        result = plan(self.site, self.names, {"8.8.8.8"}, self.answers, set())
        self.assertEqual(result["domains"], [self.site.domain, self.names[0]])
        self.assertTrue(result["requires_activation"])
        files = result["files"]
        web = files["etc/nginx/sites-available/vps-site-alpha.conf"]
        pool = files["etc/php/8.4/fpm/pool.d/vps-site-alpha.conf"]
        self.assertEqual(web.count("listen 80;"), 2)
        self.assertNotIn("127.0.0.1:8080", web)
        self.assertNotIn("listen [::]:80;", web)
        self.assertEqual(web.count("root " + self.site.root + ";"), 2)
        self.assertEqual(web.count("fastcgi_pass unix:" + self.site.socket + ";"), 2)
        self.assertEqual(pool.count("[vps-site-alpha]"), 1)
        for block, name in zip(web.split("server {")[1:], result["domains"], strict=True):
            self.assertIn("server_name " + name + ";", block)
            self.assertIn("if ($host != " + name + ") { return 444; }", block)
            self.assertLess(block.index("location ~ /\\."), block.index("location ~ \\.php"))
            self.assertIn("index index.php index.html;", block)

    def test_exact_variant_and_legacy_match(self):
        args=(self.site,self.names,{"8.8.8.8"},self.answers,set())
        old=plan(*args);light=plan(*args,workers=1)
        pool="etc/php/8.4/fpm/pool.d/vps-site-alpha.conf"
        self.assertEqual(light["files"][pool],old["files"][pool].replace("pm.max_children = 2","pm.max_children = 1"))
        for candidate,workers in ((old,2),(light,1),(plan(*args,private_logs=True),2),(plan(*args,workers=1,private_logs=True),1)):
            record=rollback_record(candidate)
            self.assertEqual(match_http_plan(*args,record,status="rolled_back"),(candidate,workers))
            record["status"]="active"
            self.assertEqual(match_http_plan(*args,record,status="active"),(candidate,workers))
            record["files"][pool]="0"*64
            with self.assertRaises(RuntimeError):match_http_plan(*args,record,status="active")
        for invalid in (0,3,True,"1"):
            with self.assertRaises(ValueError):plan(*args,workers=invalid)

    def test_dual_stack_listeners_are_explicit(self):
        answers = {name: dns(name, aaaa=["2001:4860:4860::8888"]) for name in self.names}
        result = plan(self.site, self.names, {"8.8.8.8", "2001:4860:4860::8888"}, answers, set())
        web = result["files"]["etc/nginx/sites-available/vps-site-alpha.conf"]
        self.assertIn("listen [::]:80;", web)

    def test_reject_mismatch_collision_injection_and_local(self):
        wrong = dict(self.answers)
        wrong[self.names[0]] = dns(self.names[0], a=["1.1.1.1"])
        for names, answers, occupied in [
            (self.names, wrong, set()),
            (self.names, self.answers, {"WWW.ALPHA.EXAMPLE.COM"}),
            ([self.site.domain] * 2, self.answers, set()),
            ([self.site.domain, "x.example.com; include evil"], self.answers, set()),
            ([self.names[0]], self.answers, set()),
            (self.names, {}, set()),
        ]:
            with self.subTest(names=names, occupied=occupied), self.assertRaises(ValueError):
                plan(self.site, names, {"8.8.8.8"}, answers, occupied)
        with self.assertRaises(ValueError):
            plan(SiteSpec("alpha", "alpha.test", local=True), self.names, {"8.8.8.8"}, self.answers, set())


if __name__ == "__main__":
    unittest.main()
