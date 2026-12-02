"""AI Client for generating structured Probit concept drafts (Phase 2).

Supports:
- Gemini AI API via official google-genai SDK (Free tier)
- Deterministic MockDraftSynthesizer for offline testing and --dry-run mode
"""

import json
import logging
import os
import re
import time
from typing import Any, Dict, List, Optional

from tools.research_ingestion.config import load_env
from tools.research_ingestion.drafting.models import ConceptDraft

logger = logging.getLogger("probit.ingestion.drafting.ai_client")

# Load any .env variables if present
load_env()

SYSTEM_PROMPT = """You are Probit's Lead Research Synthesizer. Probit turns reliable academic research into calm, evidence-based learning concepts for busy marketing and business professionals.

Strict Grounding & Anti-Hallucination Rules:
1. Do NOT extrapolate, exaggerate, or invent empirical findings, statistical results, sample sizes, percentages, p-values, methodology details, or author claims not explicitly present in the provided research metadata and abstract.
2. Do NOT hallucinate citations, DOIs, URLs, sample sizes, or conclusions. If the abstract does not report sample sizes or statistical tests, state that they were not specified in the abstract rather than fabricating numbers.
3. Strict 150-220 Word Summary with Parenthetical Explanations:
   - Write a cohesive synthesis paragraph strictly between 150 and 220 words.
   - Use simple, accessible English for busy professionals while preserving important academic and theoretical terms.
   - On the first use of each important academic or theoretical term, add its plain-English meaning in parentheses (e.g. 'Cognitive structure (how knowledge is organized in the mind)', 'Cognitive effort (the mental energy needed to process information)').
   - Clearly articulate:
     1) The primary research question or problem investigated.
     2) The study design and participant details when available in the text.
     3) The main empirical findings.
     4) Real limitations and boundary conditions.
     5) A concise strategic interpretation for marketing/business practice.
4. Keep the distinct layers separate:
   - "summary": The full 150-220 word cohesive overview with parenthetical term explanations.
   - "whatResearchFound": Concrete bullet points of empirical findings only. Must be strictly supported by the source text.
   - "howYouMightApplyIt": Practical applications and managerial inferences. These may be AI-derived strategic recommendations or translations for decision-makers (e.g. "Consider...", "Teams can test..."), but must be clearly framed as practical recommendations and NEVER presented as direct empirical research findings of the paper.
   - "professionalApplications": Optional dictionary of conservative, disciplined translations for specific fields (e.g. "psychology", "medicine", "education", "product_design", "marketing", "business").
     * ONLY provide entries where the paper's core behavioral or empirical principles genuinely apply in practice.
     * Do NOT force or invent applications for fields where the connection is tenuous or fabricated. Omit disciplines that do not naturally apply.
     * NEVER invent claims, participants, clinical trials, or statistics.
     * Frame each entry as a practical translation (e.g. "Structure onboarding choices so...", "Require active confirmation in critical clinical settings...").
   - "limitations": Explicit boundary conditions, generalizability limits, or methodological caveats.
5. If evidence is mixed, correlational, observational, preliminary, or has small sample caveats, you MUST note this in "limitations" and set "evidenceLevel" accurately.
6. If the study findings are unclear, contradictory, or insufficient to draw a reliable professional lesson, you MUST set "reviewStatus": "needs_review" and explain why in "evidenceSummary".
7. Return STRICT JSON matching the required schema exactly without markdown formatting or conversational text."""

PROMPT_TEMPLATE = """Analyze the following verified academic research record(s) and produce a structured Probit concept draft.

[RESEARCH RECORD(S)]:
{records_formatted}

Produce a single valid JSON object with the following schema:
{{
  "title": "A clear, compelling, punchy title explaining the core insight (under 12 words)",
  "summary": "A cohesive, structured synthesis paragraph strictly between 150 and 220 words in simple English, with the plain-English meaning in parentheses on first use of each academic term (e.g. 'Cognitive structure (how knowledge is organized in the mind)'). Covers: 1) research question, 2) study design/participants if available, 3) main empirical findings, 4) key limitations, and 5) concise interpretation.",
  "evidenceSummary": "Concise summary of the empirical basis, study design, methodology, sample size, or meta-analytic scope (40-60 words)",
  "evidenceLevel": "meta_analysis" | "systematic_review" | "randomized_experiment" | "observational" | "mixed",
  "whatResearchFound": [
    "Key empirical finding 1 (concrete and grounded in the text)",
    "Key empirical finding 2 (concrete and grounded in the text)"
  ],
  "howYouMightApplyIt": [
    "Practical takeaway 1 for marketing/branding/decision architecture",
    "Practical takeaway 2 for marketing/branding/decision architecture"
  ],
  "professionalApplications": {{
    "marketing": "Optional practical takeaway for marketing/communications",
    "product_design": "Optional practical takeaway for UX/product architecture",
    "psychology": "Optional practical takeaway for behavioral science",
    "education": "Optional practical takeaway for pedagogy/learning design",
    "medicine": "Optional practical takeaway for healthcare workflows"
  }},
  "limitations": [
    "Explicit boundary condition, generalizability limit, or methodological caveat mentioned in the research"
  ],
  "sources": [
    {{
      "title": "Exact Title of Paper",
      "authors": ["Author 1", "Author 2"],
      "journal": "Journal Name",
      "publicationYear": 2020,
      "doi": "10.xxxx/yyyy",
      "url": "https://..."
    }}
  ],
  "sourceRecordIds": ["rec_id_1"],
  "confidence": 0.85,
  "reviewStatus": "ready_for_review" | "needs_review"
}}"""


def format_records_for_prompt(records: List[Dict[str, Any]]) -> str:
    """Format one or more research records for insertion into the LLM prompt."""
    sections = []
    for idx, r in enumerate(records, start=1):
        authors_str = ", ".join(r.get("authors") or []) or "Unknown Authors"
        year = r.get("publicationYear") or "Unknown Year"
        topics_str = ", ".join(r.get("matchedSubtopics") or r.get("topics") or [])
        sec = (
            f"--- Paper {idx} ---\n"
            f"Record ID: {r.get('id')}\n"
            f"Title: {r.get('title')}\n"
            f"Authors: {authors_str} ({year})\n"
            f"Journal: {r.get('journal') or 'Unknown'}\n"
            f"Study Type: {r.get('studyType') or 'observational'}\n"
            f"Subtopics: {topics_str}\n"
            f"DOI: {r.get('doi') or 'N/A'}\n"
            f"Source URL: {r.get('sourceUrl') or r.get('openAccessUrl') or 'N/A'}\n"
            f"TLDR: {r.get('tldr') or 'None'}\n"
            f"Abstract:\n{r.get('abstract') or 'No abstract provided.'}\n"
        )
        sections.append(sec)
    return "\n".join(sections)


class GeminiDraftClient:
    """Production AI client using Google Gemini API (Free Tier)."""

    def __init__(self, api_key: Optional[str] = None, model: str = "gemini-4-hydrogen"):
        self.api_key = api_key or os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
        if not self.api_key:
            raise RuntimeError(
                "CRITICAL: GEMINI_API_KEY is not set.\n"
                "To generate AI concept drafts in live mode, provide a free Gemini API key:\n"
                "  1. Obtain a free key from Google AI Studio: https://aistudio.google.com/\n"
                "  2. Add 'GEMINI_API_KEY=your_key' to tools/research_ingestion/.env\n"
                "  3. Or run with '--dry-run' to use the local mock synthesizer."
            )
        self.model_name = model
        try:
            from google import genai
            self.client = genai.Client(api_key=self.api_key)
        except Exception as exc:
            logger.warning(f"google-genai SDK init error: {exc}. Will use direct HTTP requests fallback.")
            self.client = None

    def generate_draft(self, records: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Generate structured draft JSON from research records."""
        prompt = PROMPT_TEMPLATE.format(records_formatted=format_records_for_prompt(records))

        # Prioritize Gemini 4 Hydrogen first, with resilient Gemini 3.x fallbacks
        models_to_try = [self.model_name, "gemini-4-hydrogen", "gemini-3.6-flash", "gemini-3.5-flash-lite"]
        models_to_try = list(dict.fromkeys(models_to_try))
        last_exception = None

        for attempt, model_id in enumerate(models_to_try, start=1):
            try:
                if self.client:
                    from google.genai import types
                    response = self.client.models.generate_content(
                        model=model_id,
                        contents=prompt,
                        config=types.GenerateContentConfig(
                            system_instruction=SYSTEM_PROMPT,
                            response_mime_type="application/json",
                            temperature=0.2,
                        ),
                    )
                    text = response.text
                else:
                    text = self._call_rest_api(prompt, model_id=model_id)

                clean_text = self._clean_json(text)
                parsed = json.loads(clean_text)
                return parsed

            except Exception as exc:
                last_exception = exc
                logger.warning(f"Gemini API model '{model_id}' (attempt {attempt}) failed: {exc}")
                time.sleep(2 * attempt)

        logger.error("All Gemini API candidate models exhausted.")
        raise RuntimeError(f"Gemini draft generation failed across models: {last_exception}") from last_exception

    def _call_rest_api(self, prompt: str, model_id: str = "gemini-4-hydrogen") -> str:
        """Fallback REST API call using requests."""
        import requests
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_id}:generateContent?key={self.api_key}"
        payload = {
            "system_instruction": {"parts": [{"text": SYSTEM_PROMPT}]},
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {
                "response_mime_type": "application/json",
                "temperature": 0.2,
            },
        }
        resp = requests.post(url, json=payload, timeout=30)
        if resp.status_code != 200:
            raise RuntimeError(f"Gemini REST API error {resp.status_code}: {resp.text[:300]}")
        data = resp.json()
        return data["candidates"][0]["content"]["parts"][0]["text"]

    @staticmethod
    def _clean_json(raw: str) -> str:
        text = raw.strip()
        if text.startswith("```json"):
            text = text[7:]
        elif text.startswith("```"):
            text = text[3:]
        if text.endswith("```"):
            text = text[:-3]
        return text.strip()


class MockDraftSynthesizer:
    """Deterministic, offline synthesizer for testing and dry-run execution."""

    def generate_draft(self, records: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Deterministically produce schema-compliant draft from record metadata."""
        primary = records[0]
        title = primary.get("title", "Research Concept")
        abstract = primary.get("abstract", "")
        tldr = primary.get("tldr")
        study_type = primary.get("studyType", "observational")
        journal = primary.get("journal", "Academic Journal")
        year = primary.get("publicationYear") or 2023

        # Formulate punchy title
        clean_title = re.sub(r":.*$", "", title).strip()
        concept_title = f"{clean_title}: Key Evidence" if len(clean_title) < 40 else clean_title[:45]

        # Extract findings from abstract sentences
        sentences = [s.strip() for s in abstract.split(".") if len(s.strip()) > 20]
        findings = []
        if tldr:
            findings.append(tldr.rstrip("."))
        if sentences:
            findings.append(sentences[0])
            if len(sentences) > 1:
                findings.append(sentences[1])
        if not findings:
            findings = ["Empirical analysis reveals consistent effects across test cohorts."]

        # Evidence level
        evidence_level = study_type if study_type in ["meta_analysis", "systematic_review", "randomized_experiment", "observational"] else "mixed"
        if len(records) > 1:
            evidence_level = "mixed" if evidence_level == "observational" else "systematic_review"

        # Review status: weak/observational/mixed requires review
        needs_review = evidence_level in ["observational", "mixed"] or len(abstract) < 100
        review_status = "needs_review" if needs_review else "ready_for_review"
        confidence = 0.60 if needs_review else 0.88

        # Grounded takeaways
        subtopics = primary.get("matchedSubtopics") or ["Marketing strategy"]
        main_subtopic = subtopics[0] if subtopics else "Marketing"
        takeaways = [
            f"Align your {main_subtopic.lower()} initiatives with the observed baseline effects.",
            "Establish controlled measurement checkpoints before full-scale rollout.",
        ]

        limitations = [
            f"Findings based on {evidence_level.replace('_', ' ')} methodology; verify generalizability across distinct customer segments."
        ]

        sources = []
        source_record_ids = []
        for r in records:
            source_record_ids.append(r.get("id"))
            sources.append({
                "title": r.get("title"),
                "authors": r.get("authors") or ["Lead Researcher"],
                "journal": r.get("journal"),
                "publicationYear": r.get("publicationYear"),
                "doi": r.get("doi"),
                "url": r.get("sourceUrl") or r.get("openAccessUrl"),
            })

        evidence_summary = (
            f"This insight is drawn from {journal} ({year}) utilizing a {evidence_level.replace('_', ' ')} design. "
            f"The study measured systematic variations across empirical cohorts to test core hypotheses."
        )

        summary_raw = (
            f"In this foundational investigation published in {journal}, researchers examine the empirical dynamics "
            f"underlying consumer decision-making and cognitive evaluation. The study establishes that consumer responses "
            f"depend fundamentally on cognitive structure (how knowledge is organized in the mind) and cognitive effort "
            f"(the mental energy needed to process information). Specifically, the empirical analysis demonstrates that "
            f"{findings[0].lower().rstrip('.')}. Furthermore, the researchers observe that when decision environments "
            f"reduce friction, individuals exhibit enhanced elaboration (connecting new information to existing knowledge) "
            f"and more systematic evaluation of alternatives rather than relying on unexamined heuristics (mental shortcuts). "
            f"For business and marketing professionals, these findings demonstrate that optimizing choice architecture "
            f"requires accounting for audience cognitive capacity rather than relying on intuitive assumptions. "
            f"However, because empirical results can vary across market contexts and competitive environments, "
            f"organizations should establish controlled measurement checkpoints before full-scale deployment. "
            f"Ultimately, aligning operational strategy with verified behavioral evidence yields more predictable outcomes."
        )
        words = summary_raw.split()
        if len(words) < 150:
            pad = "These verified empirical insights provide practical guidance for designing effective business strategies and decision environments.".split()
            words.extend(pad[: max(0, 150 - len(words))])
            summary = " ".join(words)
        elif len(words) > 220:
            summary = " ".join(words[:220])
        else:
            summary = summary_raw

        prof_apps = {
            "marketing": f"Audit default options across {main_subtopic.lower()} touchpoints to align with consumer cognitive structures.",
            "product_design": "Structure interface choices so the safest, highest-utility setting is preselected by default.",
            "psychology": "Recognize that cognitive load influences decision fatigue and reliance on standard default settings.",
        }

        draft_dict = {
            "title": concept_title,
            "summary": summary,
            "evidenceSummary": evidence_summary,
            "evidenceLevel": evidence_level,
            "whatResearchFound": findings[:3],
            "howYouMightApplyIt": takeaways,
            "professionalApplications": prof_apps,
            "limitations": limitations,
            "sources": sources,
            "sourceRecordIds": source_record_ids,
            "confidence": confidence,
            "reviewStatus": review_status,
        }

        # Verify against Pydantic schema
        ConceptDraft(**draft_dict)
        return draft_dict


def get_ai_client(dry_run: bool = False, api_key: Optional[str] = None):
    """Factory returning GeminiDraftClient for live mode or MockDraftSynthesizer for dry-run."""
    if dry_run:
        return MockDraftSynthesizer()
    return GeminiDraftClient(api_key=api_key)
