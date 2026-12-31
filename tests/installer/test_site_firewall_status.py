import sys
from pathlib import Path
BASE=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(BASE/"installer/debian"))
sys.path.insert(0,str(BASE/"agent/src"))
import json,os,sys,tempfile,unittest,uuid
from pathlib import Path
from unittest.mock import Mock,patch
from site_firewall_status import inspect,publish
from site_hosting_transaction import TransactionError

def inventory(*names):
    return json.dumps({"nftables":[{"metainfo":{"json_schema_version":1}},
        *[{"table":{"family":"inet","name":n,"handle":i+1}} for i,n in enumerate(names)]]})

class Tests(unittest.TestCase):
    def test_only_fixed_list_tables_and_no_foreign_rules(self):
        with tempfile.TemporaryDirectory() as root:
            marker=Path(root)/"marker"
            run=Mock(return_value=Mock(stdout=inventory("other")))
            self.assertEqual(inspect(runner=run,marker=marker,now=10),{"status":"not-configured","checked_at":10})
            run.assert_called_once()
            self.assertEqual(run.call_args.args[0],["/usr/sbin/nft","-j","-n","list","tables"])
            run.return_value.stdout=inventory("other","vps_control_guard")
            self.assertEqual(inspect(runner=run,marker=marker,now=11)["status"],"review")
            marker.write_text("unknown")
            run.return_value.stdout=inventory()
            self.assertEqual(inspect(runner=run,marker=marker,now=12)["status"],"review")
            self.assertEqual(marker.read_text(),"unknown")
    def test_unavailable_not_absent(self):
        run=Mock(side_effect=OSError("unavailable"))
        self.assertEqual(inspect(runner=run,now=10)["status"],"unavailable")
        for raw in ("{}", '{"nftables":[]}', inventory("other","other")):
            self.assertEqual(inspect(runner=Mock(return_value=Mock(stdout=raw)),now=10)["status"],"unavailable")
    def test_protocol_refuses_arguments_and_mutating_operation(self):
        import server
        request={"version":1,"request_id":str(uuid.uuid4()),"operation":"firewall.info","params":{}}
        parse=lambda:server.parse_request(json.dumps(request).encode())[1]
        self.assertEqual(parse(),"firewall_info")
        request["params"]={"command":"flush ruleset"};self.assertEqual(parse(),"invalid_request")
        request["params"]={};request["operation"]="firewall.apply";self.assertEqual(parse(),"unknown_operation")
    @unittest.skipUnless(os.geteuid()==0,"root metadata fixture")
    def test_atomic_projection_and_stale_unknown(self):
        import server
        with tempfile.TemporaryDirectory() as root:
            state=Path(root);state.chmod(0o750)
            publish({"status":"not-configured","checked_at":10},state=state)
            p=state/"status.json";self.assertEqual(p.stat().st_mode&0o777,0o640)
            with patch.object(server,"FIREWALL_STATUS",state):
                self.assertEqual(server.firewall_info(now=11)["status"],"not-configured")
                self.assertEqual(server.firewall_info(now=500)["status"],"stale")
                p.write_text("unknown")
                with self.assertRaises((ValueError,RuntimeError)):publish({"status":"not-configured","checked_at":12},state=state)
                self.assertEqual(p.read_text(),"unknown")
                self.assertEqual(server.firewall_info(now=12)["status"],"unavailable")
