import os
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "installer/debian"))
import site_files


class Names(unittest.TestCase):
    def test_rejected(self):
        for name in ("../a", "/a", "a//b", "a/.env", "a/./b", "a\\b", "a\x00b", "x/"*12+"y"):
            with self.assertRaises(ValueError):
                site_files.parts(name)


@unittest.skipUnless(sys.platform.startswith("linux"), "Linux dir_fd")
class Files(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        (self.root/"assets").mkdir(mode=0o700)
        self.path = self.root/"assets"/"main.css"
        self.path.write_bytes(b"body{}")
        self.path.chmod(0o640)

    def test_list_search_download(self):
        self.assertEqual(site_files.listing(self.root, "assets", "CSS")[0]["nome"], "main.css")
        self.assertEqual(site_files.read(self.root, "assets/main.css"), b"body{}")

    def test_links(self):
        (self.root/"alias").symlink_to(self.root/"assets")
        (self.root/"link").symlink_to(self.path)
        os.link(self.path,self.root/"hard")
        for name in ("alias/main.css", "link", "hard", "assets/main.css"):
            with self.assertRaises(PermissionError):
                site_files.read(self.root, name)

    def test_limits(self):
        self.path.write_bytes(b"a" * (site_files.LIMIT+1))
        with self.assertRaises(ValueError):
            site_files.read(self.root,"assets/main.css")
        self.path.chmod(0o666)
        with self.assertRaises(PermissionError):
            site_files.read(self.root,"assets/main.css")

    def test_foreign_owner(self):
        from unittest.mock import patch
        owner = os.geteuid()
        with patch.object(site_files.os, "geteuid", side_effect=[owner,owner,owner,owner+1]):
            with self.assertRaises(PermissionError):
                site_files.read(self.root,"assets/main.css")


    def test_mutations(self):
        import hashlib
        site_files.mkdir(self.root,"new")
        digest=site_files.write(self.root,"new/a.txt",b"one")
        self.assertEqual(digest,hashlib.sha256(b"one").hexdigest())
        with self.assertRaises(FileExistsError):
            site_files.write(self.root,"new/a.txt",b"other")
        with self.assertRaises(ValueError):
            site_files.write(self.root,"new/a.txt",b"two","0"*64)
        site_files.write(self.root,"new/a.txt",b"two",digest)
        site_files.move(self.root,"new/a.txt","new/b.txt")
        self.assertEqual(site_files.read(self.root,"new/b.txt"),b"two")
        site_files.chmod(self.root,"new/b.txt",0o600)
        self.assertEqual((self.root/"new/b.txt").stat().st_mode & 0o777,0o600)
        with self.assertRaises(OSError):
            site_files.remove(self.root,"new")
        site_files.remove(self.root,"new/b.txt")
        site_files.remove(self.root,"new")
        self.assertFalse((self.root/"new").exists())

    def test_zip_and_escape(self):
        import io, zipfile
        def archive(name):
            output=io.BytesIO()
            with zipfile.ZipFile(output,"w") as z:
                z.writestr(name,b"hello")
            return output.getvalue()
        site_files.extract(self.root,"unpacked",archive("dir/file.txt"))
        self.assertEqual(site_files.read(self.root,"unpacked/dir/file.txt"),b"hello")
        for name in ("../outside","/absolute","dir/../../outside"):
            with self.assertRaises(ValueError):
                site_files.extract(self.root,"rejected",archive(name))
        self.assertFalse((self.root/"rejected").exists())
        with self.assertRaises(FileExistsError):
            site_files.extract(self.root,"unpacked",archive("other.txt"))
        self.assertEqual(site_files.read(self.root,"unpacked/dir/file.txt"),b"hello")

    def test_mutation_does_not_follow_symlinks(self):
        (self.root/"alias").symlink_to(self.root/"assets")
        with self.assertRaises(PermissionError):
            site_files.write(self.root,"alias/new.txt",b"x")
        (self.root/"link").symlink_to(self.path)
        with self.assertRaises(PermissionError):
            site_files.remove(self.root,"link")
        self.assertEqual(self.path.read_bytes(),b"body{}")
