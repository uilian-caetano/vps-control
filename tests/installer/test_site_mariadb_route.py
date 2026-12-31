import sys
from pathlib import Path
BASE=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(BASE/"installer/debian"))
sys.path.insert(0,str(BASE/"agent/src"))
import unittest
from unittest.mock import patch
import server,hosting_worker
import hosting_runtime
import site_mariadb_host_maintenance as host
import site_mariadb_tenant_maintenance as tenant
from site_optional_database_plan import MARIADB_SOCKET

JOB="4a1be4bf-8a33-4511-82fa-e9b6ce567193";SHA="a"*64;SLUG="sample"
HOST_PLAN={"action":"mariadb-host-plan"}
HOST_APPLY={"action":"mariadb-host-apply","approval":SHA,"snapshot":True}
TENANT_PLAN={"action":"mariadb-tenant-plan","slug":SLUG,"fingerprint":"b"*64}
TENANT_APPLY={**TENANT_PLAN,"action":"mariadb-tenant-apply","approval":SHA,"snapshot":True}

class RouteTests(unittest.TestCase):
    def test_exact_protocol(self):
        for request in (HOST_PLAN,HOST_APPLY,TENANT_PLAN,TENANT_APPLY,{"action":"mariadb-host-status"}):
            self.assertTrue(server.validate_hosting(request))
            for addition in ({"sql":"DROP DATABASE arbitrary"},{"socket":"/tmp/user.sock"},{"password":"secret"},{"root":"/etc"}):
                self.assertFalse(server.validate_hosting({**request,**addition}))
        for request in (HOST_APPLY,TENANT_APPLY):
            self.assertFalse(server.validate_hosting({**request,"snapshot":False}))
            self.assertFalse(server.validate_hosting({**request,"approval":"wrong"}))
        self.assertFalse(server.validate_hosting({**TENANT_PLAN,"slug":"../etc"}))

    def test_lite_refuses_before_plan_or_apply(self):
        with patch.object(hosting_runtime,"total_memory",return_value=963*1024),patch.object(host,"plan") as hp,patch.object(host,"apply") as ha,patch.object(tenant,"plan") as tp,patch.object(tenant,"apply") as ta:
            for request in (HOST_PLAN,HOST_APPLY,TENANT_PLAN,TENANT_APPLY):
                self.assertEqual(hosting_worker.execute_mariadb(request,JOB),{"status":"failed","mariadb_result":"capacity"})
            for probe in (hp,ha,tp,ta):probe.assert_not_called()

    def test_host_exact_projection_and_no_baseline(self):
        with patch.object(hosting_runtime,"total_memory",return_value=2048*1024):
            value={"component":"mariadb","memory_mib":350,"socket":MARIADB_SOCKET,"approval":SHA}
            with patch.object(host,"plan",return_value=value) as probe:
                self.assertEqual(hosting_worker.execute_mariadb(HOST_PLAN,JOB),{"status":"done","mariadb_plan":{"scope":"host",**value}})
                probe.assert_called_once_with(JOB)
            with patch.object(host,"apply",return_value={"version":1,"status":"active","baseline":{"private":"never-return"}}) as probe:
                self.assertEqual(hosting_worker.execute_mariadb(HOST_APPLY,JOB),{"status":"done","mariadb_result":"host-active"})
                probe.assert_called_once_with(JOB,SHA,confirm=True,snapshot=True)
            with patch.object(host,"plan",return_value={**value,"socket":"/tmp/other"}) as _:
                self.assertEqual(hosting_worker.execute_mariadb(HOST_PLAN,JOB)["status"],"failed")

    def test_tenant_exact_identity_and_no_uid_projection(self):
        value={"site":SLUG,"database":"vps-"+SLUG,"user":"vps-site-"+SLUG,"authentication":"unix_socket","approval":SHA}
        with patch.object(hosting_runtime,"total_memory",return_value=2048*1024):
            with patch.object(tenant,"plan",return_value=value) as probe:
                result=hosting_worker.execute_mariadb(TENANT_PLAN,JOB)
                self.assertEqual(result,{"status":"done","mariadb_plan":{"scope":"tenant","fingerprint":"b"*64,**value}})
                probe.assert_called_once_with(SLUG,"b"*64,JOB)
            with patch.object(tenant,"plan",return_value={**value,"user":"root"}):
                self.assertEqual(hosting_worker.execute_mariadb(TENANT_PLAN,JOB)["status"],"failed")
            with patch.object(tenant,"apply",return_value={"slug":SLUG,"database":"vps-"+SLUG,"user":"vps-site-"+SLUG,"uid":1234}) as probe:
                self.assertEqual(hosting_worker.execute_mariadb(TENANT_APPLY,JOB),{"status":"done","mariadb_result":"tenant-created","mariadb_site":SLUG})
                probe.assert_called_once_with(SLUG,"b"*64,JOB,SHA,confirm=True,snapshot=True)

    def test_mutation_error_not_replayed(self):
        with patch.object(hosting_runtime,"total_memory",return_value=2048*1024),patch.object(host,"apply",side_effect=RuntimeError("host MariaDB exige revisao")) as probe:
            with self.assertRaises(RuntimeError):hosting_worker.execute_mariadb(HOST_APPLY,JOB)
            probe.assert_called_once()
