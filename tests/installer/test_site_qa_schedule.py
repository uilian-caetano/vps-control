import sys,unittest
from datetime import datetime
from zoneinfo import ZoneInfo
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'installer/debian'))
from github_qa_schedule import default,daily,validate,next_check,in_window,wall_time,ZONE

def at(value):
    return int(datetime.fromisoformat(value).replace(tzinfo=ZoneInfo(ZONE)).timestamp())

class ScheduleTests(unittest.TestCase):
    def test_interval_remains_default_and_daily_follows_brasilia(self):
        now=at('2026-12-29T21:00:00')
        self.assertEqual(next_check(default(),now),now+900)
        self.assertEqual(next_check(daily('23:30'),now),at('2026-12-29T23:30:00'))
        self.assertEqual(next_check(daily('21:00'),now),at('2026-12-30T21:00:00'))
        self.assertEqual(next_check(daily('02:00'),now),at('2026-12-30T02:00:00'))
    def test_daily_window_does_not_run_missed_night_in_daytime(self):
        due=at('2026-12-29T23:30:00')
        self.assertTrue(in_window(daily('23:30'),due,due+3599))
        self.assertFalse(in_window(daily('23:30'),due,due+3600))
        self.assertFalse(in_window(daily('23:30'),due,due-1))
        self.assertFalse(in_window(daily('23:30'),due-3600,due-3599))
        self.assertEqual(next_check(daily('23:30'),due+3600),at('2026-12-30T23:30:00'))
    def test_invalid_schedule_is_rejected(self):
        for value in ('24:00','2:00','23:60','* * * * *','23:30\n'):
            with self.assertRaises(ValueError):daily(value)
        with self.assertRaises(ValueError):validate(daily('23:30')|{'timezone':'UTC'})
        with self.assertRaises(ValueError):validate(default()|{'time':'22:00'})
