import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"installer/debian"))
from github_qa_auto import default,configure,due,defer,begin,finish,validate,INTERVAL,MIN_FREE_BYTES

class AutoPolicyTests(unittest.TestCase):
    def candidate(self,build="000170",sha="a"*40):return {"latest":True,"sha":sha,"build":build}
    def test_disabled_by_default_and_bounded_interval(self):
        self.assertFalse(due(default(),99999,MIN_FREE_BYTES));enabled=configure(default(),True,100)
        self.assertFalse(due(enabled,100+INTERVAL-1,MIN_FREE_BYTES))
        self.assertFalse(due(enabled,100+INTERVAL,MIN_FREE_BYTES-1))
        self.assertTrue(due(enabled,100+INTERVAL,MIN_FREE_BYTES))
        self.assertFalse(due(defer(enabled,100+INTERVAL),100+INTERVAL,MIN_FREE_BYTES))
    def test_begin_durable_then_failure_blocks_replay(self):
        s=configure(default(),True,100);running=begin(s,self.candidate(),"000169",100+INTERVAL)
        self.assertFalse(due(running,99999,MIN_FREE_BYTES))
        with self.assertRaises(ValueError):configure(running,True,100+INTERVAL)
        blocked=finish(running,False,100+INTERVAL);self.assertFalse(blocked["enabled"])
        enabled=configure(blocked,True,200+INTERVAL)
        with self.assertRaises(ValueError):begin(enabled,self.candidate(),"000169",200+2*INTERVAL)
        self.assertEqual(begin(enabled,self.candidate("000171","b"*40),"000169",200+2*INTERVAL)["last_build"],"000171")
    def test_success_and_bad_transitions(self):
        s=configure(default(),True,100)
        for candidate in (self.candidate("000169"),self.candidate(sha="not-a-sha"),{"latest":False}):
            with self.assertRaises(ValueError):begin(s,candidate,"000169",100+INTERVAL)
        running=begin(s,self.candidate(),"000169",100+INTERVAL)
        done=finish(running,True,100+INTERVAL);self.assertTrue(done["enabled"]);self.assertEqual(done["status"],"waiting")
        with self.assertRaises(ValueError):validate({**done,"next_check":True})
