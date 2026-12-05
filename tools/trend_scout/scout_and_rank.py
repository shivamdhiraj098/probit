"""Daily Multi-Site Trend Scout & Day-6 Weekly Idea Ranker for Probit's Sunday Wildcard Videos.

Workflow:
- Mon-Sat (Daily): `scout_daily_ideas()` visits Substack, Quora, Exploding Topics,
  AnswerThePublic (Google Suggest), Google Trends, Reddit & Viral Comments, uses
  Gemini 4 Hydrogen to extract the 6-8 most popular & unconventional video ideas,
  and persists them in Firestore collection `trend_ideas` keyed by ISO week (`weekKey`).
- Day 6 (Saturday) / On-Demand: `rank_weekly_ideas()` pulls all ideas collected
  across the entire week in `trend_ideas`, ranks the Top 8 freshest / most
  unconventional ideas with Gemini 4 Hydrogen, and saves the ranked shortlist to
  `app_config/sunday_candidates` so the user can review via `"checking in"` and
  greenlight 1 idea for Sunday's video!
"""

import argparse
from datetime import datetime, timedelta, timezone
import hashlib
import json
import logging
import os
from pathlib import Path
import re
import time
from typing import Any, Dict, List, Optional

from tools.research_ingestion.config import load_env
from tools.research_ingestion.storage import IngestionStorage
from tools.trend_scout.sources import fetch_all_daily_signals

logger = logging.getLogger("probit.trend_scout")
load_env()

IST = timezone(timedelta(hours=5, minutes=30))
TREND_MODELS = [
    "gemini-4-hydrogen",
    "gemini-3.6-flash",
    "gemini-3.8-flash",
    "gemini-3.7-flash",
    "gemini-3.5-flash-lite",
]


def current_ist_now() -> datetime:
    return datetime.now(IST)


def get_week_key(dt: Optional[datetime] = None) -> str:
    """Return ISO week key like '2026-W49' (Monday..Sunday belong to the same week)."""
    d = dt or current_ist_now()
    iso_year, iso_week, _ = d.isocalendar()
    return f"{iso_year}-W{iso_week:02d}"


def get_upcoming_sunday_date(dt: Optional[datetime] = None) -> str:
    """Return the YYYY-MM-DD of this week's Sunday (today if Sunday, otherwise next Sunday)."""
    d = dt or current_ist_now()
    days_until_sunday = (6 - d.weekday()) % 7
    sun = d + timedelta(days=days_until_sunday)
    return sun.strftime("%Y-%m-%d")


def _slug_id(week_key: str, source: str, title: str) -> str:
    norm = re.sub(r"[^a-z0-9]+", "_", f"{source}_{title}".lower()).strip("_")
    h = hashlib.sha1(f"{week_key}:{norm}".encode("utf-8")).hexdigest()[:10]
    return f"trend_{week_key.replace('-', '_')}_{source}_{h}"


def _call_gemini_json(prompt: str, temperature: float = 0.45) -> Optional[Dict[str, Any]]:
    """Call Gemini 4 Hydrogen first with automatic retry and resilient 3.x fallbacks."""
    api_key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
    if not api_key:
        logger.warning("GEMINI_API_KEY not configured; falling back to deterministic trend scoring.")
        return None

    try:
        from google import genai
        from google.genai import types
        client = genai.Client(api_key=api_key, http_options={"timeout": 90000})
    except Exception as exc:
        logger.warning(f"Gemini SDK init failed ({exc}); using deterministic scoring.")
        return None

    for model_id in TREND_MODELS:
        for attempt in (1, 2):
            try:
                resp = client.models.generate_content(
                    model=model_id,
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        response_mime_type="application/json",
                        temperature=temperature,
                    ),
                )
                text = (resp.text or "").strip()
                text = re.sub(r"^```(?:json)?\s*", "", text, flags=re.I)
                text = re.sub(r"\s*```$", "", text)
                parsed = json.loads(text)
                logger.info(f"Trend AI completed using {model_id}.")
                return parsed
            except Exception as exc:
                logger.warning(f"Trend AI with {model_id} (attempt {attempt}/2) failed: {exc}")
                if attempt == 1 and ("503" in str(exc) or "UNAVAILABLE" in str(exc)):
                    time.sleep(2.5)
                    continue
                break
    return None


def _deterministic_curate(signals: List[Dict[str, Any]], max_ideas: int = 8) -> List[Dict[str, Any]]:
    """Fallback curation when dry-run or Gemini is unavailable: pick top diverse items across sources."""
    by_source: Dict[str, List[Dict[str, Any]]] = {}
    for sig in signals:
        by_source.setdefault(sig.get("source", "other"), []).append(sig)
    for lst in by_source.values():
        lst.sort(key=lambda x: int(x.get("engagementNumeric") or 0), reverse=True)

    picked: List[Dict[str, Any]] = []
    source_order = ["reddit", "substack", "exploding_topics", "quora", "answerthepublic", "google_trends", "comments"]
    idx = 0
    while len(picked) < max_ideas and idx < 4:
        for src in source_order:
            lst = by_source.get(src) or []
            if idx < len(lst):
                s = lst[idx]
                picked.append({
                    "title": s["title"][:110],
                    "source": src,
                    "subSource": s.get("subSource", src),
                    "sourceUrl": s.get("url", ""),
                    "whyPopular": s.get("engagement", "Popular trending topic"),
                    "unconventionalAngle": f"Why everyone is talking about '{s['title'][:75]}' — and the hidden human psychology behind it.",
                    "summary": s.get("snippet") or s["title"],
                    "takeaway": "Spot shifting audience behavior early and adapt your brand message before competitors notice.",
                    "keyFacts": [s.get("snippet") or s["title"]],
                    "noveltyScore": 7.8,
                    "viralScore": min(9.5, 6.5 + min(3.0, float(s.get("engagementNumeric", 40)) / 100.0)),
                })
                if len(picked) >= max_ideas:
                    break
        idx += 1
    return picked


def scout_daily_ideas(
    dry_run: bool = False,
    output_dir: str = "output/trends",
) -> Dict[str, Any]:
    """Visit all 6+ sites today, extract 6-8 popular & unconventional video ideas, and save to Firestore `trend_ideas`."""
    now_ist = current_ist_now()
    today_str = now_ist.strftime("%Y-%m-%d")
    week_key = get_week_key(now_ist)
    sunday_date = get_upcoming_sunday_date(now_ist)

    logger.info(f"=== Starting Daily Trend Scout (Date={today_str}, Week={week_key}, Sunday={sunday_date}, DryRun={dry_run}) ===")
    signals = fetch_all_daily_signals()

    if not signals:
        logger.warning("No live signals fetched across sources today.")
        return {"date": today_str, "weekKey": week_key, "signalsFetched": 0, "ideasSaved": 0, "ideas": []}

    # Keep top 55 most engaging diverse signals for Gemini curation
    by_src: Dict[str, List[Dict[str, Any]]] = {}
    for s in signals:
        by_src.setdefault(s.get("source", "other"), []).append(s)
    trimmed_signals: List[Dict[str, Any]] = []
    for src, lst in by_src.items():
        lst.sort(key=lambda x: int(x.get("engagementNumeric") or 0), reverse=True)
        trimmed_signals.extend(lst[:9])

    curated_raw: List[Dict[str, Any]] = []
    if dry_run:
        curated_raw = _deterministic_curate(trimmed_signals, max_ideas=7)
    else:
        prompt = f"""You are an elite Creative Director, Video Strategist & Filmmaking Trend Scout for Probit's Sunday Wildcard Video (60-second animated Reels/Shorts).

TARGET TOPIC NICHE (STRICT — EVERY SELECTED IDEA MUST FIT ONE OR MORE OF THESE):
1. **Video Direction & Reelography**: Exact video/reel structures, pacing, editing cuts (J-cuts, match cuts, jump-cut rhythm), camera angles, framing, lighting & script formulas designed to trigger a specific predetermined vibe:
   - **Funny / Comedy** vibe
   - **Motivational / Inspiring** vibe
   - **Sales / Buy / Conversion** vibe
   - **Likes / Comments / Shares / Virality** vibe
2. **Content Strategy & Short-Form Virality**: Scroll-stopping hooks, retention engineering, comment-trigger mechanics, viral format teardowns.
3. **Advertisements & Creative Campaigns**: Unconventional ad campaigns, iconic commercials, guerrilla marketing stunts, brand film direction.
4. **Filmography, Cinematography, Storytelling & Creativity**: Visual storytelling techniques, narrative arcs, sound design tricks, unconventional creative direction.

Below are REAL, LIVE trending posts, essays, questions, breakout trends, and viral comments collected today ({today_str}) from Reddit (r/videography, r/Filmmakers, r/VideoEditing, r/NewTubers, r/storytelling, r/advertising, r/socialmedia, r/copywriting), Substack, Quora, Exploding Topics, AnswerThePublic (Google Suggest), Google Trends, and HN discussions:

RAW SIGNALS TODAY:
{json.dumps(trimmed_signals, indent=2)[:28000]}

YOUR TASK:
Pick **6 to 8** of the MOST POPULAR, FRESH, UNCONVENTIONAL, and PRACTICAL ideas strictly inside the **Video Direction / Reelography / Content Strategy / Ad Campaigns / Filmography / Storytelling / Creativity** niche!
RULES:
1. **Strictly grounded**: Every idea MUST tie directly to one of the RAW SIGNALS above (preserve the real `source`, `subSource`, and `sourceUrl`!). NEVER invent fake numbers or fake posts.
2. **Reject off-topic noise**: Immediately skip unrelated tech/finance/sports/generic SaaS news unless it specifically demonstrates a brilliant ad campaign, viral video format, storytelling structure, or creative strategy!
3. **Actionable craft**: Whenever a signal is about video/reels/ads/storytelling, highlight the concrete **structure, cuts, camera angles, script beats, or predetermined vibe** (`Funny`, `Motivational`, `Sales/Buy`, `Likes/Comments/Virality`, `Ad Campaign`, `Filmography`, `Storytelling`, `Content Strategy`).
4. **Cross-site diversity**: Spread your picks across as many of the 7 sites as possible.
5. Score honestly on `noveltyScore` (1-10: how unconventional/fresh) and `viralScore` (1-10: popularity + scroll-stopping creator appeal).

Return ONLY valid JSON:
{{
  "ideas": [
    {{
      "title": "Punchy, curiosity-gap title (under 85 chars)",
      "vibeCategory": "Video Direction | Reelography (Funny) | Reelography (Motivational) | Reelography (Sales/Buy) | Reelography (Virality/Comments) | Content Strategy | Ad Campaign | Filmography | Storytelling & Creativity",
      "source": "reddit | substack | quora | exploding_topics | answerthepublic | google_trends | comments",
      "subSource": "Exact subreddit, newsletter, or site section",
      "sourceUrl": "Exact URL from the raw signal",
      "whyPopular": "Exact engagement/popularity proof (upvotes, comments, search rank, breakout growth)",
      "unconventionalAngle": "1-2 crisp sentences explaining the surprising/unconventional video direction, cut/angle/script formula, or campaign twist",
      "summary": "2-3 simple everyday-English sentences breaking down the structure, technique, or campaign from the signal",
      "takeaway": "1 concrete, immediately usable video/creative rule for creators & marketers",
      "keyFacts": ["Concrete grounded technique/cut/angle/fact 1", "Concrete grounded technique/fact 2"],
      "noveltyScore": 8.8,
      "viralScore": 9.1
    }}
  ]
}}"""
        ai_out = _call_gemini_json(prompt, temperature=0.45)
        if ai_out and isinstance(ai_out.get("ideas"), list) and ai_out["ideas"]:
            curated_raw = ai_out["ideas"][:8]
        else:
            curated_raw = _deterministic_curate(trimmed_signals, max_ideas=7)

    storage = IngestionStorage(dry_run=dry_run)
    saved_ideas: List[Dict[str, Any]] = []

    for item in curated_raw:
        title = str(item.get("title") or "").strip()
        source = str(item.get("source") or "reddit").strip().lower()
        if not title:
            continue
        idea_id = _slug_id(week_key, source, title)
        novelty = float(item.get("noveltyScore") or 7.5)
        viral = float(item.get("viralScore") or 7.5)
        composite = round(0.55 * novelty + 0.45 * viral, 2)

        doc = {
            "id": idea_id,
            "weekKey": week_key,
            "sundayDate": sunday_date,
            "scoutedDate": today_str,
            "vibeCategory": str(item.get("vibeCategory") or "Video Direction & Storytelling"),
            "source": source,
            "subSource": str(item.get("subSource") or source),
            "sourceUrl": str(item.get("sourceUrl") or ""),
            "title": title,
            "whyPopular": str(item.get("whyPopular") or "Trending across community feeds"),
            "unconventionalAngle": str(item.get("unconventionalAngle") or ""),
            "summary": str(item.get("summary") or ""),
            "takeaway": str(item.get("takeaway") or ""),
            "keyFacts": item.get("keyFacts") if isinstance(item.get("keyFacts"), list) else [],
            "noveltyScore": round(novelty, 2),
            "viralScore": round(viral, 2),
            "compositeScore": composite,
            "status": "scouted",
            "updatedAt": datetime.now(timezone.utc).isoformat(),
        }

        if not dry_run:
            # Preserve 'greenlit' or 'published' status if already set earlier in the week
            ref = storage.db.collection("trend_ideas").document(idea_id)
            existing = ref.get()
            if existing.exists:
                old_status = (existing.to_dict() or {}).get("status")
                if old_status in ("greenlit", "published"):
                    doc["status"] = old_status
            else:
                doc["createdAt"] = doc["updatedAt"]
            ref.set(doc, merge=True)

        saved_ideas.append(doc)

    out_path = Path(output_dir)
    out_path.mkdir(parents=True, exist_ok=True)
    (out_path / f"daily_scout_{today_str}.json").write_text(
        json.dumps({"date": today_str, "weekKey": week_key, "ideas": saved_ideas}, indent=2),
        encoding="utf-8",
    )

    logger.info(f"Daily Trend Scout complete: fetched {len(signals)} signals -> saved {len(saved_ideas)} curated ideas to Firestore 'trend_ideas' (week={week_key}).")
    return {
        "date": today_str,
        "weekKey": week_key,
        "sundayDate": sunday_date,
        "signalsFetched": len(signals),
        "ideasSaved": len(saved_ideas),
        "ideas": saved_ideas,
    }


def fetch_week_ideas(storage: IngestionStorage, week_key: str) -> List[Dict[str, Any]]:
    """Load all trend ideas collected in Firestore `trend_ideas` for a given ISO week."""
    if storage.dry_run:
        return []
    docs = (
        storage.db.collection("trend_ideas")
        .where("weekKey", "==", week_key)
        .stream()
    )
    items: List[Dict[str, Any]] = []
    for d in docs:
        data = d.to_dict() or {}
        data["id"] = d.id
        items.append(data)
    items.sort(key=lambda x: float(x.get("compositeScore") or 0), reverse=True)
    return items


def rank_weekly_ideas(
    week_key: Optional[str] = None,
    dry_run: bool = False,
    output_dir: str = "output/trends",
    seed_ideas: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """Day 6 (Saturday) Weekly Ranker: ranks all ideas collected throughout the week into the Top 8 unconventional picks."""
    now_ist = current_ist_now()
    wk = week_key or get_week_key(now_ist)
    sunday_date = get_upcoming_sunday_date(now_ist)
    storage = IngestionStorage(dry_run=dry_run)

    all_ideas = list(seed_ideas) if seed_ideas is not None else fetch_week_ideas(storage, wk)
    logger.info(f"=== Starting Weekly Trend Ranking (Week={wk}, Sunday={sunday_date}, Pool={len(all_ideas)} ideas) ===")

    if not all_ideas:
        return {
            "weekKey": wk,
            "sundayDate": sunday_date,
            "totalScoutedThisWeek": 0,
            "topIdeas": [],
        }

    # Exclude already-published ideas if any
    candidates = [i for i in all_ideas if i.get("status") != "published"]
    if not candidates:
        candidates = all_ideas

    ranked_ids: List[Dict[str, Any]] = []
    if not dry_run and len(candidates) > 1:
        compact = [
            {
                "id": c["id"],
                "title": c.get("title"),
                "source": c.get("source"),
                "subSource": c.get("subSource"),
                "scoutedDate": c.get("scoutedDate"),
                "whyPopular": c.get("whyPopular"),
                "unconventionalAngle": c.get("unconventionalAngle"),
                "summary": c.get("summary"),
                "noveltyScore": c.get("noveltyScore"),
                "viralScore": c.get("viralScore"),
            }
            for c in candidates[:40]
        ]
        prompt = f"""You are the Head Creative Director for Probit's Sunday Wildcard Video (focused strictly on **Video Direction, Reelography — cuts/angles/structures/scripts for Funny, Motivational, Sales/Buy, and Likes/Comments/Virality vibes — Content Strategy, Advertisements, Creative Campaigns, Filmography, Storytelling & Unconventional Creativity**).
Throughout this week ({wk}), our scout collected {len(compact)} trending ideas from Substack, Quora, Exploding Topics, AnswerThePublic, Google Trends, Reddit, and Viral Comments.

WEEK'S COLLECTED IDEAS:
{json.dumps(compact, indent=2)[:28000]}

RANK the **Top 8** BEST, MOST NEW, UNCONVENTIONAL, and VIRAL creative/video-direction ideas for the user to choose from on Day 6 check-in!
CRITERIA:
1. Strictly prioritize **video direction, reelography (structures, cuts, angles, scripts for specific vibes: funny, motivational, sales/buy, likes/comments/virality), ad campaigns, filmography, storytelling, creativity & content strategy** — drop any generic off-topic idea!
2. Prioritize **genuinely surprising / counterintuitive / unconventional ideas** over predictable textbook advice.
3. Reward **strong real popularity / engagement signals** (high upvotes, breakout growth, trending searches).
4. Deduplicate near-identical topics — keep 8 genuinely distinct ideas spanning multiple sites!
5. Give each pick a punchy 1-line `pitch` explaining the exact creative/video hook and why it will crush as a 60-second animated Short!

Return ONLY valid JSON:
{{
  "ranked": [
    {{
      "rank": 1,
      "id": "exact_id_from_input",
      "pitch": "1-sentence punchy pitch for why this unconventional idea will go viral",
      "finalScore": 9.4
    }}
  ]
}}"""
        ai_rank = _call_gemini_json(prompt, temperature=0.3)
        if ai_rank and isinstance(ai_rank.get("ranked"), list):
            ranked_ids = ai_rank["ranked"]

    by_id = {c["id"]: c for c in candidates}
    top_ideas: List[Dict[str, Any]] = []
    seen_ids: set[str] = set()

    for entry in ranked_ids:
        cid = str(entry.get("id") or "")
        if cid in by_id and cid not in seen_ids:
            seen_ids.add(cid)
            merged = dict(by_id[cid])
            merged["rank"] = len(top_ideas) + 1
            merged["pitch"] = str(entry.get("pitch") or merged.get("unconventionalAngle") or "")
            merged["finalScore"] = round(float(entry.get("finalScore") or merged.get("compositeScore") or 8.0), 2)
            top_ideas.append(merged)
            if len(top_ideas) >= 8:
                break

    # Backfill deterministically if Gemini returned fewer than 8
    for c in candidates:
        if len(top_ideas) >= min(8, len(candidates)):
            break
        if c["id"] not in seen_ids:
            seen_ids.add(c["id"])
            merged = dict(c)
            merged["rank"] = len(top_ideas) + 1
            merged["pitch"] = merged.get("unconventionalAngle") or merged.get("summary") or ""
            merged["finalScore"] = float(merged.get("compositeScore") or 7.5)
            top_ideas.append(merged)

    payload = {
        "weekKey": wk,
        "sundayDate": sunday_date,
        "rankedAt": datetime.now(timezone.utc).isoformat(),
        "totalScoutedThisWeek": len(all_ideas),
        "sourcesCovered": sorted(list({i.get("source", "other") for i in all_ideas})),
        "topIdeas": top_ideas,
    }

    if not dry_run:
        storage.db.collection("app_config").document("sunday_candidates").set(payload)
        for ti in top_ideas:
            if ti.get("status") == "scouted":
                storage.db.collection("trend_ideas").document(ti["id"]).set(
                    {"status": "shortlisted", "weeklyRank": ti["rank"]}, merge=True
                )

    out_path = Path(output_dir)
    out_path.mkdir(parents=True, exist_ok=True)
    (out_path / "weekly_shortlist.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")

    logger.info(f"Weekly Ranking complete: shortlisted Top {len(top_ideas)} ideas from {len(all_ideas)} total for Sunday {sunday_date}.")
    return payload


def main():
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    parser = argparse.ArgumentParser(description="Probit Daily Trend Scout & Day-6 Weekly Ranker")
    parser.add_argument("--scout", action="store_true", help="Run daily multi-site trend scouting")
    parser.add_argument("--rank", action="store_true", help="Run weekly ranking into app_config/sunday_candidates")
    parser.add_argument("--rank-on-saturday", action="store_true", help="Also rank automatically if today is Saturday (Day 6 IST)")
    parser.add_argument("--clear-week", action="store_true", help="Clear existing scouted ideas for the current week before scouting fresh ones")
    parser.add_argument("--dry-run", action="store_true", help="Simulate without writing to Firestore or calling Gemini")
    parser.add_argument("--json", action="store_true", help="Output JSON summary")
    args = parser.parse_args()

    if args.clear_week and not args.dry_run:
        wk = get_week_key()
        st = IngestionStorage(dry_run=False)
        deleted = 0
        for d in st.db.collection("trend_ideas").where("weekKey", "==", wk).stream():
            if (d.to_dict() or {}).get("status") not in ("greenlit", "published"):
                d.reference.delete()
                deleted += 1
        logger.info(f"Cleared {deleted} previous scouted idea(s) for week '{wk}' before fresh scout.")

    do_scout = args.scout or (not args.rank)
    is_saturday = current_ist_now().weekday() == 5
    do_rank = args.rank or (args.rank_on_saturday and is_saturday)

    result: Dict[str, Any] = {}
    scout_res = None
    if do_scout:
        scout_res = scout_daily_ideas(dry_run=args.dry_run)
        result["scout"] = {
            "date": scout_res["date"],
            "weekKey": scout_res["weekKey"],
            "signalsFetched": scout_res["signalsFetched"],
            "ideasSaved": scout_res["ideasSaved"],
        }

    if do_rank:
        seed = scout_res["ideas"] if (args.dry_run and scout_res) else None
        rank_res = rank_weekly_ideas(dry_run=args.dry_run, seed_ideas=seed)
        result["ranking"] = {
            "weekKey": rank_res["weekKey"],
            "sundayDate": rank_res["sundayDate"],
            "totalScoutedThisWeek": rank_res["totalScoutedThisWeek"],
            "shortlistedCount": len(rank_res["topIdeas"]),
            "sourcesCovered": rank_res.get("sourcesCovered", []),
        }

    if args.json:
        print(json.dumps(result, indent=2))
    else:
        print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
