import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'installer/debian'))
from site_firewall_transaction import material,batch,apply,digest
from site_hosting_transaction import TransactionError
P=['8.8.8.8'];R='a'*64;S='b'*64
A={'present':False,'addresses':[]};B={'present':True,'addresses':['1.1.1.1']}

class Runtime:
    def __init__(self,fail=False,unknown=False):
        self.value=A;self.marker=False;self.records=[];self.commands=[];self.fail=fail;self.unknown=unknown
    def preflight(self):return self.value,P,self.marker,R,S
    def record(self,val,initial):self.records.append(val['phase'])
    def inventory(self,p):return self.value
    def check(self,cmd):return True
    def apply(self,cmd):
        self.commands.append(cmd)
        if self.unknown:
            self.value={'present':True,'addresses':['9.9.9.9']};return False
        self.value=B if self.value==A else A
        return True
    def protected(self,s):return not self.fail or self.value==A
    def commit(self,value):self.marker=value['present'];return True
    def ownership(self,value):return self.marker==value['present']
    def restore_marker(self,before,after):self.marker=before['present'];return True

class Tests(unittest.TestCase):
    def approval(self):return digest(material(A,'block','1.1.1.1',P,ownership=False,release=R,services=S))
    def test_fixed_narrow_batches_and_ownership(self):
        self.assertEqual(batch(A,B,P).splitlines(),['create table inet vps_control_guard',
            'add set inet vps_control_guard blocked4 { type ipv4_addr; }',
            'add set inet vps_control_guard blocked6 { type ipv6_addr; }',
            'add chain inet vps_control_guard input { type filter hook input priority -5; policy accept; }',
            'add rule inet vps_control_guard input ip saddr @blocked4 tcp dport { 80, 443 } counter drop',
            'add rule inet vps_control_guard input ip6 saddr @blocked6 tcp dport { 80, 443 } counter drop',
            'add element inet vps_control_guard blocked4 { 1.1.1.1 }'])
        self.assertEqual(batch(B,A,P),'delete table inet vps_control_guard\n')
        after={'present':True,'addresses':['1.1.1.1','9.9.9.9']}
        self.assertEqual(batch(B,after,P),'add element inet vps_control_guard blocked4 { 9.9.9.9 }\n')
        self.assertEqual(batch(after,B,P),'delete element inet vps_control_guard blocked4 { 9.9.9.9 }\n')
        for body in (batch(A,B,P),batch(B,A,P),batch(B,after,P)):
            self.assertNotIn('flush',body);self.assertNotIn('8443',body)
        with self.assertRaises(TransactionError):material(B,'block','9.9.9.9',P,ownership=False,release=R,services=S)
    def test_exact_approval_and_rollback(self):
        flags=dict(confirmed=True,snapshot=True,console=True)
        rt=Runtime()
        with self.assertRaises(TransactionError):apply(rt,'block','1.1.1.1','1'*32,'0'*64,**flags)
        self.assertFalse(rt.commands)
        self.assertEqual(apply(rt,'block','1.1.1.1','1'*32,self.approval(),**flags),{'status':'done','count':1})
        self.assertEqual(rt.records[-1],'done')
        rt=Runtime(fail=True)
        with self.assertRaises(RuntimeError):apply(rt,'block','1.1.1.1','1'*32,self.approval(),**flags)
        self.assertEqual(rt.commands,[batch(A,B,P),batch(B,A,P)]);self.assertEqual(rt.records[-1],'rolled_back')
    def test_ambiguous_failed_apply_never_removes_matching_external_table(self):
        rt=Runtime()
        def ambiguous(cmd):
            rt.commands.append(cmd);rt.value=B
            return False
        rt.apply=ambiguous
        with self.assertRaises(RuntimeError):apply(rt,'block','1.1.1.1','1'*32,self.approval(),confirmed=True,snapshot=True,console=True)
        self.assertEqual(len(rt.commands),1);self.assertEqual(rt.records[-1],'review')
    def test_no_rollback_of_unexpected_external_table(self):
        rt=Runtime(unknown=True)
        with self.assertRaises(RuntimeError):apply(rt,'block','1.1.1.1','1'*32,self.approval(),confirmed=True,snapshot=True,console=True)
        self.assertEqual(len(rt.commands),1);self.assertEqual(rt.records[-1],'review')
if __name__=='__main__':unittest.main()
