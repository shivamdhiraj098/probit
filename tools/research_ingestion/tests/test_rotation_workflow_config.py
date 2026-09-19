"""Unit tests verifying GitHub Actions daily concept rotation workflow configuration.

Operates purely using Python standard library (re, os, pathlib, unittest) to ensure
fresh checkouts run cleanly without external YAML dependencies.
"""

from pathlib import Path
import re
import unittest

from tools.research_ingestion.report_rotation_summary import format_rotation_summary_markdown


class TestRotationWorkflowConfig(unittest.TestCase):
    """Verifies daily_concept_rotation.yml adheres strictly to Daily Concept Rotation requirements."""

    @classmethod
    def setUpClass(cls):
        cls.repo_root = Path(__file__).resolve().parent.parent.parent.parent
        cls.workflow_path = cls.repo_root / ".github" / "workflows" / "daily_concept_rotation.yml"

        if not cls.workflow_path.is_file():
            raise FileNotFoundError(f"Workflow file not found at: {cls.workflow_path}")

        with open(cls.workflow_path, "r", encoding="utf-8") as f:
            cls.content = f.read()

    def test_workflow_file_exists(self):
        """Workflow file exists at .github/workflows/daily_concept_rotation.yml."""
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

        # 3. Optional PyYAML validation if installed
        try:
            import yaml
            parsed = yaml.safe_load(self.content)
            self.assertIsInstance(parsed, dict)
            self.assertEqual(parsed.get("name"), "Daily Concept Rotation")
        except ImportError:
            pass

    def test_schedule_cron_expression(self):
        """Workflow schedules execution daily at midnight UTC ('0 0 * * *')."""
        cron_match = re.search(r"cron:\s*['\"]0 0 \* \* \*['\"]", self.content)
        self.assertIsNotNone(cron_match, "Schedule must be '0 0 * * *' (Daily 00:00 UTC)")

    def test_workflow_dispatch_configuration(self):
        """workflow_dispatch is present with target_date, dry_run, and force options."""
        self.assertIn("workflow_dispatch:", self.content)
        self.assertIn("target_date:", self.content)
        self.assertIn("dry_run:", self.content)
        self.assertIn("force:", self.content)
        # target_date defaults to blank string
        date_default_match = re.search(r"target_date:[\s\S]*?default:\s*['\"]{2}", self.content)
        self.assertIsNotNone(date_default_match, "target_date default must be empty string ''")
        # force defaults to false (never automatically enabled)
        force_default_match = re.search(r"force:[\s\S]*?default:\s*false", self.content)
        self.assertIsNotNone(force_default_match, "force default must be false")

    def test_target_date_bash_validation_regex(self):
        """Workflow verifies target_date matches strict YYYY-MM-DD pattern before passing to CLI."""
        regex_match = re.search(r"\^\[0-9\]\{4\}-\[0-9\]\{2\}-\[0-9\]\{2\}\$", self.content)
        self.assertIsNotNone(regex_match, "Workflow must contain regex gate '^[0-9]{4}-[0-9]{2}-[0-9]{2}$'")
        self.assertIn("--date $TARGET_DATE", self.content)

    def test_concurrency_lock(self):
        """Concurrency lock prevents overlapping runs with cancel-in-progress: false."""
        self.assertIn("concurrency:", self.content)
        self.assertIn("group: daily-concept-rotation", self.content)
        cancel_match = re.search(r"cancel-in-progress:\s*false", self.content)
        self.assertIsNotNone(cancel_match, "cancel-in-progress must be false")

    def test_least_privilege_permissions(self):
        """Permissions are restricted strictly to read-only contents."""
        self.assertIn("permissions:", self.content)
        self.assertIn("contents: read", self.content)
        self.assertNotIn("contents: write", self.content)
        self.assertNotIn("pull-requests: write", self.content)
        self.assertNotIn("deployments: write", self.content)

    def test_pinned_python_and_isolated_dependencies(self):
        """Workflow uses pinned Python 3.11 and installs requirements.txt."""
        py_match = re.search(r"python-version:\s*['\"]3\.11['\"]", self.content)
        self.assertIsNotNone(py_match, "Must use pinned Python 3.11")
        self.assertIn("pip install -r tools/research_ingestion/requirements.txt", self.content)

    def test_preflight_secret_validation(self):
        """Workflow verifies FIREBASE_SERVICE_ACCOUNT_KEY before running."""
        self.assertIn("Pre-flight secret validation", self.content)
        self.assertIn("secrets.FIREBASE_SERVICE_ACCOUNT_KEY", self.content)
        self.assertIn("exit 1", self.content)

    def test_rotation_execution_command(self):
        """Workflow executes daily_rotation module with --json."""
        self.assertIn("tools.research_ingestion.daily_rotation", self.content)
        self.assertIn("--json", self.content)

    def test_safe_step_summary_wiring(self):
        """Workflow invokes report_rotation_summary module and outputs to GITHUB_STEP_SUMMARY."""
        self.assertIn("tools.research_ingestion.report_rotation_summary", self.content)
        self.assertIn("GITHUB_STEP_SUMMARY", self.content)

    def test_safe_step_summary_telemetry_metrics(self):
        """report_rotation_summary formats all required safe metrics and excludes secrets."""
        sample_data = {
            "runId": "rot_test_run_123",
            "status": "rotated",
            "mode": "live",
            "rotationDate": "2026-09-18",
            "previousConceptId": "old_concept_id",
            "selectedConceptId": "new_concept_id",
            "selectedTitle": "New Concept Title",
            "selectionReason": "Fresh candidate with meta-analysis evidence",
            "eligibleCount": 5,
            "recentHistoryLength": 2,
            "todayUpdated": True,
            "learnerProgressPreserved": True,
            # Sensitive data that should NEVER appear in markdown summary
            "apiKey": "AIzaSySecretApiKey",
            "privateKey": "-----BEGIN PRIVATE KEY-----",
        }
        md = format_rotation_summary_markdown(sample_data)

        required_metrics = [
            "Run ID",
            "Status",
            "Mode",
            "Rotation Date",
            "Previous Concept ID",
            "Selected Concept ID",
            "Selected Title",
            "Selection Reason",
            "Eligible Concepts Pool",
            "Recent Rotation History Size",
            "app_config/today Updated",
            "Learner Progress Preserved",
        ]
        for metric in required_metrics:
            self.assertIn(metric, md, f"Missing telemetry metric: {metric}")

        self.assertNotIn("AIzaSySecretApiKey", md)
        self.assertNotIn("BEGIN PRIVATE KEY", md)

    def test_ephemeral_credential_cleanup(self):
        """Ephemeral service account key is safely shredded upon completion."""
        self.assertIn("Ephemeral credential cleanup", self.content)
        self.assertIn("if: always()", self.content)
        self.assertTrue("shred" in self.content or "rm -f" in self.content)


if __name__ == "__main__":
    unittest.main()
