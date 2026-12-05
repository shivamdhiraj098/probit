"""Day-6 'Checking In' Reader for Probit's Sunday Wildcard Video Ideas.

When the user says 'checking in' in chat, this module loads the week's ranked
unconventional ideas from Firestore (`app_config/sunday_candidates` / `trend_ideas`),
auto-ranks if new ideas were scouted since the last ranking, and outputs a clean
numbered shortlist ready for the user to greenlight!
"""

import argparse
import json
import logging
from typing import Any, Dict

from tools.research_ingestion.config import load_env
from tools.research_ingestion.storage import IngestionStorage
from tools.trend_scout.scout_and_rank import (
    current_ist_now,
    fetch_week_ideas,
    get_upcoming_sunday_date,
    get_week_key,
    rank_weekly_ideas,
    scout_daily_ideas,
)

logger = logging.getLogger("probit.trend_scout.checkin")
load_env()


def run_checkin(auto_scout_if_empty: bool = True, force_rerank: bool = False) -> Dict[str, Any]:
    """Fetch (and rank if needed) this week's Sunday Wildcard trend ideas from Firestore."""
    now_ist = current_ist_now()
    week_key = get_week_key(now_ist)
    sunday_date = get_upcoming_sunday_date(now_ist)
    storage = IngestionStorage(dry_run=False)

    all_week_ideas = fetch_week_ideas(storage, week_key)
    if not all_week_ideas and auto_scout_if_empty:
        logger.info(f"No ideas found yet for {week_key}; running live multi-site scout now...")
        scout_daily_ideas(dry_run=False)
        all_week_ideas = fetch_week_ideas(storage, week_key)

    cand_doc = storage.db.collection("app_config").document("sunday_candidates").get()
    cand_data = cand_doc.to_dict() if cand_doc.exists else {}

    needs_rank = (
        force_rerank
        or not cand_data
        or cand_data.get("weekKey") != week_key
        or len(cand_data.get("topIdeas") or []) == 0
        or int(cand_data.get("totalScoutedThisWeek") or 0) < len(all_week_ideas)
    )
    if needs_rank and all_week_ideas:
        cand_data = rank_weekly_ideas(week_key=week_key, dry_run=False)

    gl_doc = storage.db.collection("app_config").document("sunday_greenlight").get()
    greenlight_data = gl_doc.to_dict() if gl_doc.exists else None

    return {
        "weekKey": week_key,
        "sundayDate": sunday_date,
        "totalScoutedThisWeek": len(all_week_ideas),
        "sourcesCovered": sorted(list({i.get("source", "other") for i in all_week_ideas})),
        "topIdeas": cand_data.get("topIdeas") or [],
        "currentGreenlight": greenlight_data,
    }


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
    parser = argparse.ArgumentParser(description="Probit Day-6 Checking-In Shortlist Viewer")
    parser.add_argument("--rerank", action="store_true", help="Force Gemini to re-rank this week's collected ideas")
    parser.add_argument("--no-scout", action="store_true", help="Do not auto-scout if week pool is empty")
    parser.add_argument("--json", action="store_true", help="Output machine-readable JSON")
    args = parser.parse_args()

    res = run_checkin(auto_scout_if_empty=not args.no_scout, force_rerank=args.rerank)
    if args.json:
        print(json.dumps(res, indent=2))
        return

    print(f"=== PROBIT SUNDAY CHECK-IN ({res['weekKey']} -> Sunday {res['sundayDate']}) ===")
    print(f"Total ideas scouted this week: {res['totalScoutedThisWeek']} | Sources: {', '.join(res['sourcesCovered'])}")
    gl = res.get("currentGreenlight") or {}
    if gl and gl.get("sundayDate") == res["sundayDate"]:
        print(f"Current Greenlight: [{gl.get('ideaId')}] {gl.get('idea', {}).get('title')} (published={gl.get('published')})")
    print()
    for idea in res["topIdeas"]:
        cat = idea.get("vibeCategory") or "Video Direction & Storytelling"
        print(f"#{idea.get('rank')} [{cat}] [{idea.get('source').upper()} - {idea.get('subSource')}] (Score: {idea.get('finalScore')})")
        print(f"   Title: {idea.get('title')}")
        print(f"   Why Popular: {idea.get('whyPopular')}")
        print(f"   Unconventional Pitch: {idea.get('pitch') or idea.get('unconventionalAngle')}")
        print(f"   ID: {idea.get('id')}")
        if idea.get("sourceUrl"):
            print(f"   URL: {idea.get('sourceUrl')}")
        print()


if __name__ == "__main__":
    main()
