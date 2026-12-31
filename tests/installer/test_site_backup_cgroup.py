import os,unittest
from site_backup_cgroup import UNIT,MEM,limits,membership,admit,stage_mount,shmem_bytes,plan_policy,exact_members,ChildDisappeared
from site_hosting_transaction import TransactionError

class CgroupTests(unittest.TestCase):
    def values(self):
        return {"cgroup.type":"domain\n","cgroup.subtree_control":"\n",
                "memory.swap.max":"0\n","memory.swap.current":"0\n",
                "memory.zswap.max":"0\n","memory.zswap.current":"0\n",
                "memory.max":str(256*MEM)+"\n","memory.current":str(24*MEM)+"\n"}
    def test_only_exact_missing_child_can_be_reaped(self):
        parent=os.getpid();child=parent+100000;stranger=child+1
        exact_members([str(parent),str(child)],{child:1234})
        with self.assertRaises(ChildDisappeared) as exc:
            exact_members([str(parent)],{child:1234})
        self.assertEqual(exc.exception.pids,{child})
        for members in ([str(parent),str(stranger)],[str(child)],["bad"]):
            with self.assertRaises(TransactionError) as exc:
                exact_members(members,{child:1234})
            self.assertNotIsInstance(exc.exception,ChildDisappeared)
    def test_exact_membership(self):
        self.assertEqual(membership("0::"+UNIT+"\n"),UNIT)
        for wrong in ("0::/\n","0::"+UNIT+"/nested\n","0::"+UNIT+"-other\n","1:memory:/x\n0::"+UNIT+"\n"):
            with self.assertRaises(TransactionError):membership(wrong)
    def test_zero_swap_zswap_and_finite_memory(self):
        row=self.values();self.assertEqual(limits(row.__getitem__),{"maximum":256*MEM,"current":24*MEM})
        for key,value in (("memory.swap.max","max\n"),("memory.swap.current","4096\n"),("memory.zswap.max","1\n"),
                          ("memory.zswap.current","4096\n"),("memory.max","max\n"),("memory.max",str(64*MEM)+"\n"),
                          ("cgroup.type","threaded\n"),("cgroup.subtree_control","+memory\n")):
            with self.subTest(key=key),self.assertRaises(TransactionError):limits({**row,key:value}.__getitem__)
    def test_missing_controller_refuses(self):
        row=self.values();del row["memory.zswap.max"]
        with self.assertRaises(KeyError):limits(row.__getitem__)
    def test_capacity_requires_full_plaintext_and_headroom(self):
        value=limits(self.values().__getitem__)
        self.assertTrue(admit(32*MEM,40*MEM,value))
        with self.assertRaises(TransactionError):admit(100*MEM,108*MEM,value)

    def test_private_stage_requires_noswap_and_noexec(self):
        row="90 30 0:28 / /run/vps-control-site-backup rw,nosuid,nodev,noexec - tmpfs tmpfs rw,noswap,size=65536k"
        self.assertTrue(stage_mount(row))
        for bad in (row.replace(",noswap",""),row.replace(",noexec",""),row.replace("/run/vps-control-site-backup","/run"),
                    row+"\n"+row.replace("/run/vps-control-site-backup","/run/vps-control-site-backup/nested")):
            with self.assertRaises(TransactionError):stage_mount(bad)
    def test_shmem_counter_exact(self):
        self.assertEqual(shmem_bytes("anon 1024\nshmem 3145728\nfile 4000000\n"),3145728)
        for bad in ("anon 0\n","shmem max\n","shmem 0\nshmem 1\n"):
            with self.assertRaises(TransactionError):shmem_bytes(bad)

    def test_plan_bind_stable_with_varying_current_usage(self):
        proof=limits(self.values().__getitem__)
        self.assertEqual(plan_policy(proof),plan_policy({**proof,"current":proof["current"]+MEM}))
        self.assertNotEqual(plan_policy(proof),plan_policy({**proof,"maximum":proof["maximum"]+MEM}))
        with self.assertRaises(TransactionError):plan_policy({**proof,"current":proof["maximum"]})
