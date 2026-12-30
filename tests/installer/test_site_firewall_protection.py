import sys
from pathlib import Path
BASE=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(BASE/"installer/debian"))
sys.path.insert(0,str(BASE/"agent/src"))
import json,unittest
from unittest.mock import Mock
from site_firewall_protection import parse,protected,cloudflare_ranges,HOST,PATH
from site_firewall_plan import validate,plan
from site_hosting_transaction import TransactionError

def body(v4,v6):
    return json.dumps({"success":True,"errors":[],"result":{"ipv4_cidrs":v4,"ipv6_cidrs":v6}}).encode()

class Tests(unittest.TestCase):
    def test_both_families_and_protected_proxy_network(self):
        nets=parse(body(["104.16.0.0/13"],["2606:4700::/32"]))
        p=protected("8.8.8.8",["9.9.9.9"],nets,origin_proved=True)
        for address in ("104.16.0.1","2606:4700::1234","8.8.8.8","9.9.9.9"):
            with self.assertRaises(ValueError):plan([],"block",address,p)
        self.assertEqual(plan([],"block","1.1.1.1",p)["after"],["1.1.1.1"])
    def test_refuses_unproven_admin_or_incomplete_ranges(self):
        for admin,proof in (("127.0.0.1",True),("8.8.8.8",False),("::ffff:8.8.8.8",True),("104.16.0.1",True)):
            with self.assertRaises((ValueError,RuntimeError)):protected(admin,["9.9.9.9"],["104.16.0.0/13","2606:4700::/32"],origin_proved=proof)
        for raw in (body([],["2606:4700::/32"]),body(["0.0.0.0/0"],["2606:4700::/32"]),
                    body(["104.16.0.1/13"],["2606:4700::/32"]),body(["104.16.0.0/13","104.16.0.0/14"],["2606:4700::/32"])):
            with self.assertRaises((ValueError,RuntimeError)):parse(raw)
    def test_single_fixed_public_https_no_redirect_no_credential(self):
        connector=Mock();conn=connector.return_value;response=conn.getresponse.return_value
        response.status=200;response.read.return_value=body(["104.16.0.0/13"],["2606:4700::/32"])
        self.assertEqual(cloudflare_ranges(connect=connector),["104.16.0.0/13","2606:4700::/32"])
        self.assertEqual(connector.call_args.args,(HOST,443))
        self.assertEqual(conn.request.call_args.args,("GET",PATH))
        self.assertNotIn("Authorization",conn.request.call_args.kwargs["headers"])
        response.status=302
        with self.assertRaises(RuntimeError):cloudflare_ranges(connect=connector)
