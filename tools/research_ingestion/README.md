# Probit Research Ingestion & Editorial Publishing System

Automated academic research discovery, AI-assisted concept synthesis, and authenticated human editorial publishing for Probit.

---

## 1. System Architecture & Publishing Boundaries

```text
OpenAlex / Semantic Scholar / Crossref
                 ↓
     [Phase 1: Ingestion & Relevance Filter]
                 ↓
Firestore: research_records collection (relevanceScore >= 0.70)
                 ↓
     [Phase 2: AI Concept Drafting (Gemini Flash)]
                 ↓
Firestore: concept_drafts collection (ready_for_review / needs_review)
  └─► [STRICT QUARANTINE: AI NEVER PUBLISHES DIRECTLY TO LEARNERS]
                 ↓
     [Phase 3: Editorial CLI (Authenticated Human Gatekeeper)]
                 ↓ (Verified approval by authenticated editor)
Firestore: concepts collection (Learner-facing daily lessons)
  └─► 1 concept intentionally published via editorial workflow
```

> **Strict Publishing Safeguard**: The AI draft generation pipeline is strictly quarantined to `concept_drafts`. AI never publishes automatically to the learner-facing `concepts` collection. Publication requires explicit human approval via the authenticated editorial CLI (`editorial_cli.py`), which records full audit provenance (`approvedBy`, `approvedAt`, `sourceDraftId`, `sourceRecordIds`). Exactly one concept was intentionally published through this authenticated human editorial workflow.

---

## 2. Setup Instructions

1. **Install Dependencies**:
   - **Production / CI Pipeline** (Minimal dependencies):
     ```powershell
     python -m pip install -r tools/research_ingestion/requirements.txt
     ```
   - **Development & Linting** (Includes PyYAML):
     ```powershell
     python -m pip install -r tools/research_ingestion/requirements-dev.txt
     ```

2. **Configure Environment Variables**:
   Copy `.env.example` to `.env`:
   ```powershell
   Copy-Item tools/research_ingestion/.env.example tools/research_ingestion/.env
   ```
   Configure the following in `tools/research_ingestion/.env`:
   - `GEMINI_API_KEY`: API key for Gemini models.
   - `POLITE_EMAIL`: Contact email for OpenAlex and Crossref polite API pools.
   - `PROBIT_EDITOR_IDENTITY`: (Optional) Designated editor email. If omitted, defaults to the authenticated Firebase CLI account (`user.email`).
   - `SEMANTIC_SCHOLAR_API_KEY`: (Optional) Higher rate limit key.

3. **Verify Status & Credentials**:
   ```powershell
   python -m tools.research_ingestion.editorial_cli --status
   ```

---

## 3. CLI Operational Workflows

### Phase 1: Research Ingestion
Discover and ingest marketing literature into `research_records`:
```powershell
python -m tools.research_ingestion.ingest --query "pricing consumer decision" --limit 3
```

### Phase 2: AI Concept Drafting
Synthesize eligible research records (`relevanceScore >= 0.70`) into drafts in `concept_drafts`:
```powershell
python -m tools.research_ingestion.draft_cli --limit 2
```

### Phase 3: Editorial Review & Publishing (Human Gatekeeper)

* **List Pending Drafts**:
  ```powershell
  python -m tools.research_ingestion.editorial_cli --list
  ```

* **Inspect Draft Details (All 8 Facets)**:
  ```powershell
  python -m tools.research_ingestion.editorial_cli --show <draft_id>
  ```

* **Dry-Run Preview (Exact Firestore Document Payload)**:
  ```powershell
  python -m tools.research_ingestion.editorial_cli --preview <draft_id>
  ```

* **Approve and Publish to `concepts`**:
  ```powershell
  python -m tools.research_ingestion.editorial_cli --approve <draft_id>
  ```

* **Approve and Set as Today's Active Lesson**:
  ```powershell
  python -m tools.research_ingestion.editorial_cli --approve <draft_id> --set-today
  ```

* **Reject with Documented Audit Reason**:
  ```powershell
  python -m tools.research_ingestion.editorial_cli --reject <draft_id> --reason "Methodology requires randomized experimental replication."
  ```

---

## 4. Automated Test Suite

Run the complete 32-test automated validation suite:
```powershell
python -m unittest discover tools/research_ingestion/tests
```

