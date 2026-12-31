import copy,json,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"installer/debian"))
from site_sftp_external_plan import proposal
from site_firewall_inventory import expected_match
from site_sftp_external_guard_probe import prove,TABLE
class GuardProof(unittest.TestCase):
    def setUp(self):
        self.plan=proposal(enabled=True,address="192.0.2.10",observed_addresses=["192.0.2.10"],clients=["198.51.100.7"])
        common={"family":"inet","table":TABLE}
        p=expected_match("tcp","dport",2222);c={"counter":{"bytes":0,"packets":0}}
        self.data={"nftables":[{"metainfo":{"json_schema_version":1}},
            {"table":{"family":"inet","name":TABLE,"handle":1}},
            {"set":{**common,"name":"clients4","type":"ipv4_addr","elem":["198.51.100.7"],"handle":2}},
            {"chain":{**common,"name":"input","type":"filter","hook":"input","prio":-10,"policy":"accept","handle":3}},
            {"rule":{**common,"chain":"input","handle":4,"expr":[{"match":{"op":"==","left":{"meta":{"key":"iifname"}},"right":"lo"}},expected_match("ip","daddr","127.0.0.1"),p,c,{"return":None}]}},
            {"rule":{**common,"chain":"input","handle":5,"expr":[expected_match("ip","daddr","192.0.2.10"),expected_match("ip","saddr","@clients4"),p,c,{"return":None}]}},
            {"rule":{**common,"chain":"input","handle":6,"expr":[p,c,{"drop":None}]}}]}
    def test_exact(self):
        self.assertEqual(prove(json.dumps(self.data),self.plan)["rules"],[4,5,6])
        self.data["nftables"][6]["rule"]["expr"][1]["counter"]["bytes"]=1234
        self.assertEqual(prove(json.dumps(self.data),self.plan)["rules"],[4,5,6])
    def test_foreign_changes_denied(self):
        variants=[]
        for callback in (lambda x:x["nftables"].pop(),lambda x:x["nftables"].append(x["nftables"][-1]),
                         lambda x:x["nftables"][2]["set"]["elem"].append("198.51.100.9"),
                         lambda x:x["nftables"][3]["chain"].update(policy="drop"),
                         lambda x:x["nftables"][5]["rule"]["expr"].append({"accept":None}),
                         lambda x:x["nftables"][6]["rule"]["expr"].__setitem__(-1,{"accept":None}),
                         lambda x:x["nftables"][5]["rule"]["expr"][0]["match"].update(right="0.0.0.0")):
            y=copy.deepcopy(self.data);callback(y);variants.append(y)
        for v in variants:
            with self.assertRaises((RuntimeError,ValueError)):prove(json.dumps(v),self.plan)

    def test_timed_proof(self):
        row=self.data["nftables"][2]["set"]
        row.update(flags=["timeout"],timeout=180,elem=[{"elem":{"val":"198.51.100.7","expires":179}}])
        active=prove(json.dumps(self.data),self.plan,timeout=180)
        row["elem"][0]["elem"]["expires"]=1
        self.assertEqual(prove(json.dumps(self.data),self.plan,timeout=180),active)
        for expires in (0,181,True,"1"):
            row["elem"][0]["elem"]["expires"]=expires
            with self.assertRaises((RuntimeError,ValueError)):prove(json.dumps(self.data),self.plan,timeout=180)
        del row["elem"]
        self.assertEqual(prove(json.dumps(self.data),self.plan,timeout=180,active=False),active)
        with self.assertRaises((RuntimeError,ValueError)):prove(json.dumps(self.data),self.plan,timeout=180)
        row["elem"]=[]
        with self.assertRaises((RuntimeError,ValueError)):prove(json.dumps(self.data),self.plan,timeout=180,active=False)
