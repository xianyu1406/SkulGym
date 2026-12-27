"""Check both exits of a failed preflight without starting an application."""
import contextlib
import importlib.util
import io
import os
import tempfile
import sys
import types
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
from engine_run import sha, save, read


class ResumePeakTest(unittest.TestCase):
    def setUp(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        home = Path(td.name).resolve()
        work = home / "work"
        stage = work / "peak_phases27"
        stage.mkdir(parents=True)
        (home / "实验").mkdir()
        self.book = work / "test-receipts"
        self.book.mkdir()
        self.script = stage / "actor_study.py"
        self.script.write_bytes(b"# dry test")
        self.study = work / "test.json"
        self.design = dict(allocation=[dict(label="test_00")], role="peaks")
        save(self.study, self.design)
        self.digest = sha(self.study)
        save(self.book / "protocol.json", dict(study=self.digest, launcher=sha(self.script)))
        self.target = self.book / "test_00.entry.json"
        self.admission = dict(study=self.digest, permitted=False, windows=[dict(valid=False)], index=0)
        save(self.target, self.admission)
        self.plan = Mock(return_value=(home, self.study, self.design))
        self.screen = Mock(return_value=self.admission)
        self.check = dict(actual=10, terminal="budget", active_hz=100)
        self.audit = Mock(return_value=self.check)
        self.detail = Mock(return_value=dict(passed=True))
        self.review = Mock()
        self.idle = Mock()
        fake = {
            "actor_study": types.SimpleNamespace(idle=self.idle, screen=self.screen),
            "actor_review": types.SimpleNamespace(audit=self.audit),
            "actor_query_trial": types.SimpleNamespace(detail=self.detail),
            "player_overlay": types.SimpleNamespace(checked_plan=self.plan, review=self.review),
        }
        module = importlib.util.spec_from_file_location("dry_resume", Path(__file__).with_name("resume_peak.py"))
        self.client = importlib.util.module_from_spec(module)
        with patch.dict(os.environ, SKUL_EVIDENCE=str(home)), patch.dict(sys.modules, fake), patch.object(sys, "path", sys.path.copy()):
            module.loader.exec_module(self.client)
        self.run_child = Mock(return_value=types.SimpleNamespace(stdout=b"ok", stderr=b"", returncode=0))
        self.client.subprocess = types.SimpleNamespace(run=self.run_child, CREATE_NO_WINDOW=0)
        self.home = home

    def execute(self):
        with contextlib.redirect_stdout(io.StringIO()):
            self.client.resume("test")

    def test_denied_again_preserves_exact_first_attempt(self):
        prior = sha(self.target)
        self.execute()
        held = self.book / "test_00.held-0.json"
        self.assertEqual(sha(held), prior)
        self.assertEqual(read(self.book / "test_00.attempt-1.json")["prior"], {held.name: prior})
        self.assertFalse(read(self.target)["permitted"])
        self.run_child.assert_not_called()
        self.review.assert_not_called()

    def test_existing_output_cannot_restart(self):
        out = self.home / "实验/test_00"
        out.mkdir()
        self.assertRaises(RuntimeError, self.execute)
        self.assertTrue(self.target.is_file())
        self.screen.assert_not_called()
        self.run_child.assert_not_called()

    def test_allowed_or_inconsistent_denial_cannot_be_retried(self):
        for edit in (dict(permitted=True), dict(windows=[dict(valid=True)]), dict(index=1), dict(study="changed")):
            with self.subTest(edit=edit):
                self.target.unlink()
                save(self.target, {**self.admission, **edit})
                self.assertRaises(RuntimeError, self.execute)
        self.run_child.assert_not_called()

    def test_launch_after_fresh_admission_then_only_recheck(self):
        self.screen.return_value = dict(self.admission, permitted=True, windows=[dict(valid=True)])
        def detail(tag, i, store=False):
            if store:
                save(self.book / "test_00.query.json", dict(passed=True))
            return dict(passed=True)
        self.detail.side_effect = detail
        self.execute()
        self.run_child.assert_called_once()
        self.assertTrue(read(self.target)["permitted"])
        self.assertEqual(read(self.book / "test_00.verified.json"), self.check)
        self.assertEqual(read(self.book / "test_00.json")["code"], 0)
        self.execute()
        self.run_child.assert_called_once()
        self.screen.assert_called_once()
        self.assertEqual(self.review.call_count, 2)
        self.audit.return_value = dict(self.check, actual=9)
        self.assertRaises(RuntimeError, self.execute)
        self.run_child.assert_called_once()

    def test_changed_launcher_or_plan_must_stop(self):
        self.script.write_bytes(b"# modified")
        self.assertRaises(RuntimeError, self.execute)
        self.script.write_bytes(b"# dry test")
        self.study.write_bytes(b"{}")
        self.assertRaises(RuntimeError, self.execute)
        self.run_child.assert_not_called()

    def test_cannot_repeat_interrupted_process(self):
        self.screen.return_value = dict(self.admission, permitted=True, windows=[dict(valid=True)])
        self.run_child.return_value.returncode = 2
        self.assertRaises(RuntimeError, self.execute)
        self.assertEqual(read(self.book / "test_00.json")["code"], 2)
        self.assertRaises(RuntimeError, self.execute)
        self.run_child.assert_called_once()
        self.review.assert_not_called()


if __name__ == "__main__":
    unittest.main()
