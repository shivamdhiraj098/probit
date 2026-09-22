"""Regression check: Verify web cache invalidation policies and onboarding bundle freshness."""

import json
import os
import sys
from pathlib import Path

def test_web_source_files(project_root: Path):
    print("Checking web source files...")
    index_html_path = project_root / "web" / "index.html"
    assert index_html_path.is_file(), f"Missing {index_html_path}"
    index_html = index_html_path.read_text(encoding="utf-8")
    assert "navigator.serviceWorker.getRegistrations()" in index_html, "web/index.html missing service worker unregistration"
    assert "registrations[i].unregister()" in index_html, "web/index.html missing unregister() call"
    assert "caches.delete" in index_html, "web/index.html missing CacheStorage clearing"
    print("  [PASS] web/index.html includes force-unregister and cache clearing.")

    sw_path = project_root / "web" / "flutter_service_worker.js"
    assert sw_path.is_file(), f"Missing {sw_path}"
    sw_code = sw_path.read_text(encoding="utf-8")
    assert "self.registration.unregister()" in sw_code, "web/flutter_service_worker.js missing unregister()"
    assert "self.skipWaiting()" in sw_code, "web/flutter_service_worker.js missing skipWaiting()"
    print("  [PASS] web/flutter_service_worker.js includes self-destruct and client reload.")

def test_firebase_hosting_headers(project_root: Path):
    print("Checking firebase.json hosting headers...")
    firebase_json_path = project_root / "firebase.json"
    assert firebase_json_path.is_file(), f"Missing {firebase_json_path}"
    with open(firebase_json_path, "r", encoding="utf-8") as f:
        config = json.load(f)

    hosting = config.get("hosting", {})
    headers = hosting.get("headers", [])
    assert len(headers) > 0, "firebase.json hosting missing 'headers' section"

    header_sources = {h.get("source"): {item["key"]: item["value"] for item in h.get("headers", [])} for h in headers}

    required_sources = [
        "**/*.@(html|js|json)",
        "flutter_service_worker.js",
        "index.html",
        "main.dart.js",
        "flutter_bootstrap.js",
        "version.json",
    ]

    for src in required_sources:
        assert src in header_sources, f"firebase.json missing header rule for '{src}'"
        assert header_sources[src].get("Cache-Control") == "no-cache, no-store, must-revalidate", (
            f"Rule for '{src}' does not enforce 'no-cache, no-store, must-revalidate'"
        )

    print("  [PASS] firebase.json properly enforces no-cache headers for all critical web assets.")

def test_build_bundle(project_root: Path):
    build_dir = project_root / "build" / "web"
    if not build_dir.is_dir():
        print("  [SKIP] build/web not found yet. Run 'flutter build web --release' first.")
        return

    print("Checking build/web distribution bundle...")
    index_html = (build_dir / "index.html").read_text(encoding="utf-8")
    assert "navigator.serviceWorker.getRegistrations()" in index_html, "build/web/index.html missing unregister script"
    print("  [PASS] build/web/index.html includes force-unregister.")

    main_js_path = build_dir / "main.dart.js"
    assert main_js_path.is_file(), "build/web/main.dart.js not found"
    main_js = main_js_path.read_text(encoding="utf-8", errors="ignore")

    required_tokens = [
        "onboardingCompleted",
        "Probit Onboarding",
        "Personalize Your Daily Research Paper",
        "Methodology Primer for Learners",
        "Recommended for your sector",
    ]

    for token in required_tokens:
        assert token in main_js, f"build/web/main.dart.js missing required onboarding token: '{token}'"

    print(f"  [PASS] build/web/main.dart.js ({len(main_js)} chars) contains all onboarding tokens.")

if __name__ == "__main__":
    root = Path(__file__).resolve().parent.parent
    try:
        test_web_source_files(root)
        test_firebase_hosting_headers(root)
        test_build_bundle(root)
        print("\nAll web cache and onboarding regression checks PASSED.")
    except Exception as e:
        print(f"\n[FAIL] Regression check failed: {e}")
        sys.exit(1)
