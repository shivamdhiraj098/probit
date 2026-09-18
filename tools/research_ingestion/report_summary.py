"""Publish safe execution telemetry to GitHub Step Summary and console logs."""

import json
import os
from pathlib import Path
import sys
from typing import Any, Dict


def format_summary_markdown(data: Dict[str, Any]) -> str:
    """Format safe pipeline metrics as a GitHub markdown table (no secrets/abstracts)."""
    run_id = data.get("runId", "unknown")
    status = "SUCCESS" if data.get("success") else "FAILED"
    mode = str(data.get("mode", "unknown")).upper()
    discovered = data.get("candidatesDiscovered", 0)
    enriched = data.get("candidatesEnriched", 0)
    duplicates = data.get("duplicatesDetected", 0)
    eligible = data.get("eligibleForDrafting", 0)
    drafts = data.get("draftsGenerated", 0)
    published = data.get("autoPublishedCount", 0)
    quarantined = data.get("quarantinedCount", 0)
    skipped = data.get("skippedFinalizedCount", 0)
    today_untouched = data.get("todayConfigUntouched", True)

    lines = [
        "### Probit Weekly Pipeline Execution Summary",
        "",
        "| Metric | Value |",
        "| :--- | :--- |",
        f"| **Run ID** | `{run_id}` |",
        f"| **Status** | **{status}** |",
        f"| **Mode** | `{mode}` |",
        f"| **Candidates Discovered** | {discovered} |",
        f"| **Records Enriched** | {enriched} |",
        f"| **Duplicates Detected** | {duplicates} |",
        f"| **Eligible for Drafting** | {eligible} |",
        f"| **Drafts Created** | {drafts} |",
        f"| **Auto-Published Concepts** | {published} |",
        f"| **Quarantined Drafts** | {quarantined} |",
        f"| **Skipped Finalized Drafts** | {skipped} |",
        f"| **Today Pointer Isolated** | `{today_untouched}` |",
        "",
    ]
    return "\n".join(lines)


def main():
    if len(sys.argv) < 2:
        print("Usage: python -m tools.research_ingestion.report_summary <path_to_summary_json>")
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

    md = format_summary_markdown(data)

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
    print(" PROBIT PIPELINE EXECUTION TELEMETRY")
    print("=" * 64)
    for line in md.splitlines():
        if line.startswith("|"):
            print(line)
    print("=" * 64 + "\n")


if __name__ == "__main__":
    main()
