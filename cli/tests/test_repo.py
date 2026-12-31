"""Tests for cli/oreo_cli/repo.py checkout wrappers."""

import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import fake  # noqa: F401  (puts the package on sys.path)

from oreo_cli import repo
from oreo_cli.errors import OreoError


REQUIRED = ("deploy", "deploy.sh", "build-firmware", "oreoOS/config.py")


def _make_checkout(root, skip=None):
    for rel in REQUIRED:
        if rel == skip:
            continue
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("", encoding="utf-8")


class CheckRepoTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="oreo-repo-test-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def test_none_or_empty_raises_with_hint(self):
        for bad in (None, ""):
            with self.assertRaises(OreoError) as cm:
                repo.check_repo(bad)
            self.assertTrue(cm.exception.hint)
            self.assertIn("--repo", cm.exception.hint)

    def test_missing_required_entry_raises_with_hint(self):
        for missing in REQUIRED:
            with self.subTest(missing=missing):
                sub = self.tmp / ("case_" + missing.replace("/", "_"))
                sub.mkdir()
                _make_checkout(sub, skip=missing)
                with self.assertRaises(OreoError) as cm:
                    repo.check_repo(sub)
                self.assertIn(missing, cm.exception.message)
                self.assertTrue(cm.exception.hint)

    def test_valid_checkout_returns_resolved_path(self):
        checkout = self.tmp / "falera"
        checkout.mkdir()
        _make_checkout(checkout)
        nested = checkout / "oreoOS" / ".."
        result = repo.check_repo(str(nested))
        self.assertEqual(result, checkout.resolve())


class CommandBuildersTest(unittest.TestCase):
    def setUp(self):
        self.root = Path("/tmp/fake-falera")

    def test_deploy_cmd_flag_combinations(self):
        with mock.patch.object(repo.os, "name", "posix"):
            self.assertEqual(
                repo.deploy_cmd(self.root, "/dev/ttyACM0"),
                [str(self.root / "deploy"), "--board", "--port", "/dev/ttyACM0"],
            )
            self.assertEqual(
                repo.deploy_cmd(
                    self.root, "/dev/ttyACM0",
                    clean=True, force=True, no_bump=True, override="my_cfg",
                ),
                [
                    str(self.root / "deploy"), "--board", "--port", "/dev/ttyACM0",
                    "--clean", "--force", "--no-bump", "--override", "my_cfg",
                ],
            )
            self.assertEqual(
                repo.deploy_cmd(self.root, "COM3", clean=True, no_bump=True),
                [
                    str(self.root / "deploy"), "--board", "--port", "COM3",
                    "--clean", "--no-bump",
                ],
            )

    def test_flash_and_build_cmd_posix(self):
        with mock.patch.object(repo.os, "name", "posix"):
            self.assertEqual(
                repo.flash_cmd(self.root, "/dev/ttyACM0"),
                [str(self.root / "deploy"), "--full", "--port", "/dev/ttyACM0"],
            )
            self.assertEqual(
                repo.build_cmd(self.root),
                [str(self.root / "build-firmware")],
            )

    def test_windows_prefixes_bash(self):
        bash_path = r"C:\Program Files\Git\bin\bash.exe"
        with mock.patch.object(repo.os, "name", "nt"), \
             mock.patch.object(repo.shutil, "which", return_value=bash_path):
            self.assertEqual(
                repo.deploy_cmd(self.root, "COM3", force=True),
                [bash_path, str(self.root / "deploy"), "--board", "--port", "COM3", "--force"],
            )
            self.assertEqual(
                repo.flash_cmd(self.root, "COM3"),
                [bash_path, str(self.root / "deploy"), "--full", "--port", "COM3"],
            )
            self.assertEqual(
                repo.build_cmd(self.root),
                [bash_path, str(self.root / "build-firmware")],
            )

    def test_windows_missing_bash_raises(self):
        with mock.patch.object(repo.os, "name", "nt"), \
             mock.patch.object(repo.shutil, "which", return_value=None):
            with self.assertRaises(OreoError) as cm:
                repo.deploy_cmd(self.root, "COM3")
            self.assertIn("bash", cm.exception.message)
            self.assertTrue(cm.exception.hint)


class RunTest(unittest.TestCase):
    def test_run_success(self):
        calls = []

        def fake_runner(cmd, cwd):
            calls.append((cmd, cwd))
            return 0

        cmd = ["/repo/deploy", "--board", "--port", "/dev/ttyACM0"]
        rc = repo.run(cmd, Path("/repo"), runner=fake_runner)
        self.assertEqual(rc, 0)
        self.assertEqual(calls, [(cmd, "/repo")])

    def test_run_failure_names_script_not_bash(self):
        def fake_runner(cmd, cwd):
            return 2

        for cmd in (
            ["/repo/deploy", "--board", "--port", "/dev/ttyACM0"],
            ["/usr/bin/bash", "/repo/deploy", "--board", "--port", "COM3"],
            ["C:\\Git\\bin\\bash.exe", "/repo/deploy", "--board", "--port", "COM3"],
        ):
            with self.subTest(cmd=cmd):
                with self.assertRaises(OreoError) as cm:
                    repo.run(cmd, Path("/repo"), runner=fake_runner)
                self.assertIn("deploy", cm.exception.message)
                self.assertIn("2", cm.exception.message)
                self.assertNotIn("bash", cm.exception.message.lower())
