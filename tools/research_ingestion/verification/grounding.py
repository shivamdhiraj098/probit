"""Stage 2: Dual-pass LLM grounding and anti-hallucination verification for Probit research pipeline.

Audits source consistency and grounding against source research records.
This check verifies that generated claims are fully supported by the cited study and
methodology; it does not claim to prove that research findings are universally true.
"""

from datetime import datetime, timezone
import json
import logging
import os
import re
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field

from tools.research_ingestion.config import load_env

logger = logging.getLogger("probit.verification.grounding")
load_env()


class GroundingVerificationResult(BaseModel):
    """Structured fact-checking output from the second-pass auditor."""
    isFullySupported: bool = Field(..., description="True if all claims are backed by source text")
    hallucinationDetected: bool = Field(..., description="True if invented statistics, numbers, or claims were found")
    unsupportedClaims: List[str] = Field(default_factory=list, description="Specific unsupported statements found")
    groundingScore: float = Field(..., ge=0.0, le=1.0, description="Normalized grounding fidelity score (0.0 to 1.0)")
    critique: str = Field(..., description="Detailed explanation from the auditor")
    verifiedProfessionalApplications: Dict[str, str] = Field(
        default_factory=dict,
        description="Grounded profession-specific applications verified by the auditor",
    )
    rejectedProfessionalApplications: Dict[str, str] = Field(
        default_factory=dict,
        description="Profession applications rejected due to ungrounded claims or hallucinated statistics",
    )
    verifierModel: str = Field(default="deterministic_auditor_v1", description="Name of LLM model or auditor engine")
    verifierVersion: str = Field(default="automated_verifier_v1", description="Version of verification auditor")
    verifiedAt: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat(), description="ISO UTC verification timestamp")



GROUNDING_SYSTEM_PROMPT = """You are an Adversarial Academic Fact-Checker and Research Auditor.
Your sole job is to audit source consistency and empirical grounding. You verify that concept drafts faithfully represent the provided research text, without hallucinations, invented statistics, exaggerated claims, or distorted conclusions. You are checking source consistency, NOT proving whether the underlying science is universally true.

Evaluation Rules:
1. Strict Empirical Grounding: Empirical claims, statistics, and findings ("summary" and "whatResearchFound") MUST be strictly supported by the provided source research text (abstract and metadata).
2. Check for Invented Numbers / Statistics: If the draft quotes a sample size, percentage, p-value, or quantitative metric that is NOT explicitly present in the source text, flag it immediately as an unsupported claim.
3. Check for Causal Overstatement: If the paper is observational or correlational, but the draft asserts definitive causality (e.g. "causes", "proves that X causes", "guarantees", "directly causes"), flag it immediately as an unsupported causal overstatement. Observational studies must use associative language ("linked to", "associated with", "observed among").
4. Distinction Between Findings and Practical Applications:
   - "whatResearchFound": Must contain ONLY direct empirical discoveries from the research.
   - "howYouMightApplyIt": Practical applications MAY be AI-derived managerial translations, strategic recommendations, or action implications, PROVIDED they are logical inferences clearly framed as recommendations/guidance (e.g., "Consider...", "Teams might...", "Test whether..."). They must NEVER be presented as direct empirical findings or claim that the study itself tested or proved those applications.
5. Profession-Specific Applications Grounding:
   - Evaluate each discipline entry in "professionalApplications" (e.g. "psychology", "medicine", "education", "product_design", "marketing", "business").
   - Applications must be disciplined, practical translations of the study's core behavioral principles to those professions.
   - If an application fabricates empirical findings, invents statistics or clinical trial data, or makes wild ungrounded claims, reject that entry.
   - Place approved entries into "verifiedProfessionalApplications" and rejected entries into "rejectedProfessionalApplications".
6. Limitations Grounding: Limitations should accurately reflect the study's stated methodology, boundary conditions, or obvious non-experimental constraints (e.g. noting that an observational study lacks controlled interventions).
7. Strict JSON Output: You must return ONLY a valid JSON object matching the requested schema."""


GROUNDING_PROMPT_TEMPLATE = """Auditing Task: Verify whether the empirical claims in the Concept Draft are strictly supported by the Source Academic Text, ensure practical applications are appropriate inferences rather than misrepresented as direct findings, and audit any optional profession-specific translations.

[SOURCE ACADEMIC TEXT]:
Title: {source_title}
Authors: {source_authors} ({source_year})
Journal: {source_journal}
Study Type: {source_study_type}
Abstract:
{source_abstract}

[GENERATED CONCEPT DRAFT TO AUDIT]:
Title: {draft_title}
Summary:
{draft_summary}

What Research Found (Empirical Findings):
{draft_findings}

Limitations:
{draft_limitations}

Practical Application (Managerial Inferences / Recommendations):
{draft_application}

Profession-Specific Applications (Translations):
{draft_prof_applications}

Evaluation Instructions:
- Check "Summary" and "What Research Found" against the source text: Any fabricated statistics, ungrounded empirical claims, or causal overstatements must be listed in "unsupportedClaims" and cause "isFullySupported": false.
- Check "Practical Application": Ensure applications are framed as recommendations/translations, NOT claimed as direct experimental findings of the paper.
- Check "Profession-Specific Applications": Audit each discipline translation. Grounded translations should be preserved in "verifiedProfessionalApplications". Any entries containing fabricated metrics, ungrounded clinical claims, or causal overstatements must be rejected in "rejectedProfessionalApplications".
- Check "Limitations": Ensure limitations correctly represent the methodology and scope.

Output a single valid JSON object:
{{
  "isFullySupported": true | false,
  "hallucinationDetected": true | false,
  "unsupportedClaims": [
    "Quote any empirical claim or statistic from the draft that is not supported by the source text, or any application falsely presented as an empirical finding"
  ],
  "groundingScore": 0.98, // Float 0.0 to 1.0; subtract heavily for any invented statistic, unsupported empirical claim, or application misrepresented as finding
  "critique": "Concise summary of findings and evidence adherence.",
  "verifiedProfessionalApplications": {{
    "discipline": "Grounded practical translation"
  }},
  "rejectedProfessionalApplications": {{
    "discipline": "Reason application was rejected"
  }}
}}"""


def extract_numbers(text: str) -> List[str]:
    """Extract numeric tokens (integers, floats, percentages) from text."""
    return re.findall(r"\b\d+(?:[.,]\d+)?%?\b", text)


def deterministic_grounding_check(
    draft: Dict[str, Any],
    source_record: Dict[str, Any],
) -> GroundingVerificationResult:
    """Fallback deterministic heuristic check for numbers and unsupported claims."""
    source_text = " ".join([
        source_record.get("title") or "",
        source_record.get("abstract") or "",
        source_record.get("tldr") or "",
    ]).lower()

    draft_summary = draft.get("summary") or ""
    draft_findings = " ".join(draft.get("whatResearchFound") or [])
    combined_draft_text = f"{draft_summary} {draft_findings}"

    unsupported: List[str] = []

    # 1. Number verification: Any specific percentage or number in draft must exist in source
    draft_numbers = extract_numbers(combined_draft_text)
    source_numbers = set(extract_numbers(source_text))

    for num in draft_numbers:
        # Ignore common non-statistical numbers like year or 1-5 dimensions
        if num in ["1", "2", "3", "4", "5", "10", str(source_record.get("publicationYear"))]:
            continue
        if num not in source_numbers:
            unsupported.append(f"Unverified number or statistic '{num}' not found in source text.")

    # 2. Causal overstatement check on observational / non-experimental research
    source_study_type = (source_record.get("studyType") or "observational").lower()
    if source_study_type in ["observational", "conceptual", "correlational"]:
        causal_triggers = [
            "directly causes",
            "proves that",
            "is proven to cause",
            "guarantees that",
            "definitively causes",
            "proves causality",
            "establishes a causal link",
        ]
        lower_draft = combined_draft_text.lower()
        for trigger in causal_triggers:
            if trigger in lower_draft:
                unsupported.append(
                    f"Causal overstatement detected in observational study: '{trigger}'. "
                    f"Observational research must use measured associative language (e.g. 'associated with', 'linked to')."
                )

    # 3. Check for empty or trivial findings
    if not draft.get("whatResearchFound"):
        unsupported.append("Draft has no empirical research findings.")

    # 4. Audit profession-specific applications individually
    raw_prof_apps = draft.get("professionalApplications") or {}
    verified_prof_apps: Dict[str, str] = {}
    rejected_prof_apps: Dict[str, str] = {}

    for prof_key, prof_text in raw_prof_apps.items():
        text_str = str(prof_text).strip()
        prof_unsupported_reasons = []

        if len(text_str) < 10:
            prof_unsupported_reasons.append("Application text too short (< 10 chars).")

        app_numbers = extract_numbers(text_str)
        for num in app_numbers:
            if num in ["1", "2", "3", "4", "5", "10", str(source_record.get("publicationYear"))]:
                continue
            if num not in source_numbers:
                prof_unsupported_reasons.append(
                    f"Unverified number or statistic '{num}' not found in source text."
                )

        if source_study_type in ["observational", "conceptual", "correlational"]:
            lower_app = text_str.lower()
            for trigger in causal_triggers:
                if trigger in lower_app:
                    prof_unsupported_reasons.append(
                        f"Causal overstatement '{trigger}' in observational study."
                    )

        if prof_unsupported_reasons:
            rejected_prof_apps[prof_key] = f"{text_str} (Rejected: {'; '.join(prof_unsupported_reasons)})"
        else:
            verified_prof_apps[prof_key] = text_str

    hallucination_detected = len(unsupported) > 0
    is_supported = len(unsupported) == 0
    score = 1.0 - (len(unsupported) * 0.25)
    score = max(0.0, min(1.0, score))

    critique = (
        f"Deterministic check: All statistics and core claims grounded in source text. "
        f"Verified {len(verified_prof_apps)} profession application(s); rejected {len(rejected_prof_apps)}."
        if is_supported
        else f"Deterministic check failed: Found {len(unsupported)} unverified claim(s)."
    )

    return GroundingVerificationResult(
        isFullySupported=is_supported,
        hallucinationDetected=hallucination_detected,
        unsupportedClaims=unsupported,
        groundingScore=score,
        critique=critique,
        verifiedProfessionalApplications=verified_prof_apps,
        rejectedProfessionalApplications=rejected_prof_apps,
    )


class GroundingVerifier:
    """Second-pass AI auditor verifying that concept drafts contain zero hallucinations."""

    def __init__(self, api_key: Optional[str] = None, model: str = "gemini-4-hydrogen"):
        if api_key is not None:
            self.api_key = api_key
        else:
            self.api_key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY") or ""
        self.model_name = model
        self._client = None
        if self.api_key:
            try:
                from google import genai
                self._client = genai.Client(api_key=self.api_key)
            except Exception as exc:
                logger.warning(f"google-genai SDK init error: {exc}. Will use REST API fallback.")
                self._client = None

    def _generate_content(self, prompt: str, system_instruction: str) -> str:
        """Call Gemini via google.genai client or REST API with resilient fallback models and backoff."""
        import time
        models_to_try = list(dict.fromkeys([self.model_name, "gemini-4-hydrogen", "gemini-3.6-flash", "gemini-3.5-flash-lite"]))
        last_exception = None

        for attempt, model_id in enumerate(models_to_try, start=1):
            try:
                if self._client:
                    from google.genai import types
                    response = self._client.models.generate_content(
                        model=model_id,
                        contents=prompt,
                        config=types.GenerateContentConfig(
                            system_instruction=system_instruction,
                            response_mime_type="application/json",
                            temperature=0.1,
                        ),
                    )
                    return response.text
                else:
                    import requests
                    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_id}:generateContent?key={self.api_key}"
                    payload = {
                        "system_instruction": {"parts": [{"text": system_instruction}]},
                        "contents": [{"parts": [{"text": prompt}]}],
                        "generationConfig": {
                            "response_mime_type": "application/json",
                            "temperature": 0.1,
                        },
                    }
                    resp = requests.post(url, json=payload, timeout=30)
                    if resp.status_code != 200:
                        raise RuntimeError(f"Gemini REST API error {resp.status_code}: {resp.text[:300]}")
                    data = resp.json()
                    return data["candidates"][0]["content"]["parts"][0]["text"]
            except Exception as exc:
                last_exception = exc
                logger.warning(f"Grounding verifier model '{model_id}' (attempt {attempt}) failed: {exc}")
                time.sleep(2 * attempt)

        raise RuntimeError(f"Gemini grounding audit failed across models: {last_exception}") from last_exception

    def verify(
        self,
        draft: Dict[str, Any],
        source_record: Dict[str, Any],
        force_deterministic: bool = False,
    ) -> GroundingVerificationResult:
        """Execute the second-pass grounding verification.
        
        Safeguards:
        - In live mode (force_deterministic=False), NEVER use mock AI responses.
        - Fails closed (isFullySupported=False, groundingScore=0.0) if Gemini times out,
          errors, returns unparseable JSON, or produces an uncertain/incomplete payload.
        """
        if force_deterministic:
            return deterministic_grounding_check(draft, source_record)

        # In live mode, forbid mock or fallback when credentials missing
        if not self.api_key:
            logger.error("Live grounding verification requested but GEMINI_API_KEY is not configured. Failing closed.")
            return GroundingVerificationResult(
                isFullySupported=False,
                hallucinationDetected=False,
                unsupportedClaims=["Missing GEMINI_API_KEY in live mode. Cannot verify grounding."],
                groundingScore=0.0,
                critique="Live AI verifier credentials missing; failed closed.",
                verifierModel="none",
                verifierVersion="automated_verifier_v1",
            )

        # Live LLM Verification via Gemini API
        try:
            source_authors = ", ".join(source_record.get("authors") or []) or "Unknown"
            source_year = source_record.get("publicationYear") or "Unknown"

            findings_list = draft.get("whatResearchFound") or []
            findings_str = "\n".join([f"- {f}" for f in findings_list])

            limits_list = draft.get("limitations") or []
            limits_str = "\n".join([f"- {l}" for l in limits_list])

            apps_list = draft.get("howYouMightApplyIt") or []
            apps_str = "\n".join([f"- {a}" for a in apps_list])

            prof_apps = draft.get("professionalApplications") or {}
            prof_apps_str = "\n".join([f"- {k}: {v}" for k, v in prof_apps.items()]) if prof_apps else "None provided"

            prompt = GROUNDING_PROMPT_TEMPLATE.format(
                source_title=source_record.get("title", ""),
                source_authors=source_authors,
                source_year=source_year,
                source_journal=source_record.get("journal", ""),
                source_study_type=source_record.get("studyType", "observational"),
                source_abstract=source_record.get("abstract") or source_record.get("tldr") or "No abstract",
                draft_title=draft.get("title", ""),
                draft_summary=draft.get("summary", ""),
                draft_findings=findings_str,
                draft_limitations=limits_str,
                draft_application=apps_str,
                draft_prof_applications=prof_apps_str,
            )

            raw_text = self._generate_content(prompt=prompt, system_instruction=GROUNDING_SYSTEM_PROMPT)
            raw_text = raw_text.strip()
            # Clean possible markdown wrapping
            if raw_text.startswith("```json"):
                raw_text = raw_text[7:]
            if raw_text.startswith("```"):
                raw_text = raw_text[3:]
            if raw_text.endswith("```"):
                raw_text = raw_text[:-3]

            parsed = json.loads(raw_text.strip())

            # Fail closed on invalid structure, missing fields, or uncertain results
            if not isinstance(parsed, dict) or "isFullySupported" not in parsed or "groundingScore" not in parsed:
                logger.error("Live Gemini verifier returned incomplete or uncertain JSON payload. Failing closed.")
                return GroundingVerificationResult(
                    isFullySupported=False,
                    hallucinationDetected=False,
                    unsupportedClaims=["Live Gemini verifier returned incomplete or uncertain payload."],
                    groundingScore=0.0,
                    critique="Live verifier payload incomplete/uncertain; failed closed.",
                    verifierModel=self.model_name,
                    verifierVersion="automated_verifier_v1",
                )

            # Reconcile profession applications with deterministic safety audit
            det_res = deterministic_grounding_check(draft, source_record)
            if "verifiedProfessionalApplications" not in parsed or not parsed["verifiedProfessionalApplications"]:
                parsed["verifiedProfessionalApplications"] = det_res.verifiedProfessionalApplications
                parsed["rejectedProfessionalApplications"] = det_res.rejectedProfessionalApplications
            else:
                safe_verified = {}
                rejected_extra = dict(parsed.get("rejectedProfessionalApplications") or {})
                for k, v in parsed["verifiedProfessionalApplications"].items():
                    if k in det_res.verifiedProfessionalApplications:
                        safe_verified[k] = v
                    else:
                        rejected_extra[k] = det_res.rejectedProfessionalApplications.get(k, "Rejected by deterministic grounding safety check.")
                parsed["verifiedProfessionalApplications"] = safe_verified
                parsed["rejectedProfessionalApplications"] = rejected_extra

            # Attach model and version
            parsed.setdefault("verifierModel", self.model_name)
            parsed.setdefault("verifierVersion", "automated_verifier_v1")
            return GroundingVerificationResult(**parsed)

        except Exception as exc:
            logger.error(
                f"Live AI grounding audit failed, timed out, or returned unparseable JSON: {exc}. "
                "Failing closed (no mock fallback in live mode)."
            )
            return GroundingVerificationResult(
                isFullySupported=False,
                hallucinationDetected=False,
                unsupportedClaims=[f"Live AI grounding audit failed closed: {exc}"],
                groundingScore=0.0,
                critique=f"Live AI verifier error; failed closed: {exc}",
                verifierModel=self.model_name,
                verifierVersion="automated_verifier_v1",
            )



def verify_draft_grounding(
    draft: Dict[str, Any],
    source_record: Dict[str, Any],
    verifier: Optional[GroundingVerifier] = None,
    force_deterministic: bool = False,
) -> GroundingVerificationResult:
    """Convenience helper for grounding verification."""
    v = verifier or GroundingVerifier()
    return v.verify(draft, source_record, force_deterministic=force_deterministic)
