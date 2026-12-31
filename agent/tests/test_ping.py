import json
import logging
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
from pathlib import Path

from agent.src import server

REQUEST_ID = "4a1be4bf-8a33-4511-82fa-e9b6ce567193"
PING = {"version": 1, "request_id": REQUEST_ID, "operation": "ping", "params": {}}
PONG = {"version": 1, "request_id": REQUEST_ID, "ok": True, "result": {"status": "ok"}}


def wire(request=PING):
    return json.dumps(request).encode("utf-8") + b"\n"


class ProtocolTests(unittest.TestCase):
    def test_ping(self):
        self.assertEqual(server.parse_request(wire()), (REQUEST_ID, "ok"))

    def test_inventory(self):
        request = PING | {"operation": "components.inventory"}
        self.assertEqual(server.parse_request(wire(request)), (REQUEST_ID, "inventory"))
        self.assertEqual(server.parse_request(wire(request | {"params": {"unit": "other"}})),
                         (REQUEST_ID, "invalid_request"))
        with patch.object(server.subprocess, "run") as run:
            run.side_effect = [subprocess.CompletedProcess([], 1, "nginx installed\nredis-server installed\n"),
                               subprocess.CompletedProcess([], 0,
                                  "Id=vps-control-panel-web.service\nActiveState=active\nLoadState=loaded\n\n"
                                  "Id=redis-server.service\nActiveState=inactive\nLoadState=masked\n")]
            states = server.component_inventory()
            self.assertEqual(states["redis"], "masked")
            self.assertEqual(states["nginx"], "active")
            self.assertEqual(states["certbot"], "absent")
            self.assertEqual(states["sftp-password"],"absent")
        with patch.object(server.subprocess,"run",return_value=subprocess.CompletedProcess([],1,"libpam-pwdfile installed\n")):
            self.assertEqual(server.component_inventory()["sftp-password"],"installed")

    def test_python_runtime_requires_all_packages(self):
        for installed,expected in (("nginx installed\npython3-venv installed\n","unknown"),
                                   ("nginx installed\n","absent"),
                                   ("nginx installed\npython3-venv installed\ngunicorn installed\nuvicorn installed\n","installed")):
            with patch.object(server.subprocess,"run") as run:
                run.side_effect=[subprocess.CompletedProcess([],1,installed),subprocess.CompletedProcess([],0,"")]
                self.assertEqual(server.component_inventory()["python"],expected)


    def test_status(self):
        request=PING | {"operation":"python.status","params":{"id":REQUEST_ID}}
        self.assertEqual(server.parse_request(wire(request)),(REQUEST_ID,"status"))
        self.assertEqual(server.parse_request(wire(request|{"params":{"id":"../bad"}})),(REQUEST_ID,"invalid_request"))

    def test_component_prepare_protocol(self):
        request=PING | {"operation":"components.prepare","params":{"component":"python"}}
        self.assertEqual(server.parse_request(wire(request)),(REQUEST_ID,"component_prepare"))
        for component in ("mariadb","redis","certbot"):
            self.assertEqual(server.parse_request(wire(request|{"params":{"component":component}})),(REQUEST_ID,"component_prepare"))
        for params in ({"component":"mysql"},{"component":"python","package":"anything"},{"component":[]},{}):
            self.assertEqual(server.parse_request(wire(request|{"params":params})),(REQUEST_ID,"invalid_request"))
        self.assertEqual(server.parse_request(wire(PING|{"operation":"components.status","params":{"id":REQUEST_ID}})),(REQUEST_ID,"component_status"))
        self.assertEqual(server.parse_request(wire(PING|{"operation":"components.status","params":{"id":"../bad"}})),(REQUEST_ID,"invalid_request"))

    def test_dependency_maintenance_contract(self):
        plan={"action":"plan","component":"python"}
        apply={"action":"apply","component":"sftp-password","approval":"a"*64,"snapshot":True}
        smoke={"action":"sftp-smoke","component":"sftp-password","snapshot":True}
        python_smoke={"action":"python-smoke","component":"python","snapshot":True}
        request=PING|{"operation":"components.maintenance","params":plan}
        for valid in (plan,apply,smoke,python_smoke):
            self.assertEqual(server.parse_request(wire(request|{"params":valid})),(REQUEST_ID,"component_maintenance"))
        for bad in (plan|{"command":"id"},plan|{"component":"redis"},apply|{"snapshot":1},apply|{"approval":"bad"},apply|{"package":"curl"},
                    smoke|{"component":"python"},smoke|{"snapshot":False},smoke|{"external":True},
                    python_smoke|{"component":"sftp-password"},python_smoke|{"snapshot":False},python_smoke|{"entry":"arbitrary"}):
            self.assertEqual(server.parse_request(wire(request|{"params":bad})),(REQUEST_ID,"invalid_request"))
        self.assertEqual(server.parse_request(wire(PING|{"operation":"hosting.python-info"})),(REQUEST_ID,"hosting_python_info"))
        self.assertEqual(server.parse_request(wire(PING|{"operation":"hosting.python-info","params":{"override":True}})),(REQUEST_ID,"invalid_request"))
        self.assertEqual(server.parse_request(wire(PING|{"operation":"components.dependencies"})),(REQUEST_ID,"dependency_overview"))
        self.assertEqual(server.parse_request(wire(PING|{"operation":"components.dependencies","params":{"job":REQUEST_ID}})),(REQUEST_ID,"invalid_request"))
        review={"component":"review","action":"review-plan"}
        clear={"component":"review","action":"review-apply","approval":"a"*64,"snapshot":True}
        for params in (review,clear):
            self.assertEqual(server.parse_request(wire(request|{"params":params})),(REQUEST_ID,"component_maintenance"))
        for params in (review|{"force":True},clear|{"snapshot":False},clear|{"approval":"bad"}):
            self.assertEqual(server.parse_request(wire(request|{"params":params})),(REQUEST_ID,"invalid_request"))
        valid_review={"blocked":True,"safe":True,"cause":"before-mutation","approval":"a"*64}
        self.assertEqual(server.review_plan(valid_review),valid_review)
        with self.assertRaises(ValueError):server.review_plan(valid_review|{"cause":"apt-review"})
        value={"component":"python","upgrades":[],"installations":[{"name":"gunicorn","to":"23.0.0-1"}],
               "active_build":197,"rollback_build":196,"approval":"a"*64}
        self.assertEqual(server.dependency_plan(value),value)
        for bad in (value|{"ssh":"secret"},value|{"rollback_build":195},value|{"installations":[{"name":"../bad","to":"1"}]}):
            with self.assertRaises(ValueError):server.dependency_plan(bad)

    def test_dependency_summary_only_fixed_metadata(self):
        now=100
        valid={"component":"sftp-password","action":"sftp-smoke","job":REQUEST_ID,"status":"review","reason":"sftp-preflight","checked_at":99}
        self.assertEqual(server.dependency_summary(valid,"sftp-password",now),valid)
        for bad in (valid|{"secret":"provider"},valid|{"reason":"arbitrary output"},valid|{"status":"prepared"},
                    valid|{"reason":None},valid|{"checked_at":1000},valid|{"component":"python"}):
            self.assertIsNone(server.dependency_summary(bad,"sftp-password",now))

    @unittest.skipUnless(os.name=="posix","protected queue")
    def test_component_blocker_only_accepts_review(self):
        from types import SimpleNamespace
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);state=root/"state";queue=root/"queue";qa=root/"qa"
            state.mkdir();queue.mkdir();qa.mkdir();(state/"needs-review").write_text("blocked")
            original=Path.lstat
            def metadata(path):
                if path==state:return SimpleNamespace(st_mode=0o40755,st_uid=0)
                return original(path)
            with patch.object(server,"COMPONENT_RESULTS",state),patch.object(server,"COMPONENT_QUEUE",queue),patch.object(server,"QA_RESULTS",qa),patch.object(Path,"lstat",metadata):
                with self.assertRaises(OSError):server.queue_component(REQUEST_ID,{"component":"python","action":"plan"})
                with self.assertRaises(OSError):server.queue_component(REQUEST_ID,{"component":"sftp-password","action":"sftp-smoke","snapshot":True})
                with self.assertRaises(OSError):server.queue_component(REQUEST_ID,"redis")
                self.assertEqual(list(queue.iterdir()),[])
                result=server.queue_component(REQUEST_ID,{"component":"review","action":"review-plan"})
                self.assertEqual(result["status"],"queued")

    def test_review_attempt_projection(self):
        value={"job":REQUEST_ID,"status":"review-refused","reason":"stale-plan","checked_at":99}
        self.assertEqual(server.review_attempt(value,100),value)
        self.assertIsNone(server.review_attempt(value|{"reason":"raw private text"},100))
        self.assertIsNone(server.review_attempt(value|{"approval":"a"*64},100))
        self.assertIsNone(server.review_attempt(value|{"status":"review-cleared"},100))
        self.assertEqual(server.review_attempt(value|{"status":"review-cleared","reason":None},100)["status"],"review-cleared")

    def test_site_data_contract(self):
        valid={"kind":"files","action":"upload","slug":"sample","path":"hello.txt","content":"aGk="}
        request=PING|{"operation":"site.data.submit","params":valid}
        self.assertEqual(server.parse_request(wire(request)),(REQUEST_ID,"data_submit"))
        for bad in (valid|{"path":"../secret"},valid|{"content":"!"},valid|{"command":"id"},valid|{"slug":"../../etc"}):
            self.assertEqual(server.parse_request(wire(request|{"params":bad})),(REQUEST_ID,"invalid_request"))
        self.assertTrue(server.validate_site_data({"kind":"sqlite","action":"rows","slug":"sample","name":"app","table":"my table","offset":0}))
        self.assertFalse(server.validate_site_data({"kind":"sqlite","action":"rows","slug":"sample","name":"../db","table":"my table","offset":0}))
        for name in ("app.db","app.sqlite","app.sqlite3"):
            self.assertTrue(server.validate_site_data({"kind":"sqlite","action":"rows","slug":"sample","name":name,"table":"my table","offset":0}))
            self.assertTrue(server.validate_site_data({"kind":"sqlite","action":"tables","slug":"sample","name":name,"offset":0}))
            self.assertFalse(server.validate_site_data({"kind":"sqlite","action":"create","slug":"sample","name":name}))
            self.assertFalse(server.validate_site_data({"kind":"sqlite","action":"backup","slug":"sample","name":name,"backup":"copy"}))
        for name in ("../app.db","app.db-wal","app.DB","a/b.sqlite"):
            self.assertFalse(server.validate_site_data({"kind":"sqlite","action":"tables","slug":"sample","name":name,"offset":0}))

        self.assertEqual(server.parse_request(wire(PING|{"operation":"site.data.status","params":{"id":REQUEST_ID}})),(REQUEST_ID,"data_status"))

    def test_sftp_contract(self):
        import base64,struct
        key="ssh-ed25519 "+base64.b64encode(struct.pack(">I",11)+b"ssh-ed25519"+struct.pack(">I",32)+b"x"*32).decode()
        valid={"action":"grant","slug":"sample","fingerprint":"a"*64,"key":key}
        req=PING|{"operation":"sftp.submit","params":valid}
        self.assertEqual(server.parse_request(wire(req)),(REQUEST_ID,"sftp_submit"))
        for bad in (valid|{"key":"command=oops "+key},valid|{"key":key+"\n"},valid|{"fingerprint":"bad"},valid|{"command":"id"},valid|{"action":"shell"}):
            self.assertEqual(server.parse_request(wire(req|{"params":bad})),(REQUEST_ID,"invalid_request"))
        self.assertEqual(server.parse_request(wire(req|{"params":{"action":"revoke","slug":"sample","fingerprint":"a"*64}})),(REQUEST_ID,"sftp_submit"))
        self.assertEqual(server.parse_request(wire(PING|{"operation":"sftp.info","params":{"slugs":["sample"]}})),(REQUEST_ID,"sftp_info"))
        password={"action":"grant-password","slug":"sample","fingerprint":"a"*64,"ciphertext":"A"*512}
        self.assertEqual(server.parse_request(wire(req|{"params":password})),(REQUEST_ID,"sftp_submit"))
        for bad in (password|{"password":"plaintext"},password|{"hash":"synthetic"},password|{"key":key},password|{"ciphertext":"bad"}):
            self.assertEqual(server.parse_request(wire(req|{"params":bad})),(REQUEST_ID,"invalid_request"))

    def test_sftp_private_export_contract(self):
        import time
        req={"action":"private-refresh","slug":"sample","fingerprint":"a"*64}
        self.assertTrue(server.validate_sftp(req))
        self.assertTrue(server.validate_sftp(req|{"action":"private-clear"}))
        self.assertFalse(server.validate_sftp(req|{"path":"/etc"}))
        row={"slug":"sample","method":"password","login":"sample","private_export":{"files":2,"bytes":4096,"created_at":int(time.time())}}
        value={"status":"ready","password_ready":True,"records":[row]}
        self.assertEqual(server.sftp_metadata(value,["sample"])["records"],[row])
        for bad in ({"files":20,"bytes":1,"created_at":1},{"files":1,"bytes":2,"created_at":1,"path":"private"}):
            with self.assertRaises(ValueError):server.sftp_metadata(value|{"records":[row|{"private_export":bad}]},["sample"])

    def test_active_restore_contract(self):
        plan={"action":"backup-active-restore-plan","slug":"sample","fingerprint":"a"*64,"archive_id":"b"*64}
        apply=plan|{"action":"backup-active-restore-apply","approval":"c"*64,"snapshot":True,"downtime":True}
        self.assertTrue(server.validate_hosting(plan));self.assertTrue(server.validate_hosting(apply))
        for bad in (apply|{"downtime":False},apply|{"snapshot":False},apply|{"archive_id":"bad"},plan|{"command":"id"}):
            self.assertFalse(server.validate_hosting(bad))
        self.assertIn(plan["action"],server.BACKUP_ACTIONS)

    def test_sftp_mixed_metadata_and_feature_gate(self):
        from unittest.mock import patch
        legacy={"status":"ready","records":[{"slug":"sample","fingerprint":"SHA256:"+"A"*43}]}
        self.assertFalse(server.sftp_metadata(legacy,["sample"])["password_available"])
        mixed={"status":"ready","password_ready":True,"records":[{"slug":"sample","method":"password"},{"slug":"other","method":"key","fingerprint":"SHA256:"+"B"*43}]}
        self.assertEqual(server.sftp_metadata(mixed,["sample"]),{"available":True,"password_available":True,"records":[{"slug":"sample","method":"password"}]})
        for bad in (mixed|{"password_ready":"yes"},mixed|{"records":[{"slug":"sample","method":"password","hash":"secret"}]},mixed|{"records":[{"slug":"sample","method":"password","fingerprint":"SHA256:"+"A"*43}]}):
            with self.assertRaises(ValueError):server.sftp_metadata(bad,["sample"])
        alias=mixed|{"records":[{"slug":"sample","method":"password","login":"sample"},
                               {"slug":"other","method":"key","fingerprint":"SHA256:"+"B"*43,"login":"vps-site-other"}]}
        self.assertEqual(server.sftp_metadata(alias,["sample"])["records"],[{"slug":"sample","method":"password","login":"sample"}])
        for login in ("root","vps-site-other","a.b","admin","bad name","vps-test"):
            with self.assertRaises(ValueError):
                server.sftp_metadata(mixed|{"records":[{"slug":"sample","method":"password","login":login}]},["sample"])
        with self.assertRaises(ValueError):
            server.sftp_metadata(alias|{"records":[{"slug":"sample","method":"password","login":"sample"},{"slug":"other","method":"password","login":"sample"}]},["sample","other"])
        params={"action":"grant-password","slug":"sample","fingerprint":"a"*64,"ciphertext":"A"*512}
        with patch.object(server,"sftp_registry",return_value={"available":True,"password_available":False}),patch.object(server,"queue_site_job") as queue:
            with self.assertRaises(OSError):server.queue_sftp(REQUEST_ID,params)
            queue.assert_not_called()

    def test_log_enable_contract(self):
        params={"action":"logs-enable","slug":"sample","fingerprint":"a"*64}
        self.assertTrue(server.validate_hosting(params))
        for bad in (params|{"fingerprint":"unknown"},params|{"path":"/etc/php"},params|{"slug":"../bad"},params|{"command":"id"}):
            self.assertFalse(server.validate_hosting(bad))

    def test_php_profile_contract(self):
        params={"action":"php-profile","slug":"sample","fingerprint":"a"*64,"workers":1}
        self.assertTrue(server.validate_hosting(params))
        self.assertTrue(server.validate_hosting(params|{"workers":2}))
        for bad in (params|{"workers":True},params|{"workers":"1"},params|{"workers":0},
                    params|{"workers":3},params|{"fingerprint":"unknown"},params|{"path":"/etc/php"},
                    params|{"slug":"../bad"}):
            self.assertFalse(server.validate_hosting(bad))

    def test_private_log_read_contract(self):
        params={"kind":"logs","action":"tail","slug":"sample","name":"php-error.log"}
        self.assertTrue(server.validate_site_data(params))
        for bad in (params|{"name":"../data"},params|{"name":"secret.txt"},params|{"action":"rotate"},params|{"path":"/etc/passwd"}):
            self.assertFalse(server.validate_site_data(bad))

    def test_sftp_recovery_scope(self):
        from unittest.mock import patch
        params={"action":"recover-first","slug":"sample","fingerprint":"a"*64}
        self.assertTrue(server.validate_sftp(params))
        self.assertFalse(server.validate_sftp(params|{"ciphertext":"A"*512}))
        with patch.object(server,"sftp_registry",return_value={"available":True}),patch.object(server,"queue_site_job") as queue:
            with self.assertRaises(OSError):server.queue_sftp(REQUEST_ID,params)
            queue.assert_not_called()
        with patch.object(server,"sftp_registry",return_value={"available":False}),patch.object(server,"queue_site_job") as queue:
            server.queue_sftp(REQUEST_ID,params)
            queue.assert_called_once()

    def test_python_deploy_contract(self):
        import base64,hashlib
        raw=b"def app(environ, start_response): pass"
        params={"action":"python-deploy","slug":"sample","fingerprint":"a"*64,"source":base64.b64encode(raw).decode(),
                "source_sha":hashlib.sha256(raw).hexdigest(),"snapshot":True}
        request=PING|{"operation":"hosting.submit"}
        self.assertEqual(server.parse_request(wire(request|{"params":params})),(REQUEST_ID,"hosting_submit"))
        for bad in (params|{"source_sha":"b"*64},params|{"source":"!"},params|{"snapshot":False},params|{"path":"/tmp/code.py"},params|{"fingerprint":"bad"}):
            self.assertEqual(server.parse_request(wire(request|{"params":bad})),(REQUEST_ID,"invalid_request"))

    def test_hosting_contract(self):
        request=PING|{"operation":"hosting.submit","params":{"action":"reserve","slug":"sample"}}
        self.assertEqual(server.parse_request(wire(request)),(REQUEST_ID,"hosting_submit"))
        self.assertEqual(server.parse_request(wire(request|{"params":{"action":"activate","slug":"sample"}})),(REQUEST_ID,"hosting_submit"))
        self.assertEqual(server.parse_request(wire(request|{"params":{"action":"dns-create","slug":"sample"}})),(REQUEST_ID,"hosting_submit"))
        self.assertEqual(server.parse_request(wire(request|{"params":{"action":"tls-enable","slug":"sample"}})),(REQUEST_ID,"hosting_submit"))
        for params in ({"slug":"sample","action":"shell"},{"slug":"../etc","action":"reserve"},
                       {"slug":"sample","action":"activate","domain":"other.test"},
                       {"slug":"sample","action":[]},{}):
            self.assertEqual(server.parse_request(wire(request|{"params":params})),(REQUEST_ID,"invalid_request"))
        request=PING|{"operation":"hosting.status","params":{"id":REQUEST_ID}}
        self.assertEqual(server.parse_request(wire(request)),(REQUEST_ID,"hosting_status"))
        self.assertEqual(server.parse_request(wire(request|{"params":{"id":"../secret"}})),(REQUEST_ID,"invalid_request"))


    def test_backup_status_read_only_contract(self):
        request=PING|{"operation":"hosting.submit"}
        self.assertEqual(server.parse_request(wire(request|{"params":{"action":"backup-status"}})),(REQUEST_ID,"hosting_submit"))
        for bad in ({"action":"backup-status","path":"/etc/shadow"},{"action":"backup-restore"},{"action":"backup-status","key":"unknown"}):
            self.assertEqual(server.parse_request(wire(request|{"params":bad})),(REQUEST_ID,"invalid_request"))

    def test_redis_site_contract(self):
        request=PING|{"operation":"hosting.submit"}
        params={"action":"redis-plan","slug":"sample","fingerprint":"a"*64,"operation":"activate"}
        self.assertEqual(server.parse_request(wire(request|{"params":params})),(REQUEST_ID,"hosting_submit"))
        apply=params|{"action":"redis-apply","approval":"b"*64,"snapshot":True}
        self.assertEqual(server.parse_request(wire(request|{"params":apply})),(REQUEST_ID,"hosting_submit"))
        for bad in (params|{"slug":"../sample"},params|{"operation":"flush"},params|{"socket":"/tmp/sock"},apply|{"snapshot":False},apply|{"approval":"bad"}):
            self.assertEqual(server.parse_request(wire(request|{"params":bad})),(REQUEST_ID,"invalid_request"))

    def test_redis_smoke_contract(self):
        request=PING|{"operation":"hosting.submit"}
        for params in ({"action":"redis-status"},{"action":"redis-smoke","snapshot":True}):
            self.assertEqual(server.parse_request(wire(request|{"params":params})),(REQUEST_ID,"hosting_submit"))
        for bad in ({"action":"redis-status","slug":"sample"},{"action":"redis-smoke"},{"action":"redis-smoke","snapshot":False},{"action":"redis-smoke","snapshot":True,"command":"flushall"}):
            self.assertEqual(server.parse_request(wire(request|{"params":bad})),(REQUEST_ID,"invalid_request"))

    def test_timezone_maintenance_contract(self):
        request=PING|{"operation":"hosting.submit"}
        for params in ({"action":"timezone-plan"},{"action":"timezone-apply","approval":"a"*64,"snapshot":True}):
            self.assertEqual(server.parse_request(wire(request|{"params":params})),(REQUEST_ID,"hosting_submit"))
        for bad in ({"action":"timezone-plan","zone":"Etc/UTC"},{"action":"timezone-apply","approval":"a"*64},
                    {"action":"timezone-apply","approval":"a"*64,"snapshot":False},{"action":"timezone-apply","approval":"a"*64,"snapshot":True,"zone":"UTC"}):
            self.assertEqual(server.parse_request(wire(request|{"params":bad})),(REQUEST_ID,"invalid_request"))

    def test_schema_maintenance_contract(self):
        request=PING|{"operation":"hosting.submit","params":{"action":"schema-plan"}}
        self.assertEqual(server.parse_request(wire(request)),(REQUEST_ID,"hosting_submit"))
        self.assertEqual(server.parse_request(wire(request|{"params":{"action":"schema-apply","approval":"a"*64}})),(REQUEST_ID,"hosting_submit"))
        for bad in ({"action":"schema-plan","slug":"sample"},{"action":"schema-apply","approval":"bad"},{"action":"schema-apply","approval":"a"*64,"command":"sql"}):
            self.assertEqual(server.parse_request(wire(request|{"params":bad})),(REQUEST_ID,"invalid_request"))

    def test_zone_protocol_no_site_or_plain_token(self):
        p={"action":"dns-zone-configure","zone_name":"example.net","zone_id":"a"*32,"ciphertext":"A"*512}
        req=PING|{"operation":"hosting.submit","params":p}
        self.assertEqual(server.parse_request(wire(req)),(REQUEST_ID,"hosting_submit"))
        self.assertEqual(server.parse_request(wire(req|{"params":{"action":"dns-zone-enable"}})),(REQUEST_ID,"hosting_submit"))
        for bad in (p|{"token":"secret"},p|{"slug":"sample"},p|{"ciphertext":"secret"},p|{"zone_id":"bad"}):
            self.assertEqual(server.parse_request(wire(req|{"params":bad})),(REQUEST_ID,"invalid_request"))
        query=PING|{"operation":"hosting.zones","params":{"offset":0}}
        self.assertEqual(server.parse_request(wire(query)),(REQUEST_ID,"hosting_zones"))
        self.assertEqual(server.parse_request(wire(query|{"params":{"offset":True}})),(REQUEST_ID,"invalid_request"))
        zone={"zone_id":"a"*32,"zone_name":"example.net","mode":"zone","legacy":False}
        self.assertEqual(server.zone_metadata([zone]),[zone])
        self.assertIsNone(server.zone_metadata([zone|{"token":"secret"}]))
        self.assertIsNone(server.zone_metadata([zone,zone]))

    def test_publication_request_fingerprint_and_retry(self):
        params={"slug":"sample","action":"publish","fingerprint":"a"*64,"retry":False}
        request=PING|{"operation":"hosting.submit","params":params}
        self.assertEqual(server.parse_request(wire(request)),(REQUEST_ID,"hosting_submit"))
        for bad in (params|{"retry":1},params|{"fingerprint":"bad"},params|{"slug":"../secret"},params|{"command":"shell"}):
            self.assertEqual(server.parse_request(wire(request|{"params":bad})),(REQUEST_ID,"invalid_request"))

    def test_cloudflare_configure_ciphertext_only(self):
        params={"slug":"sample","action":"dns-configure","zone_name":"example.net","zone_id":"a"*32,"ciphertext":"A"*512}
        request=PING|{"operation":"hosting.submit","params":params}
        self.assertEqual(server.parse_request(wire(request)),(REQUEST_ID,"hosting_submit"))
        for bad in (params|{"token":"secret"},params|{"ciphertext":"plaintext-token"},params|{"slug":"../secret"},
                    params|{"zone_id":"wrong"},params|{"zone_name":"example.net;id"}):
            self.assertEqual(server.parse_request(wire(request|{"params":bad})),(REQUEST_ID,"invalid_request"))

    def test_publication_site_status_contract(self):
        req=PING|{"operation":"hosting.publication-status","params":{"slugs":["sample"]}}
        self.assertEqual(server.parse_request(wire(req)),(REQUEST_ID,"hosting_publication_status"))
        for slugs in ([],["../secret"],["sample","sample"]):
            self.assertEqual(server.parse_request(wire(req|{"params":{"slugs":slugs}})),(REQUEST_ID,"invalid_request"))
        val={"slug":"sample","fingerprint":"a"*64,"job":REQUEST_ID,"stage":"dns","status":"running","updated_at":100}
        self.assertIsNotNone(server.publication_metadata(val,"sample",150))
        self.assertIsNone(server.publication_metadata(val|{"stage":"complete"},"sample",150))
        self.assertIsNone(server.publication_metadata(val|{"secret":"x"},"sample",150))
        self.assertIsNotNone(server.publication_metadata(val|{"stage":"runtime"},"sample",150))
        self.assertIsNone(server.publication_metadata(val|{"stage":"runtime-capacity"},"sample",150))
        self.assertIsNotNone(server.publication_metadata(val|{"stage":"runtime-capacity","status":"failed"},"sample",150))

    def test_tls_status_contract(self):
        req=PING|{"operation":"hosting.tls-status","params":{"slugs":["sample","site-two"]}}
        self.assertEqual(server.parse_request(wire(req)),(REQUEST_ID,"hosting_tls_status"))
        for slugs in ([],["../secret"],["sample","sample"],["sample"]*41,[None]):
            self.assertEqual(server.parse_request(wire(req|{"params":{"slugs":slugs}})),(REQUEST_ID,"invalid_request"))
        entry={"slug":"sample","domains":["example.net"],"checked_at":100,"expires_at":200}
        self.assertIsNotNone(server.tls_metadata(entry,"sample",150))
        self.assertIsNone(server.tls_metadata(entry,"other",150))
        self.assertIsNone(server.tls_metadata(entry|{"expires_at":True},"sample",150))
        self.assertIsNone(server.tls_metadata(entry|{"domains":["../secret"]},"sample",150))


    def test_activation(self):
        request=PING | {"operation":"python.activate","params":{"slug":"sample"}}
        self.assertEqual(server.parse_request(wire(request)),(REQUEST_ID,"activation"))
        for params in ({"slug":"../etc"},{"slug":"sample","command":"id"},{"slug":[]},{}):
            self.assertEqual(server.parse_request(wire(request|{"params":params})),(REQUEST_ID,"invalid_request"))

    def test_structured_errors(self):
        cases = (
            ({"version": 2}, "unsupported_version"),
            ({"version": True}, "invalid_request"),
            ({"params": {"secret": "not logged"}}, "invalid_request"),
            ({"params": []}, "invalid_request"),
            ({"operation": "unregistered"}, "unknown_operation"),
            ({"operation": 1}, "invalid_request"),
            ({"extra": 1}, "invalid_request"),
        )
        for changes, result in cases:
            with self.subTest(changes=changes):
                self.assertEqual(server.parse_request(wire(PING | changes)), (REQUEST_ID, result))

    def test_malformed_requests_do_not_echo_ids(self):
        for request in (
            b"{",
            b"\xff",
            b"[]",
            b'{"version":1,"version":2}',
            b'{"params":{"duplicate":1,"duplicate":2}}',
            b'{"version":NaN}',
            b"[" * 2000,
            wire(PING | {"request_id": REQUEST_ID.upper()}),
        ):
            with self.subTest(request=request[:80]):
                self.assertEqual(server.parse_request(request), (None, "invalid_request"))


@unittest.skipUnless(sys.platform.startswith("linux"), "requires Linux SO_PEERCRED")
class ConnectionTests(unittest.TestCase):
    def exchange(self, payload, expected_uid=None, wait=0.5):
        sender, receiver = socket.socketpair()
        uid = os.getuid() if expected_uid is None else expected_uid
        worker = threading.Thread(
            target=server.handle_connection,
            args=(receiver, uid, time.monotonic() + wait),
        )
        try:
            with sender:
                sender.settimeout(2)
                sender.sendall(payload)
                sender.shutdown(socket.SHUT_WR)
                worker.start()
                with sender.makefile("rb") as stream:
                    try:
                        return stream.read()
                    except ConnectionResetError:
                        # Linux can reset when the peer closes with unread bytes.
                        return b""
        finally:
            receiver.close()
            if worker.ident is not None:
                worker.join(2)
                self.assertFalse(worker.is_alive())

    def test_firewall_status_read_only_connection(self):
        request=PING|{"operation":"firewall.info"}
        with patch.object(server,"firewall_info",return_value={"status":"not-configured","checked_at":100}) as probe:
            answer=json.loads(self.exchange(wire(request)))
            self.assertTrue(answer["ok"]);self.assertEqual(answer["result"],{"status":"not-configured","checked_at":100})
            probe.assert_called_once()
            bad=json.loads(self.exchange(wire(request|{"params":{"command":"nft flush ruleset"}})))
            self.assertEqual(bad["error"],{"code":"invalid_request"})
            probe.assert_called_once()

    def test_authorized_peer_receives_one_line_then_eof(self):
        expected = json.dumps(PONG, separators=(",", ":")).encode("utf-8") + b"\n"
        self.assertEqual(self.exchange(wire() + wire()), expected)

    def test_wrong_uid_is_rejected_before_request_is_parsed(self):
        with self.assertLogs(server.LOG, level=logging.INFO) as logs:
            self.assertEqual(self.exchange(wire(), expected_uid=os.getuid() + 1), b"")
        self.assertIn("outcome=unauthorized_peer", logs.output[0])
        self.assertNotIn(REQUEST_ID, logs.output[0])

    def test_queue_errors_are_structured_without_private_details(self):
        from unittest.mock import patch
        params={"kind":"files","action":"download","slug":"sample","path":"index.php"}
        payload=wire(PING|{"operation":"site.data.submit","params":params})
        for error,code in ((OSError("QA automatic update pending"),"queue_busy"),(OSError("private filesystem detail"),"worker_unavailable")):
            with patch.object(server,"queue_site_data",side_effect=error):
                answer=json.loads(self.exchange(payload))
            self.assertEqual(answer["error"],{"code":code});self.assertFalse(answer["ok"])
            self.assertNotIn("private filesystem detail",json.dumps(answer))

    def test_error_does_not_echo_parameters(self):
        with self.assertLogs(server.LOG, level=logging.INFO) as logs:
            answer = json.loads(self.exchange(wire(PING | {"params": {"text": "private_value"}})))
        self.assertEqual(answer["error"], {"code": "invalid_request"})
        self.assertNotIn("private_value", logs.output[0])
        self.assertNotIn("private_value", json.dumps(answer))

    def test_frame_at_limit_and_over_limit(self):
        valid = wire().rstrip(b"\n")
        exact = valid + b" " * (server.MAX_MESSAGE - len(valid) - 1) + b"\n"
        self.assertEqual(json.loads(self.exchange(exact)), PONG)
        self.assertEqual(self.exchange(exact[:-1] + b" \n"), b"")

    def test_eof_without_terminator(self):
        self.assertEqual(self.exchange(wire()[:-1]), b"")

    def test_total_timeout_closes_partial_frame(self):
        sender, receiver = socket.socketpair()
        worker = threading.Thread(
            target=server.handle_connection,
            args=(receiver, os.getuid(), time.monotonic() + 0.2),
        )
        with sender:
            sender.settimeout(2)
            sender.sendall(b"{")
            with self.assertLogs(server.LOG, level=logging.INFO) as logs:
                worker.start()
                self.assertEqual(sender.recv(1), b"")
        worker.join(2)
        self.assertFalse(worker.is_alive())
        self.assertIn("outcome=timeout", logs.output[0])


@unittest.skipUnless(sys.platform.startswith("linux"), "requires a Linux Unix listener")
class UnixSocketTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = str(Path(temp.name) / "agent.sock")
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as listener:
            listener.bind(self.path)
            listener.listen(8)
            fd = listener.fileno()
            code = """
import os
import sys
from agent.src import server
fd = int(sys.argv[1])
os.dup2(fd, 3, inheritable=True)
if fd != 3:
    os.close(fd)
os.environ.update(LISTEN_PID=str(os.getpid()), LISTEN_FDS="1")
server.SOCKET_PATH = sys.argv[2]
with server.activated_listener() as listener:
    server.serve(listener, os.getuid())
"""
            daemon = subprocess.Popen(
                [sys.executable, "-c", code, str(fd), self.path], pass_fds=(fd,),
            )
        self.addCleanup(self.stop_daemon, daemon)

    @staticmethod
    def stop_daemon(daemon):
        daemon.terminate()
        try:
            daemon.wait(timeout=3)
        except subprocess.TimeoutExpired:
            daemon.kill()
            daemon.wait()

    @unittest.skipUnless(shutil.which("php"), "requires PHP CLI")
    def test_php_inventory(self):
        source = Path("src/app/Capacity.php").read_text(encoding="utf8")
        target = Path(self.path).with_suffix(".php")
        code = r"require $argv[1]; echo json_encode(\VpsControl\Capacity::componentStates());"
        for path, expected in ((self.path, "Ativo"), (self.path+".missing", "Indeterminado")):
            target.write_text(source.replace("/run/vps-control/agent.sock", path), encoding="utf8")
            output = subprocess.check_output(["php", "-r", code, str(target)], timeout=5)
            self.assertEqual(json.loads(output)["agente"], expected)

    def test_listening_unix_socket(self):
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
            client.settimeout(3)
            client.connect(self.path)
            client.sendall(wire())
            with client.makefile("rb") as stream:
                self.assertEqual(json.loads(stream.readline()), PONG)
                self.assertEqual(stream.read(), b"")

    @unittest.skipUnless(shutil.which("php"), "requires PHP CLI")
    def test_php_client(self):
        code = """
$socket = stream_socket_client('unix://' . $argv[1], $errno, $error, 3);
if ($socket === false) { exit(1); }
stream_set_timeout($socket, 3);
fwrite($socket, $argv[2] . "\\n");
echo stream_get_contents($socket);
"""
        output = subprocess.check_output(
            ["php", "-r", code, self.path, wire().decode("utf-8").strip()],
            timeout=5,
        )
        self.assertEqual(json.loads(output), PONG)


if __name__ == "__main__":
    unittest.main()
