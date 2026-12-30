import copy,json,sys,unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'installer/debian'))
from site_firewall_inventory import prove,read_owned,expected_match,TABLE
from site_hosting_transaction import TransactionError

def fixture():
    rows=[{'metainfo':{'json_schema_version':1}},
          {'table':{'family':'inet','name':TABLE,'handle':1}},
          {'set':{'family':'inet','table':TABLE,'name':'blocked4','type':'ipv4_addr','elem':['1.1.1.1'],'handle':2}},
          {'set':{'family':'inet','table':TABLE,'name':'blocked6','type':'ipv6_addr','handle':3}},
          {'chain':{'family':'inet','table':TABLE,'name':'input','type':'filter','hook':'input','prio':-5,'policy':'accept','handle':4}}]
    for i,(protocol,name) in enumerate((('ip','blocked4'),('ip6','blocked6')),5):
        rows.append({'rule':{'family':'inet','table':TABLE,'chain':'input','handle':i,
                 'expr':[expected_match(protocol,'saddr','@'+name),expected_match('tcp','dport',{'set':[80,443]}),
                         {'counter':{'packets':3,'bytes':300}},{'drop':None}]}})
    return {'nftables':rows}

class Tests(unittest.TestCase):
    def test_proof_and_counter_variability(self):
        state=fixture();self.assertEqual(prove(json.dumps(state),['8.8.8.8']),('1.1.1.1',))
        state['nftables'][5]['rule']['expr'][2]['counter']['packets']=999
        self.assertEqual(prove(json.dumps(state),['8.8.8.8']),('1.1.1.1',))
    def test_reject_unknown_rules_and_scope(self):
        for edit in (lambda x:x['nftables'][4]['chain'].update(policy='drop'),
                     lambda x:x['nftables'][5]['rule']['expr'][1]['match'].update(right={'set':[22,80,443]}),
                     lambda x:x['nftables'][2]['set'].update(elem=['8.8.8.8']),
                     lambda x:x['nftables'][3]['set'].update(flags=['interval']),
                     lambda x:x['nftables'].append(x['nftables'][5])):
            state=fixture();edit(state)
            with self.assertRaises((TransactionError,ValueError)):prove(json.dumps(state),['8.8.8.8'])
    def test_read_only_fixed_commands_absent_or_present(self):
        rows=[{'metainfo':{'json_schema_version':1}},{'table':{'family':'inet','name':'other','handle':9}}]
        run=Mock(return_value=SimpleNamespace(stdout=json.dumps({'nftables':rows})))
        self.assertEqual(read_owned(['8.8.8.8'],runner=run),{'present':False,'addresses':[]})
        self.assertEqual(run.call_count,1)
        rows.append({'table':{'family':'inet','name':TABLE,'handle':1}})
        run=Mock(side_effect=[SimpleNamespace(stdout=json.dumps({'nftables':rows})),SimpleNamespace(stdout=json.dumps(fixture()))])
        self.assertEqual(read_owned(['8.8.8.8'],runner=run),{'present':True,'addresses':['1.1.1.1']})
        self.assertEqual([c.args[0] for c in run.call_args_list],[['/usr/sbin/nft','-j','-n','list','tables'],['/usr/sbin/nft','-j','-n','list','table','inet',TABLE]])
        run=Mock(return_value=SimpleNamespace(stdout='{}'))
        with self.assertRaises(TransactionError):read_owned(['8.8.8.8'],runner=run)
if __name__=='__main__':unittest.main()
