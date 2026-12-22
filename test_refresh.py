"""A fresh clone has no cache/: nothing may be scored or overwritten. A capped or stale refresh must not publish."""
import contextlib
import io
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import icp_profile
import refresh

TOP = ["Alpha Ltd", "Beta Ltd", "Gamma Ltd"]


class NoCache(unittest.TestCase):
    def test_offline_scoring_stops_before_writing(self):
        with tempfile.TemporaryDirectory() as d:  # a copy of the code and settings, with no cache/ and no output/
            for f in HERE.glob("*.py"):
                shutil.copy(f, d)
            shutil.copytree(HERE / "profiles", Path(d) / "profiles")
            r = subprocess.run([sys.executable, "fetch_and_score.py", "--offline"], cwd=d, capture_output=True, text=True)
            self.assertEqual(r.returncode, 1)
            self.assertIn("No notices to score", r.stderr)
            self.assertFalse((Path(d) / "output").exists())

    def test_icp_profile_keeps_the_saved_file(self):
        with mock.patch.object(icp_profile, "award_rows", return_value=[]), mock.patch.object(icp_profile, "write_md") as w:
            self.assertRaises(SystemExit, icp_profile.main)
        w.assert_not_called()


class Refresh(unittest.TestCase):
    def go(self, meta_run, briefs_ok, flag="--push", crm_ok=True):
        calls = []

        def fake_run(args, timeout=0):
            calls.append(args[0])
            return {"verify_briefs.py": briefs_ok, "crm/hubspot_sync.py": crm_ok}.get(args[0], True), ["ok"]
        with mock.patch.object(refresh, "run", fake_run), mock.patch.object(refresh, "others", return_value=[]), mock.patch.object(refresh, "top3", return_value=(TOP, {"run": meta_run})), \
                mock.patch.object(refresh, "brief_companies", return_value=TOP), mock.patch.object(refresh, "git", return_value=mock.Mock(returncode=0, stdout="", stderr="")) as git, \
                mock.patch.object(refresh.shutil, "copyfile") as self.copy, contextlib.redirect_stdout(io.StringIO()):
            code = refresh.main([flag])
        return code, calls, git

    def test_stale_briefs_are_never_pushed(self):
        code, calls, git = self.go("2026-12-14 01:02 UTC", briefs_ok=False)
        self.assertEqual(code, 2)
        self.assertNotIn("crm/hubspot_sync.py", calls)
        git.assert_not_called()

    def test_capped_fetch_fails_before_the_dashboard(self):
        code, calls, git = self.go("2026-12-14 21:59 UTC (capped by --max-pages: FTS, not all notices read)", briefs_ok=True)
        self.assertEqual(code, 1)
        self.assertNotIn("app/build.py", calls)
        git.assert_not_called()

    def test_publish_does_not_download_again(self):
        code, calls, git = self.go("2026-12-14 01:02 UTC", briefs_ok=True, flag="--publish")
        self.assertEqual(code, 0)
        self.assertNotIn("run_all.py", calls)
        self.assertIn("crm/hubspot_sync.py", calls)

    def test_failed_crm_sync_fails_the_run_and_stops_git(self):
        code, calls, git = self.go("2026-12-14 01:02 UTC", briefs_ok=True, flag="--publish", crm_ok=False)
        self.assertEqual(code, 1)
        git.assert_not_called()

    def test_publish_stops_on_failed_briefs(self):
        code, calls, git = self.go("2026-12-14 01:02 UTC", briefs_ok=False, flag="--publish")
        self.assertEqual(code, 2)
        self.assertNotIn("crm/hubspot_sync.py", calls)
        git.assert_not_called()


class Download(unittest.TestCase):
    def test_failed_source_stops_the_run(self):
        code = ("import sys, data_layer\n"
                "data_layer.get = lambda url: (_ for _ in ()).throw(RuntimeError('site down'))\n"
                "sys.argv = ['fetch_and_score.py']\n"
                "exec(compile(open('fetch_and_score.py', encoding='utf-8').read(), 'fetch_and_score.py', 'exec'), {'__name__': '__main__', '__file__': 'fetch_and_score.py'})")
        with tempfile.TemporaryDirectory() as d:
            for f in HERE.glob("*.py"):
                shutil.copy(f, d)
            shutil.copytree(HERE / "profiles", Path(d) / "profiles")
            r = subprocess.run([sys.executable, "-c", code], cwd=d, capture_output=True, text=True)
            self.assertEqual(r.returncode, 1, r.stderr)
            self.assertIn("Download failed", r.stderr)
            self.assertFalse((Path(d) / "output").exists())


if __name__ == "__main__":
    unittest.main()
