"""Deterministic marketing-relevance filter for Probit research ingestion.

Evaluates research papers across five dimensions:
1. OpenAlex topics
2. Title
3. Abstract
4. Journal and subject area
5. Marketing subtopics (strictly from the 8 allowed Probit subtopics)
"""

import re
from typing import Any, Dict, List, Tuple

# Strictly allowed marketing subtopics for Probit
ALLOWED_SUBTOPICS: List[str] = [
    "Advertising",
    "Branding",
    "Consumer behaviour",
    "Pricing",
    "Marketing strategy",
    "Digital marketing",
    "Customer decision-making",
    "Marketing measurement",
]

# Subtopic detection patterns (evaluated against title, abstract, and topics)
SUBTOPIC_PATTERNS: Dict[str, List[re.Pattern]] = {
    "Advertising": [
        re.compile(r"\b(advertis(ing|ement|ements|er|ers)?|ad campaign(s)?|sponsored ad(s)?|commercials?|ad exposure|ad copy|banner ad(s)?|native ad(s)?|display ad(s)?)\b", re.IGNORECASE),
    ],
    "Branding": [
        re.compile(r"\b(brand(s|ed|ing)?|brand equity|brand identity|brand image|brand loyalty|brand awareness|brand personality|rebrand(ing)?)\b", re.IGNORECASE),
    ],
    "Consumer behaviour": [
        re.compile(r"\b(consumer behavio[u]?r|shopper behavio[u]?r|buyer behavio[u]?r|consumer psychology|consumer attitude(s)?|purchas(e|ing) behavio[u]?r|impulse buy(ing)?|consumer sentiment|prosumer)\b", re.IGNORECASE),
    ],
    "Pricing": [
        re.compile(r"\b(pricing|price sensitivity|willingness to pay|dynamic pricing|price discount(s)?|discounting|price perception(s)?|price elasticity|promotional pricing|freemium pricing|pay-what-you-want)\b", re.IGNORECASE),
    ],
    "Marketing strategy": [
        re.compile(r"\b(marketing strateg(y|ies)|market orientation|go-to-market|competitive positioning|marketing management|market segmentation|product positioning|marketing mix|market entry strategy|relationship marketing)\b", re.IGNORECASE),
    ],
    "Digital marketing": [
        re.compile(r"\b(digital marketing|digital advertising|social media marketing|influencer marketing|search engine marketing|\bseo\b|\bsem\b|content marketing|e-commerce marketing|online advertising|email marketing|click-through rate|\bctr\b)\b", re.IGNORECASE),
    ],
    "Customer decision-making": [
        re.compile(r"\b(customer decision|consumer decision|shopper decision|buyer decision|purchase decision|choice architecture|choice overload|default option(s)?|\bnudge(s)?\b|customer choice|heuristics in consumer)\b", re.IGNORECASE),
    ],
    "Marketing measurement": [
        re.compile(r"\b(marketing measurement|marketing metrics|marketing roi|marketing mix model(l)?ing|\bmmm\b|multi-touch attribution|customer lifetime value|\bclv\b|\bcltv\b|marketing analytics|brand tracking|advertising effectiveness)\b", re.IGNORECASE),
    ],
}

# Core marketing journals (grant top journal score)
CORE_MARKETING_JOURNALS = [
    "journal of marketing",
    "journal of marketing research",
    "journal of consumer research",
    "marketing science",
    "journal of the academy of marketing science",
    "international journal of research in marketing",
    "journal of advertising",
    "journal of advertising research",
    "journal of interactive marketing",
    "journal of retailing",
    "journal of consumer psychology",
    "psychology & marketing",
    "psychology and marketing",
    "journal of business research",
    "marketing letters",
    "european journal of marketing",
    "quantitative marketing and economics",
    "journal of public policy & marketing",
    "journal of brand management",
    "journal of product & brand management",
    "journal of services marketing",
    "industrial marketing management",
]

# Related business and behavioral decision journals (moderate journal score)
RELATED_BUSINESS_JOURNALS = [
    "management science",
    "harvard business review",
    "strategic management journal",
    "journal of management",
    "organizational behavior and human decision processes",
    "journal of behavioral decision making",
    "behavioural public policy",
    "behavioral public policy",
    "journal of economic behavior & organization",
    "journal of economic behavior and organization",
    "decision sciences",
    "journal of business ethics",
    "journal of consumer affairs",
]

# Explicitly irrelevant domains and journals (heavy penalty)
IRRELEVANT_JOURNAL_KEYWORDS = [
    "lancet",
    "jama",
    "bmj",
    "new england journal of medicine",
    "cancer",
    "oncology",
    "cardiology",
    "surgery",
    "surgical",
    "radiology",
    "pediatrics",
    "immunology",
    "virology",
    "cell biology",
    "physical review",
    "astrophysics",
    "geology",
    "geotechnical",
    "crop science",
    "veterinary",
    "molecular biology",
]

IRRELEVANT_TOPIC_KEYWORDS = [
    "medicine",
    "oncology",
    "cardiology",
    "surgery",
    "pediatrics",
    "radiology",
    "immunology",
    "pharmacology",
    "molecular biology",
    "biochemistry",
    "genetics",
    "physics",
    "astronomy",
    "geology",
    "materials science",
    "mechanical engineering",
    "civil engineering",
    "agricultural and biological sciences",
    "veterinary",
]

# Relevance score thresholds
RELEVANCE_THRESHOLD_HIGH = 0.70
RELEVANCE_THRESHOLD_BORDERLINE = 0.40


def extract_matched_subtopics(text: str) -> List[str]:
    """Identify which of the 8 allowed marketing subtopics are present in text."""
    matched: List[str] = []
    for subtopic, patterns in SUBTOPIC_PATTERNS.items():
        for pattern in patterns:
            if pattern.search(text):
                matched.append(subtopic)
                break
    matched.sort()
    return matched


def evaluate_marketing_relevance(record: Dict[str, Any]) -> Dict[str, Any]:
    """Deterministic evaluation of marketing relevance across 5 criteria.
    
    Returns record enriched with:
      - relevanceScore: float (0.0 to 1.0)
      - relevanceReason: str explanation of the scoring breakdown
      - matchedSubtopics: List[str] matching canonical subtopics
      - reviewRequired: bool (True if borderline)
      - status: 'enriched' (if relevant), 'review_required' (borderline), or 'irrelevant'
    """
    title = (record.get("title") or "").strip()
    abstract = (record.get("abstract") or "").strip()
    journal = (record.get("journal") or "").strip().lower()
    topics = [t.lower() for t in (record.get("topics") or [])]
    
    combined_text = f"{title} {abstract} {' '.join(topics)}"

    # 1. Match allowed subtopics
    matched_subtopics = extract_matched_subtopics(combined_text)

    # 2. Journal and subject area scoring (0 to 25 pts)
    journal_pts = 0
    journal_reason = "Unknown or general journal"
    if any(core in journal for core in CORE_MARKETING_JOURNALS):
        journal_pts = 25
        journal_reason = f"Top-tier marketing journal ('{record.get('journal')}')"
    elif any(rel in journal for rel in RELATED_BUSINESS_JOURNALS):
        journal_pts = 15
        journal_reason = f"Business/decision science journal ('{record.get('journal')}')"
    elif any(irr in journal for irr in IRRELEVANT_JOURNAL_KEYWORDS):
        journal_pts = -35
        journal_reason = f"Medical/STEM non-business journal ('{record.get('journal')}')"

    # 3. OpenAlex topics scoring (0 to 25 pts)
    topic_pts = 0
    topic_matches: List[str] = []
    has_negative_topic = False
    
    for t in topics:
        if any(irr in t for irr in IRRELEVANT_TOPIC_KEYWORDS):
            has_negative_topic = True
            break
        if any(kw in t for kw in ["marketing", "consumer", "advertising", "brand", "pricing", "shopper", "retail"]):
            topic_matches.append(t)
        elif any(kw in t for kw in ["behavioral economics", "decision making", "applied psychology", "e-commerce", "business"]):
            topic_matches.append(t)

    if has_negative_topic:
        topic_pts = -30
        topic_reason = "Topics contain off-target clinical/STEM domain"
    elif len(topic_matches) >= 2:
        topic_pts = 25
        topic_reason = f"Strong marketing topics ({', '.join(topic_matches[:3])})"
    elif len(topic_matches) == 1:
        topic_pts = 15
        topic_reason = f"Relevant topic ({topic_matches[0]})"
    else:
        topic_pts = 0
        topic_reason = "No marketing-specific topics in OpenAlex"

    # 4. Title scoring (0 to 25 pts)
    title_lower = title.lower()
    title_pts = 0
    title_subtopics = extract_matched_subtopics(title_lower)
    if any(irr in title_lower for irr in ["patient", "in vitro", "tumor", "syndrome", "therapy", "clinical trial", "nanoparticle", "quantum"]):
        title_pts = -30
        title_reason = "Title contains non-business/clinical indicators"
    elif len(title_subtopics) >= 1 or any(kw in title_lower for kw in ["marketing", "consumer", "shopper", "buyer", "brand", "pricing"]):
        title_pts = 25
        title_reason = f"Title directly focuses on marketing subtopic ({', '.join(title_subtopics) or 'marketing terms'})"
    elif any(kw in title_lower for kw in ["choice", "decision", "nudge", "preference", "willingness", "heuristic"]):
        title_pts = 12
        title_reason = "Title has general behavioral/decision phrasing"
    else:
        title_pts = 0
        title_reason = "Title lacks marketing keywords"

    # 5. Abstract context scoring (0 to 15 pts)
    abstract_lower = abstract.lower()
    abstract_pts = 0
    if any(kw in abstract_lower for kw in ["consumer", "shopper", "buyer", "customer", "customer choice", "purchase decision", "brand equity", "willingness to pay", "advertising campaign", "relationship marketing"]):
        abstract_pts = 15
        abstract_reason = "Abstract describes explicit consumer/marketing setting"
    elif any(kw in abstract_lower for kw in ["experiment", "participants", "choice condition", "behavioral"]):
        abstract_pts = 8
        abstract_reason = "Abstract describes general behavioral experiment"
    else:
        abstract_pts = 0
        abstract_reason = "Abstract lacks consumer context"

    # 6. Subtopic alignment bonus (0 to 10 pts)
    subtopic_pts = 0
    if len(matched_subtopics) >= 2:
        subtopic_pts = 10
    elif len(matched_subtopics) == 1:
        subtopic_pts = 5

    # Calculate raw sum and clamp between 0 and 100
    raw_total = journal_pts + topic_pts + title_pts + abstract_pts + subtopic_pts
    raw_clamped = max(0, min(100, raw_total))
    relevance_score = round(raw_clamped / 100.0, 2)

    # Determine status and review requirement
    current_status = record.get("status", "candidate")
    if current_status == "duplicate":
        # Keep duplicate status intact
        status = "duplicate"
        review_required = False
    elif relevance_score >= RELEVANCE_THRESHOLD_HIGH:
        # Clearly relevant
        status = "enriched" if current_status == "enriched" else "candidate"
        review_required = False
    elif relevance_score >= RELEVANCE_THRESHOLD_BORDERLINE:
        # Borderline -> requires human review
        status = "review_required"
        review_required = True
    else:
        # Irrelevant
        status = "irrelevant"
        review_required = False

    reason_parts = [
        f"Score {relevance_score:.2f} ({status.upper()}):",
        f"Journal: {journal_reason} [{journal_pts:+d}pts];",
        f"Topics: {topic_reason} [{topic_pts:+d}pts];",
        f"Title: {title_reason} [{title_pts:+d}pts];",
        f"Abstract: {abstract_reason} [{abstract_pts:+d}pts];",
        f"Subtopics matched: {matched_subtopics if matched_subtopics else 'None'} [{subtopic_pts:+d}pts].",
    ]
    relevance_reason = " ".join(reason_parts)

    record["relevanceScore"] = relevance_score
    record["relevanceReason"] = relevance_reason
    record["matchedSubtopics"] = matched_subtopics
    record["reviewRequired"] = review_required
    record["status"] = status

    return record


def is_eligible_for_ai_drafting(record: Dict[str, Any]) -> bool:
    """Safeguard: determine whether a record is verified and high-relevance for AI drafting.
    
    Rules:
      - Must NOT be irrelevant or review_required.
      - Must have reviewRequired == False.
      - Must meet high relevance threshold (>= 0.70).
      - Must be enriched.
    """
    if record.get("status") != "enriched":
        return False
    if record.get("reviewRequired") is True:
        return False
    score = record.get("relevanceScore", 0.0)
    return score >= RELEVANCE_THRESHOLD_HIGH
