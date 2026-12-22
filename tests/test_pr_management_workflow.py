"""Regression test for PR-management permissions on fork-origin pull requests."""

import re
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent


class PRManagementWorkflowTest(unittest.TestCase):
    def test_management_job_only_runs_for_same_repository_prs(self):
        workflow = (ROOT / ".github/workflows/pr-management.yml").read_text(
            encoding="utf-8"
        )
        job = re.search(
            r"(?ms)^  pr-management:\n(.*?)(?=^  [\w-]+:|\Z)", workflow
        )
        self.assertIsNotNone(job)
        self.assertRegex(
            job.group(1),
            r"(?m)^\s+if:\s+github\.event\.pull_request\.head\.repo\.full_name"
            r"\s*==\s*github\.repository\s*$",
        )


if __name__ == "__main__":
    unittest.main()
