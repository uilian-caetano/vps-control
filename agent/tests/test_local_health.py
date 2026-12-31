import os
from pathlib import Path
import socket
import sqlite3
import ssl
import sys
import tempfile
import unittest
from unittest.mock import patch
from contextlib import closing

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"src"))
import local_health as monitor


class LocalHealthTests(unittest.TestCase):
    def test_allowlist(self):
        with patch.object(socket, "socket") as create:
            for name in ("http", "file:///etc/passwd", "https://localhost", "http://example.invalid"):
                with self.assertRaises(ValueError):
                    monitor.probe(name)
            create.assert_not_called()

    @patch.dict(monitor.TARGETS, {"http": 12345})
    def test_fixed_destination_and_no_redirect(self):
        with patch.object(socket, "socket") as create:
            peer = create.return_value.__enter__.return_value
            peer.recv.side_effect = [b"HTTP/1.1 302 Found\r\nLocation: https://example.invalid\r\n\r\n", b""]
            self.assertEqual(monitor.probe("http")[0], "http")
            peer.connect.assert_called_once_with(("127.0.0.1", 12345))
            peer.sendall.assert_called_once()
            self.assertTrue(peer.sendall.call_args.args[0].startswith(b"GET /healthz "))
            peer.recv.side_effect = [b"HTTP/1.1 200 OK\r\n\r\nwrong", b""]
            self.assertEqual(monitor.probe("http")[0], "protocol")
            peer.recv.side_effect = [b"x"*2048]*5
            self.assertEqual(monitor.probe("http")[0], "protocol")
            peer.recv.side_effect = TimeoutError()
            self.assertEqual(monitor.probe("http")[0], "timeout")
            peer.connect.side_effect = ConnectionRefusedError()
            self.assertEqual(monitor.probe("http")[0], "offline")

    def test_expired_certificate(self):
        with patch.object(socket, "socket"), patch.object(ssl, "SSLContext") as tls:
            error = ssl.SSLCertVerificationError()
            error.verify_code = 10
            tls.return_value.wrap_socket.side_effect = error
            self.assertEqual(monitor.probe("https")[0], "expired")
            error.verify_code = 62
            self.assertEqual(monitor.probe("https")[0], "tls")

    @unittest.skipUnless(os.name == "posix", "Unix permissions")
    def test_retention_private_database(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp).resolve()/"health.sqlite3"
            rows = {"http": ("ok", None, 1)}
            for now in (0, 60, 604800, 604800):
                monitor.save(db, now, rows)
            with closing(sqlite3.connect(db)) as con:
                self.assertEqual(con.execute("SELECT minute FROM checks ORDER BY minute").fetchall(), [(1,), (10080,)])
            with self.assertRaises(ValueError):
                monitor.save(db, 0, rows)
            db.chmod(0o644)
            with self.assertRaises(PermissionError):
                monitor.save(db, 604860, rows)
