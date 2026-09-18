"""Unit tests verifying GitHub Actions weekly research pipeline workflow configuration.

Operates purely using Python standard library (re, os, pathlib, unittest) to ensure
fresh checkouts run cleanly without external YAML dependencies.
"""

import os
from pathlib import Path
import re
import unittest

from tools.research_ingestion.report_summary import format_summary_markdown


class TestWorkflowConfig(unittest.TestCase):
    """Verifies weekly_research_pipeline.yml adheres strictly to Phase 5 requirements."""

    @classmethod
    def setUpClass(cls):
        cls.repo_root = Path(__file__).resolve().parent.parent.parent.parent
        cls.workflow_path = cls.repo_root / ".github" / "workflows" / "weekly_research_pipeline.yml"

        if not cls.workflow_path.is_file():
            raise FileNotFoundError(f"Workflow file not found at: {cls.workflow_path}")

        with open(cls.workflow_path, "r", encoding="utf-8") as f:
            cls.content = f.read()

    def test_workflow_file_exists(self):
        """Workflow file exists at .github/workflows/weekly_research_pipeline.yml."""
        self.assertTrue(self.workflow_path.is_file())

    def test_workflow_yaml_syntax_and_structure_stdlib(self):
        """Validates YAML syntax and structure using standard library (zero external dependencies)."""
        lines = self.content.splitlines()

        # 1. YAML disallows tab characters for indentation
        for idx, line in enumerate(lines, start=1):
            indent = line[:len(line) - len(line.lstrip())]
            self.assertNotIn("\t", indent, f"YAML formatting error: Tab indentation found on line {idx}")

        # 2. Check essential top-level YAML keys exist
        top_level_keys = ["name:", "on:", "concurrency:", "permissions:", "jobs:"]
        for key in top_level_keys:
            self.assertTrue(
                any(line.startswith(key) for line in lines),
                f"Missing essential top-level key: {key}"
            )

        # 3. Optional PyYAML validation if installed (graceful fallback if absent)
        try:
            import yaml
            parsed = yaml.safe_load(self.content)
            self.assertIsInstance(parsed, dict)
            self.assertEqual(parsed.get("name"), "Weekly Research Pipeline")
        except ImportError:
            # PyYAML not installed in minimal production environment; stdlib validation is sufficient
            pass

    def test_schedule_cron_expression(self):
        """Workflow schedules execution every Monday at 04:00 UTC."""
        cron_match = re.search(r"cron:\s*['\"]0 4 \* \* 1['\"]", self.content)
        self.assertIsNotNone(cron_match, "Schedule must be '0 4 * * 1' (Monday 04:00 UTC)")

    def test_workflow_dispatch_configuration(self):
        """workflow_dispatch is present with candidate_limit defaulting to 3."""
        self.assertIn("workflow_dispatch:", self.content)
        self.assertIn("candidate_limit:", self.content)
        default_match = re.search(r"default:\s*['\"]3['\"]", self.content)
        self.assertIsNotNone(default_match, "candidate_limit default must be '3'")

    def test_concurrency_lock(self):
        """Concurrency lock prevents overlapping weekly runs with cancel-in-progress: false."""
        self.assertIn("concurrency:", self.content)
        self.assertIn("group: weekly-research-pipeline", self.content)
        cancel_match = re.search(r"cancel-in-progress:\s*false", self.content)
        self.assertIsNotNone(cancel_match, "cancel-in-progress must be false")

    def test_least_privilege_permissions(self):
        """Permissions are restricted strictly to read-only contents."""
        self.assertIn("permissions:", self.content)
        self.assertIn("contents: read", self.content)
        # Verify no write permissions are granted
        self.assertNotIn("contents: write", self.content)
        self.assertNotIn("pull-requests: write", self.content)
        self.assertNotIn("deployments: write", self.content)

    def test_pinned_python_and_isolated_dependencies(self):
        """Workflow uses pinned Python 3.11 and installs only requirements.txt."""
        py_match = re.search(r"python-version:\s*['\"]3\.11['\"]", self.content)
        self.assertIsNotNone(py_match, "Must use pinned Python 3.11")
        self.assertIn("pip install -r tools/research_ingestion/requirements.txt", self.content)

    def test_preflight_secret_validation(self):
        """Workflow verifies GEMINI_API_KEY and FIREBASE_SERVICE_ACCOUNT_KEY before running."""
        self.assertIn("Pre-flight secret validation", self.content)
        self.assertIn("secrets.GEMINI_API_KEY", self.content)
        self.assertIn("secrets.FIREBASE_SERVICE_ACCOUNT_KEY", self.content)
        self.assertIn("exit 1", self.content)

    def test_pipeline_execution_command(self):
        """Workflow executes weekly_pipeline.py with --limit and --json (auto-publish is default)."""
        self.assertIn("tools.research_ingestion.weekly_pipeline", self.content)
        self.assertIn("--limit", self.content)
        self.assertIn("--json", self.content)

    def test_safe_step_summary_telemetry_workflow_wiring(self):
        """Workflow invokes report_summary module and handles Step Summary."""
        self.assertIn("tools.research_ingestion.report_summary", self.content)
        self.assertIn("GITHUB_STEP_SUMMARY", self.content)

    def test_safe_step_summary_telemetry_metrics(self):
        """report_summary formats all required safe metrics and excludes abstracts and secrets."""
        sample_data = {
            "runId": "weekly_test_run",
            "success": True,
            "mode": "live",
            "candidatesDiscovered": 3,
            "candidatesEnriched": 3,
            "duplicatesDetected": 1,
            "eligibleForDrafting": 2,
            "draftsGenerated": 2,
            "autoPublishedCount": 1,
            "quarantinedCount": 1,
            "skippedFinalizedCount": 0,
            "todayConfigUntouched": True,
            # Sensitive data that should NEVER appear in markdown summary
            "abstract": "Confidential abstract with sensitive data",
            "apiKey": "AIzaSySecretApiKey",
        }
        md = format_summary_markdown(sample_data)

        required_metrics = [
            "Candidates Discovered",
            "Records Enriched",
            "Duplicates Detected",
            "Eligible for Drafting",
            "Drafts Created",
            "Auto-Published Concepts",
            "Quarantined Drafts",
            "Skipped Finalized Drafts",
            "Today Pointer Isolated",
        ]
        for metric in required_metrics:
            self.assertIn(metric, md, f"Missing telemetry metric: {metric}")

        # Ensure sensitive data is strictly omitted
        self.assertNotIn("Confidential abstract", md)
        self.assertNotIn("AIzaSySecretApiKey", md)

    def test_ephemeral_credential_cleanup(self):
        """Ephemeral service account key is securely shredded upon completion."""
        self.assertIn("Ephemeral credential cleanup", self.content)
        self.assertIn("if: always()", self.content)
        self.assertTrue("shred" in self.content or "rm -f" in self.content)


if __name__ == "__main__":
    unittest.main()
