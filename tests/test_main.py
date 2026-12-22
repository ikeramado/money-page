import os
import shutil
import tempfile
import unittest

from moneypage import fetch
from moneypage.__main__ import main

FIXTURE = os.path.join(os.path.dirname(__file__), "fixtures", "snapshot.json")


class MainTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.out = os.path.join(self.dir, "out")
        os.mkdir(self.out)
        self.snap_path = os.path.join(self.dir, "sub", "snap.json")

    def test_build_writes_index_with_date(self):
        self.assertEqual(main(["build", "--snapshot", FIXTURE, "--out", self.out]), 0)
        with open(os.path.join(self.out, "index.html"), encoding="utf-8") as f:
            self.assertIn("2026-12-01", f.read())
        self.assertEqual(os.listdir(self.out), ["index.html"])

    def test_built_page_is_readable_by_everyone(self):
        self.assertEqual(main(["build", "--snapshot", FIXTURE, "--out", self.out]), 0)
        mode = os.stat(os.path.join(self.out, "index.html")).st_mode & 0o777
        self.assertEqual(mode, 0o644)

    def test_build_missing_snapshot_fails_and_keeps_out(self):
        with open(os.path.join(self.out, "index.html"), "w") as f:
            f.write("old")
        rc = main(["build", "--snapshot", os.path.join(self.dir, "none.json"), "--out", self.out])
        self.assertNotEqual(rc, 0)
        with open(os.path.join(self.out, "index.html")) as f:
            self.assertEqual(f.read(), "old")
        self.assertEqual(os.listdir(self.out), ["index.html"])

    def test_run_fetch_error_writes_nothing(self):
        calls = []

        def fake(collective, path):
            calls.append((collective, path))
            raise fetch.FetchError("boom")

        rc = main(["run", "--out", self.out, "--snapshot", self.snap_path], fetcher=fake)
        self.assertNotEqual(rc, 0)
        self.assertEqual(os.listdir(self.out), [])
        self.assertEqual(calls, [("webpack", self.snap_path)])

    def test_run_builds_after_fetch_with_collective(self):
        calls = []

        def fake(collective, path):
            calls.append((collective, path))
            shutil.copy(FIXTURE, path)

        rc = main(["run", "--out", self.out, "--snapshot", self.snap_path,
                   "--collective", "other"], fetcher=fake)
        self.assertEqual(rc, 0)
        self.assertEqual(calls, [("other", self.snap_path)])
        self.assertTrue(os.path.exists(os.path.join(self.out, "index.html")))


if __name__ == "__main__":
    unittest.main()
