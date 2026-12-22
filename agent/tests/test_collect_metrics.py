import json
from pathlib import Path
import socket
import sys
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from agent.src import collect_metrics as metrics


BOOT = "b5d87a49-55c2-4830-924f-2344b35f8a10"
BOOT_AFTER_RESTART = "93dfa52b-d118-4cab-8419-5ddf9d9f5397"


def counter_line(user, idle, guest=0):
    return f"cpu  {user} 0 40 {idle} 30 0 2 0 {guest} 0\ncpu0 9 0 2 40 1 0 0 0 0 0\n"


class CollectorTests(unittest.TestCase):
    def test_cpu_uses_aggregate_deltas_without_double_counting_guest(self):
        initial = metrics.cpu_counters(counter_line(200, 2000, 50), BOOT)
        current = metrics.cpu_counters(counter_line(220, 2080, 70), BOOT)
        self.assertIsNone(metrics.cpu_percent(initial, None))
        self.assertEqual(metrics.cpu_percent(current, initial), 20.0)
        self.assertIsNone(metrics.cpu_percent(current, current))

    def test_invalid_or_incompatible_cpu_counters_are_unavailable(self):
        initial = metrics.cpu_counters(counter_line(200, 2000), BOOT)
        for baseline in (
            metrics.cpu_counters(counter_line(210, 2030), BOOT_AFTER_RESTART),
            metrics.cpu_counters(counter_line(210, 2030), BOOT),
            {"boot_id": BOOT, "ticks": [False] * 8},
            {"boot_id": BOOT, "ticks": [0, 10]},
        ):
            self.assertIsNone(metrics.cpu_percent(initial, baseline))
        self.assertIsNone(metrics.cpu_counters("cpu  200 0 -1 2000 1 0 0 0", BOOT))
        self.assertIsNone(metrics.cpu_counters(counter_line(200, 2000), "invalid"))

    def test_absent_metrics_do_not_look_like_zero_usage(self):
        self.assertEqual(metrics.memory_usage("MemTotal: 2000 kB\nSwapFree: 0 kB\n"), (None, None))
        self.assertEqual(metrics.memory_usage("SwapTotal: 0 kB\nSwapFree: 0 kB\n")[1],
                         {"total_bytes": 0, "available_bytes": 0, "used_bytes": 0})
        for value in ("", "NaN 1 2", "-1 0 0", "0 1 inf"):
            self.assertIsNone(metrics.nonnegative_numbers(value, 3))

    def test_filesystem_accounts_for_reserved_space_and_missing_inodes(self):
        space = SimpleNamespace(f_frsize=1024, f_bsize=4096, f_blocks=1000, f_bfree=600, f_bavail=550,
                                f_files=0, f_ffree=0)
        with patch.object(metrics.os, "statvfs", return_value=space, create=True):
            self.assertEqual(metrics.filesystem_usage(Path("/")), {
                "total_bytes": 1024000, "available_bytes": 563200, "used_bytes": 409600, "inodes": None,
            })
        with patch.object(metrics.os, "statvfs", side_effect=PermissionError, create=True):
            self.assertIsNone(metrics.filesystem_usage(Path("/")))

    def test_complete_sample_and_partial_read_failure(self):
        with tempfile.TemporaryDirectory() as temporary:
            proc = Path(temporary)
            (proc / "sys/kernel/random").mkdir(parents=True)
            (proc / "sys/kernel/random/boot_id").write_text(BOOT, encoding="ascii")
            (proc / "stat").write_text(counter_line(220, 2080), encoding="ascii")
            (proc / "meminfo").write_text("MemTotal: 2000 kB\nMemAvailable: 1500 kB\n", encoding="ascii")
            (proc / "loadavg").write_text("0.15 0.25 0.50 1/25 23\n", encoding="ascii")
            with patch.object(metrics.os, "statvfs", side_effect=FileNotFoundError, create=True):
                sample = metrics.collect(metrics.cpu_counters(counter_line(200, 2000), BOOT), proc=proc)
            self.assertEqual(sample["version"], 1)
            self.assertEqual(sample["cpu_percent"], 20.0)
            self.assertEqual(sample["memory"]["used_bytes"], 512000)
            self.assertEqual(sample["load_average"], [0.15, 0.25, 0.5])
            for name in ("swap", "root_filesystem", "uptime_seconds"):
                self.assertIsNone(sample[name])


@unittest.skipUnless(sys.platform.startswith("linux"), "requires Linux Unix sockets")
class AgentHealthTests(unittest.TestCase):
    def test_ping_with_matching_id_and_rejection_of_an_unexpected_reply(self):
        with tempfile.TemporaryDirectory() as temporary:
            endpoint = Path(temporary) / "agent.sock"
            self.assertEqual(metrics.agent_health(endpoint), "unavailable")
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as server:
                server.bind(str(endpoint))
                server.listen()
                server.settimeout(3)
                errors = []

                def responder():
                    try:
                        for valid in (True, False):
                            client, _ = server.accept()
                            with client, client.makefile("rb") as stream:
                                client.settimeout(2)
                                request = json.loads(stream.readline(metrics.FRAME_LIMIT))
                                if request["operation"] != "ping" or request["params"] != {}:
                                    raise ValueError("unexpected operation")
                                identifier = request["request_id"] if valid else BOOT
                                reply = {"version": 1, "request_id": identifier, "ok": True, "result": {"status": "ok"}}
                                client.sendall(json.dumps(reply).encode() + b"\n")
                    except (OSError, ValueError) as error:
                        errors.append(error)

                thread = threading.Thread(target=responder)
                thread.start()
                try:
                    self.assertEqual(metrics.agent_health(endpoint), "ok")
                    self.assertEqual(metrics.agent_health(endpoint), "unavailable")
                finally:
                    thread.join()
                self.assertEqual(errors, [])


if __name__ == "__main__":
    unittest.main()
