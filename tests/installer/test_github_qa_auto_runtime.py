import json,os,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import Mock
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"installer/debian"))
from github_qa_auto_runtime import auto_tick,configure_runtime,read,marker,add_marker,save,install_dropin,report,REPORT_NAME,ENABLE_NAME,RUNNING_NAME,STATE_NAME,SCHEDULE_NAME
from github_qa_auto import default,begin,INTERVAL,MIN_FREE_BYTES
from github_qa_schedule import daily,next_check,WINDOW

@unittest.skipUnless(os.name=='posix','POSIX protected state')
class AutoRuntimeTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);root=Path(self.tmp.name)
        self.state=root/'state';self.history=self.state/'history';self.queue=root/'queue';self.app=root/'app'
        for path in (self.state,self.history,self.queue,self.app):path.mkdir(mode=0o700)
        (self.app/'BUILD').write_text('000171\n');self.latest=Mock(return_value={'latest':True,'sha':'a'*40,'build':'000172'});self.apply=Mock(return_value={'sha':'a'*40,'build':'000172'});self.review=Mock();self.busy=Mock(return_value=False)
    def publish(self,path,value):
        from site_hosting_transaction import sync_directory
        temp=path.with_suffix('.tmp');temp.write_text(json.dumps(value));temp.chmod(0o640);os.replace(temp,path);sync_directory(path.parent)
    def enable(self):
        return configure_runtime(self.state,True,self.publish,Mock(),Mock(),self.review,now=100)
    def tick(self,now=100+INTERVAL):
        return auto_tick(self.state,self.history,self.queue,self.app,self.publish,self.review,now=now,free=MIN_FREE_BYTES,latest=self.latest,apply=self.apply,busy=self.busy)
    def test_default_no_network_and_opt_in(self):
        self.assertEqual(self.tick(),'disabled');self.latest.assert_not_called();self.enable();self.assertTrue(marker(self.state/ENABLE_NAME))
        self.assertEqual(self.tick(100+INTERVAL-1),'waiting');self.latest.assert_not_called()
        self.assertEqual(self.tick(),'done');self.apply.assert_called_once();self.assertEqual(read(self.state)['last_build'],'000172');self.assertFalse(marker(self.state/RUNNING_NAME))
        self.assertEqual(self.tick(100+2*INTERVAL),'current');self.apply.assert_called_once()
    def test_failed_deploy_blocks_and_no_replay(self):
        self.enable();self.apply.side_effect=RuntimeError('failed');self.assertEqual(self.tick(),'blocked')
        self.assertFalse(marker(self.state/ENABLE_NAME));self.assertEqual(read(self.state)['status'],'blocked');self.assertEqual(self.tick(99999),'disabled');self.apply.assert_called_once()
    def test_interrupted_attempt_and_queue_priority(self):
        s=self.enable();self.busy.return_value=True;self.assertEqual(self.tick(),'busy');self.latest.assert_not_called()
        self.busy.return_value=False;save(self.state,begin(s,self.latest.return_value,'000171',100+INTERVAL),self.publish);add_marker(self.state/RUNNING_NAME)
        self.assertEqual(self.tick(),'blocked');self.assertFalse(marker(self.state/ENABLE_NAME));self.assertFalse(marker(self.state/RUNNING_NAME));self.apply.assert_not_called()
    def test_review_blocks_without_network(self):
        self.enable();self.review.side_effect=RuntimeError('review');self.assertEqual(self.tick(),'blocked');self.latest.assert_not_called();self.assertFalse(marker(self.state/ENABLE_NAME));self.assertEqual(read(self.state)['status'],'blocked')
    def test_disk_and_public_report(self):
        self.enable();out=auto_tick(self.state,self.history,self.queue,self.app,self.publish,self.review,now=100+INTERVAL,free=MIN_FREE_BYTES-1,latest=self.latest,apply=self.apply,busy=self.busy)
        self.assertEqual(out,'disk');self.latest.assert_not_called();self.assertEqual(read(self.state)['next_check'],100+2*INTERVAL)
        report(self.state,out,self.publish,now=100+INTERVAL);file=self.state/REPORT_NAME
        self.assertEqual(json.loads(file.read_text()),{'status':'disk','checked_at':100+INTERVAL});self.assertEqual(file.stat().st_mode&0o777,0o640)
        report(self.state,'busy',self.publish,now=100+2*INTERVAL);report(self.state,'busy',self.publish,now=100+2*INTERVAL+20)
        self.assertEqual(json.loads(file.read_text())['checked_at'],100+2*INTERVAL)
    def test_daily_window_and_next_day(self):
        schedule=daily('23:30')
        self.publish(self.state/SCHEDULE_NAME,schedule)
        s=self.enable();due=next_check(schedule,100)
        self.assertEqual(s['next_check'],due)
        self.assertEqual(self.tick(due-1),'waiting');self.latest.assert_not_called()
        self.assertEqual(self.tick(due+WINDOW),'outside_window');self.latest.assert_not_called()
        next_due=next_check(schedule,due+WINDOW)
        self.assertEqual(read(self.state)['next_check'],next_due)
        self.assertEqual(self.tick(next_due+60),'done');self.apply.assert_called_once()
        self.assertEqual(read(self.state)['next_check'],next_check(schedule,next_due+60))
    def test_daily_schedule_is_fail_closed(self):
        self.enable();self.publish(self.state/SCHEDULE_NAME,daily('23:30'))
        (self.state/SCHEDULE_NAME).chmod(0o666)
        self.assertEqual(self.tick(),'blocked')
        self.assertFalse(marker(self.state/ENABLE_NAME));self.latest.assert_not_called();self.apply.assert_not_called()
        (self.state/SCHEDULE_NAME).chmod(0o640)
        self.enable()
        self.publish(self.state/SCHEDULE_NAME,{'mode':'cron','time':'* * * * *'})
        self.assertEqual(self.tick(),'blocked')
        self.assertFalse(marker(self.state/ENABLE_NAME))
        self.latest.assert_not_called();self.apply.assert_not_called()
    def test_bad_state_or_dropin_refused(self):
        self.enable();(self.state/STATE_NAME).chmod(0o666)
        with self.assertRaises(RuntimeError):self.tick()
        unit=self.app/'installer/templates';unit.mkdir(parents=True);source=Path(__file__).resolve().parents[2]/'installer/templates'
        for name in ('vps-control-qa-updater.service','50-vps-control-auto.conf'):(unit/name).write_bytes((source/name).read_bytes())
        destination=self.app/'systemd';destination.mkdir();(destination/'vps-control-qa-updater.service').write_bytes((unit/'vps-control-qa-updater.service').read_bytes());(destination/'vps-control-qa-updater.service').chmod(0o644)
        runner=Mock();install_dropin(self.app,unit_root=destination,run=runner);runner.assert_called_once()
        target=destination/'vps-control-qa-updater.service.d/50-vps-control-auto.conf';self.assertEqual(target.read_bytes(),(unit/target.name).read_bytes())
        target.write_text('foreign')
        with self.assertRaises(RuntimeError):install_dropin(self.app,unit_root=destination,run=runner)
