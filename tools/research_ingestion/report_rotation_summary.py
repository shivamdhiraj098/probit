"""Publish safe daily concept rotation telemetry to GitHub Step Summary and console logs."""

import json
import os
from pathlib import Path
import sys
from typing import Any, Dict


def format_rotation_summary_markdown(data: Dict[str, Any]) -> str:
    """Format safe daily rotation metrics as a GitHub markdown table (no secrets or sensitive data)."""
    run_id = data.get("runId", "unknown")
    status = str(data.get("status", "unknown")).upper()
    mode = str(data.get("mode", "unknown")).upper()
    rotation_date = data.get("rotationDate", "unknown")
    previous_concept_id = data.get("previousConceptId") or "none"
    selected_concept_id = data.get("selectedConceptId") or "none"
    selected_title = data.get("selectedTitle") or "none"
    selection_reason = data.get("selectionReason") or "none"
    eligible_count = data.get("eligibleCount", 0)
    history_len = data.get("recentHistoryLength", 0)
    today_updated = data.get("todayUpdated", False)
    learner_preserved = data.get("learnerProgressPreserved", True)

    lines = [
        "### Probit Daily Concept Rotation Summary",
        "",
        "| Metric | Value |",
        "| :--- | :--- |",
        f"| **Run ID** | `{run_id}` |",
        f"| **Status** | **{status}** |",
        f"| **Mode** | `{mode}` |",
        f"| **Rotation Date** | `{rotation_date}` |",
        f"| **Previous Concept ID** | `{previous_concept_id}` |",
        f"| **Selected Concept ID** | `{selected_concept_id}` |",
        f"| **Selected Title** | {selected_title} |",
        f"| **Selection Reason** | {selection_reason} |",
        f"| **Eligible Concepts Pool** | {eligible_count} |",
        f"| **Recent Rotation History Size** | {history_len} |",
        f"| **app_config/today Updated** | `{today_updated}` |",
        f"| **Learner Progress Preserved** | `{learner_preserved}` |",
        "",
    ]
    return "\n".join(lines)


def main():
    if len(sys.argv) < 2:
        print("Usage: python -m tools.research_ingestion.report_rotation_summary <path_to_summary_json>")
        sys.exit(1)

    summary_file = Path(sys.argv[1])
    if not summary_file.is_file():
        print(f"Summary file not found at: {summary_file}")
        sys.exit(0)

    try:
        with open(summary_file, "r", encoding="utf-8") as f:
            data = json.load(f)
    except Exception as exc:
        print(f"Failed to read or parse summary file: {exc}")
        sys.exit(1)

    md = format_rotation_summary_markdown(data)

    # 1. Output to GITHUB_STEP_SUMMARY if present
    step_summary_path = os.environ.get("GITHUB_STEP_SUMMARY")
    if step_summary_path:
        try:
            with open(step_summary_path, "a", encoding="utf-8") as sf:
                sf.write(md + "\n")
        except Exception as exc:
            print(f"Warning: Could not write to GITHUB_STEP_SUMMARY: {exc}")

    # 2. Print safe formatted summary to job logs (Zero secrets)
    print("\n" + "=" * 64)
    print(" PROBIT DAILY CONCEPT ROTATION TELEMETRY")
    print("=" * 64)
    for line in md.splitlines():
        if line.startswith("|"):
            print(line)
    print("=" * 64 + "\n")


if __name__ == "__main__":
    main()
