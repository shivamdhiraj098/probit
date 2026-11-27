"""Storage and idempotent record persistence for Probit Phase 1."""

from datetime import datetime, timezone
import logging
from typing import Any, Dict, List, Optional

from tools.research_ingestion.config import get_db, is_firestore_ready
from tools.research_ingestion.dedup import generate_stable_id

logger = logging.getLogger("probit.ingestion.storage")


class IngestionStorage:
    """Manages idempotent record persistence in Firestore or local mock storage."""

    def __init__(self, dry_run: bool = False):
        self.dry_run = dry_run
        self.local_cache: Dict[str, Dict[str, Any]] = {}
        self.drafts_cache: Dict[str, Dict[str, Any]] = {}
        self.published_concepts_cache: Dict[str, Dict[str, Any]] = {}
        self.app_config_cache: Dict[str, Dict[str, Any]] = {}
        
        if dry_run:
            self.db = None
            logger.info("IngestionStorage initialized in explicit DRY-RUN mode (using local mock cache).")
        else:
            self.db = get_db()
            if self.db is None:
                raise RuntimeError(
                    "CRITICAL: Firebase credentials not found for live ingestion.\n"
                    "Live mode requires valid credentials. Either:\n"
                    "  1. Authenticate with the Firebase CLI: 'firebase login'\n"
                    "  2. Or provide a Service Account JSON in tools/research_ingestion/.env\n"
                    "To test without writing to Firestore, use the '--dry-run' flag."
                )
            logger.info("IngestionStorage initialized in LIVE mode (connected to Cloud Firestore).")

    def fetch_existing_records(self, limit: int = 200) -> List[Dict[str, Any]]:
        """Retrieve existing research records to check for duplicates and update."""
        if self.dry_run:
            return list(self.local_cache.values())

        try:
            records: List[Dict[str, Any]] = []
            docs = self.db.collection("research_records").limit(limit).stream()
            for doc in docs:
                data = doc.to_dict()
                data["id"] = doc.id
                records.append(data)
            logger.info(f"Loaded {len(records)} existing research records from Firestore.")
            return records
        except Exception as exc:
            logger.error(f"Live Firestore read error: {exc}")
            raise RuntimeError(f"Failed to read 'research_records' from Firestore in live mode: {exc}") from exc

    def fetch_record(self, record_id: str) -> Optional[Dict[str, Any]]:
        """Fetch a specific research record by ID from research_records."""
        if self.dry_run:
            return self.local_cache.get(record_id)

        try:
            doc = self.db.collection("research_records").document(record_id).get()
            if doc.exists:
                data = doc.to_dict()
                data["id"] = doc.id
                return data
            return None
        except Exception as exc:
            logger.error(f"Failed to read record '{record_id}': {exc}")
            raise RuntimeError(f"Failed to read record '{record_id}' from Firestore: {exc}") from exc

    def save_record(self, record: Dict[str, Any]) -> str:
        """Idempotently save or update a research record in Firestore or local cache."""
        doi = record.get("doi")
        openalex_id = record.get("openAlexId")
        title = record.get("title")

        doc_id = generate_stable_id(doi, openalex_id, title)
        record["documentId"] = doc_id
        record["id"] = doc_id

        now = datetime.now(timezone.utc)
        record["lastCheckedAt"] = now
        if not record.get("discoveredAt"):
            record["discoveredAt"] = now

        # Enforce Phase 1 allowed statuses
        valid_statuses = {"candidate", "duplicate", "irrelevant", "review_required", "enriched", "archived"}
        if record.get("status") not in valid_statuses:
            record["status"] = "candidate"

        if self.dry_run:
            logger.info(f"[Dry-Run Cache] Saved record '{doc_id}' with status '{record.get('status')}'")
            self.local_cache[doc_id] = record
            return doc_id

        try:
            doc_ref = self.db.collection("research_records").document(doc_id)
            doc_ref.set(record, merge=True)
            logger.info(f"Successfully persisted record '{doc_id}' to Firestore collection 'research_records' (merge=True)")
            return doc_id
        except Exception as exc:
            logger.error(f"Failed to write record '{doc_id}' to Firestore in live mode: {exc}")
            raise RuntimeError(f"Failed to persist record '{doc_id}' to Firestore: {exc}") from exc

    def fetch_existing_drafts(self, limit: int = 200) -> List[Dict[str, Any]]:
        """Retrieve existing concept drafts from concept_drafts collection."""
        if self.dry_run:
            return list(self.drafts_cache.values())

        try:
            drafts: List[Dict[str, Any]] = []
            docs = self.db.collection("concept_drafts").limit(limit).stream()
            for doc in docs:
                data = doc.to_dict()
                data["id"] = doc.id
                drafts.append(data)
            logger.info(f"Loaded {len(drafts)} existing concept drafts from Firestore.")
            return drafts
        except Exception as exc:
            logger.error(f"Failed to read 'concept_drafts' from Firestore: {exc}")
            raise RuntimeError(f"Failed to read 'concept_drafts' from Firestore: {exc}") from exc

    def save_draft(self, draft: Dict[str, Any]) -> str:
        """Idempotently save a concept draft to concept_drafts collection (NEVER concepts)."""
        doc_id = draft.get("id") or draft.get("documentId")
        if not doc_id:
            raise ValueError("Draft must have an 'id' or 'documentId' specified.")

        draft["id"] = doc_id
        draft["documentId"] = doc_id

        now = datetime.now(timezone.utc)
        draft["updatedAt"] = now
        if not draft.get("createdAt"):
            draft["createdAt"] = now

        if self.dry_run:
            logger.info(f"[Dry-Run Cache] Saved draft '{doc_id}' to concept_drafts cache")
            self.drafts_cache[doc_id] = draft
            return doc_id

        try:
            # Strictly save to concept_drafts, NEVER concepts
            doc_ref = self.db.collection("concept_drafts").document(doc_id)
            doc_ref.set(draft, merge=True)
            logger.info(f"Successfully persisted draft '{doc_id}' to Firestore collection 'concept_drafts' (merge=True)")
            return doc_id
        except Exception as exc:
            logger.error(f"Failed to write draft '{doc_id}' to Firestore: {exc}")
            raise RuntimeError(f"Failed to persist draft '{doc_id}' to Firestore: {exc}") from exc

    def update_record_draft_ref(self, record_id: str, draft_id: str):
        """Update a research record with a reference to its generated draft."""
        now = datetime.now(timezone.utc)
        if self.dry_run:
            if record_id in self.local_cache:
                self.local_cache[record_id]["draftId"] = draft_id
                self.local_cache[record_id]["draftGeneratedAt"] = now
            return

        try:
            doc_ref = self.db.collection("research_records").document(record_id)
            doc_ref.set({"draftId": draft_id, "draftGeneratedAt": now}, merge=True)
        except Exception as exc:
            logger.warning(f"Failed to update draft ref on record '{record_id}': {exc}")

    def fetch_draft(self, draft_id: str) -> Optional[Dict[str, Any]]:
        """Fetch a specific concept draft by ID."""
        if self.dry_run:
            return self.drafts_cache.get(draft_id)

        try:
            doc = self.db.collection("concept_drafts").document(draft_id).get()
            if doc.exists:
                data = doc.to_dict()
                data["id"] = doc.id
                return data
            return None
        except Exception as exc:
            logger.error(f"Failed to read draft '{draft_id}' from Firestore: {exc}")
            raise RuntimeError(f"Failed to read draft '{draft_id}' from Firestore: {exc}") from exc

    def update_draft(self, draft_id: str, updates: Dict[str, Any]):
        """Update fields on an existing concept draft (e.g. reviewStatus, approvedAt)."""
        now = datetime.now(timezone.utc)
        updates["updatedAt"] = now

        if self.dry_run:
            if draft_id in self.drafts_cache:
                self.drafts_cache[draft_id].update(updates)
            return

        try:
            doc_ref = self.db.collection("concept_drafts").document(draft_id)
            doc_ref.set(updates, merge=True)
            logger.info(f"Updated draft '{draft_id}' in Firestore: {list(updates.keys())}")
        except Exception as exc:
            logger.error(f"Failed to update draft '{draft_id}': {exc}")
            raise RuntimeError(f"Failed to update draft '{draft_id}': {exc}") from exc

    def save_published_concept(
        self,
        concept_data: Dict[str, Any],
        allow_overwrite: bool = False,
    ) -> str:
        """Save an approved lesson into the learner-facing 'concepts' collection.
        
        Safeguard: Existing published concepts are NOT rewritten automatically unless
        allow_overwrite=True is explicitly specified.
        """
        concept_id = concept_data.get("id")
        if not concept_id:
            raise ValueError("Concept must have a valid 'id' specified.")

        existing = self.fetch_published_concept(concept_id)
        if existing and not allow_overwrite:
            logger.info(
                f"Safeguard: Concept '{concept_id}' already exists in published concepts collection. "
                "Automatic rewrite skipped to preserve existing published concept intact."
            )
            return concept_id

        now = datetime.now(timezone.utc)
        concept_data["publishedAt"] = now

        if self.dry_run:
            logger.info(f"[Dry-Run Cache] Published concept '{concept_id}' to concepts cache")
            self.published_concepts_cache[concept_id] = concept_data
            return concept_id

        try:
            doc_ref = self.db.collection("concepts").document(concept_id)
            doc_ref.set(concept_data, merge=True)
            logger.info(f"Successfully published concept '{concept_id}' to 'concepts' collection (merge=True)")
            return concept_id
        except Exception as exc:
            logger.error(f"Failed to publish concept '{concept_id}': {exc}")
            raise RuntimeError(f"Failed to publish concept '{concept_id}' to Firestore: {exc}") from exc

    def fetch_published_concept(self, concept_id: str) -> Optional[Dict[str, Any]]:
        """Fetch an existing published concept from 'concepts' collection."""
        if self.dry_run:
            return self.published_concepts_cache.get(concept_id)

        try:
            doc = self.db.collection("concepts").document(concept_id).get()
            if doc.exists:
                data = doc.to_dict()
                data["id"] = doc.id
                return data
            return None
        except Exception as exc:
            logger.error(f"Failed to read concept '{concept_id}': {exc}")
            raise RuntimeError(f"Failed to read concept '{concept_id}' from Firestore: {exc}") from exc

    def fetch_all_published_concepts(self, limit: int = 100) -> List[Dict[str, Any]]:
        """Retrieve all published concepts from 'concepts' collection."""
        if self.dry_run:
            return list(self.published_concepts_cache.values())

        try:
            docs = self.db.collection("concepts").limit(limit).stream()
            results = []
            for doc in docs:
                data = doc.to_dict()
                data["id"] = doc.id
                results.append(data)
            return results
        except Exception as exc:
            logger.error(f"Failed to list published concepts: {exc}")
            raise RuntimeError(f"Failed to list published concepts: {exc}") from exc

    def set_today_concept(self, concept_id: str):
        """Set the active daily concept in app_config/today."""
        now = datetime.now(timezone.utc)
        payload = {
            "conceptId": concept_id,
            "updatedAt": now,
        }

        if self.dry_run:
            logger.info(f"[Dry-Run Cache] Set app_config/today conceptId = '{concept_id}'")
            self.app_config_cache["today"] = payload
            return

        try:
            doc_ref = self.db.collection("app_config").document("today")
            doc_ref.set(payload, merge=True)
            logger.info(f"Successfully set app_config/today to concept '{concept_id}'")
        except Exception as exc:
            logger.error(f"Failed to update app_config/today: {exc}")
            raise RuntimeError(f"Failed to set today's concept in app_config: {exc}") from exc

    def get_today_config(self) -> Dict[str, Any]:
        """Read the full configuration dictionary from app_config/today."""
        if self.dry_run:
            return dict(self.app_config_cache.get("today", {}))

        try:
            doc = self.db.collection("app_config").document("today").get()
            if doc.exists:
                return doc.to_dict() or {}
            return {}
        except Exception as exc:
            logger.error(f"Failed to read app_config/today config dict: {exc}")
            return {}

    def update_today_rotation(
        self,
        concept_id: str,
        rotation_date: str,
        selection_reason: str,
        recent_history: List[Dict[str, Any]],
    ) -> None:
        """Atomically update app_config/today with rotation metadata and history."""
        now = datetime.now(timezone.utc)
        payload = {
            "conceptId": concept_id,
            "rotationDate": rotation_date,
            "updatedAt": now,
            "selectionReason": selection_reason,
            "recentRotationHistory": recent_history,
        }

        if self.dry_run:
            logger.info(
                f"[Dry-Run Cache] Updated app_config/today rotation: "
                f"conceptId='{concept_id}', date='{rotation_date}'"
            )
            self.app_config_cache["today"] = payload
            return

        try:
            doc_ref = self.db.collection("app_config").document("today")
            doc_ref.set(payload, merge=True)
            logger.info(f"Successfully updated app_config/today to '{concept_id}' for date '{rotation_date}'")
        except Exception as exc:
            logger.error(f"Failed to write rotation to app_config/today: {exc}")
            raise RuntimeError(f"Failed to update app_config/today rotation: {exc}") from exc

    def get_today_concept_id(self) -> Optional[str]:
        """Read the currently configured conceptId from app_config/today."""
        if self.dry_run:
            return self.app_config_cache.get("today", {}).get("conceptId")

        try:
            doc = self.db.collection("app_config").document("today").get()
            if doc.exists:
                return doc.to_dict().get("conceptId")
            return None
        except Exception as exc:
            logger.error(f"Failed to read app_config/today: {exc}")
            return None

    def delete_concept(self, concept_id: str) -> bool:
        """Discard a used concept from the active 'concepts' collection."""
        if not concept_id:
            return False

        if self.dry_run:
            removed = self.published_concepts_cache.pop(concept_id, None) is not None
            logger.info(f"[Dry-Run Cache] Discarded concept '{concept_id}' (existed={removed})")
            return removed

        try:
            doc_ref = self.db.collection("concepts").document(concept_id)
            if doc_ref.get().exists:
                doc_ref.delete()
                logger.info(f"Discarded used concept '{concept_id}' from 'concepts' collection.")
                return True
            return False
        except Exception as exc:
            logger.error(f"Failed to discard concept '{concept_id}': {exc}")
            raise RuntimeError(f"Failed to discard concept '{concept_id}': {exc}") from exc

    def clear_concepts_pool(self, keep_ids: Optional[List[str]] = None) -> List[str]:
        """Clear stale/unused concepts from the active 'concepts' pool during weekly refresh."""
        keep_set = set(keep_ids or [])
        deleted_ids: List[str] = []

        if self.dry_run:
            for cid in list(self.published_concepts_cache.keys()):
                if cid not in keep_set:
                    del self.published_concepts_cache[cid]
                    deleted_ids.append(cid)
            logger.info(f"[Dry-Run Cache] Cleared {len(deleted_ids)} concept(s) from pool.")
            return deleted_ids

        try:
            docs = list(self.db.collection("concepts").stream())
            for doc in docs:
                if doc.id not in keep_set:
                    doc.reference.delete()
                    deleted_ids.append(doc.id)
            logger.info(f"Cleared {len(deleted_ids)} concept(s) from 'concepts' pool (kept={len(keep_set)}).")
            return deleted_ids
        except Exception as exc:
            logger.error(f"Failed to clear concepts pool: {exc}")
            raise RuntimeError(f"Failed to clear concepts pool: {exc}") from exc

    def record_used_paper(
        self,
        concept_id: str,
        doi: Optional[str] = None,
        title: Optional[str] = None,
    ) -> None:
        """Record a discarded paper's DOI/ID in app_config/used_papers to prevent re-ingestion."""
        now = datetime.now(timezone.utc).isoformat()
        norm_doi = doi.strip().lower() if doi and isinstance(doi, str) else ""

        if self.dry_run:
            used = self.app_config_cache.setdefault("used_papers", {"dois": [], "conceptIds": []})
            if norm_doi and norm_doi not in used["dois"]:
                used["dois"].append(norm_doi)
            if concept_id and concept_id not in used["conceptIds"]:
                used["conceptIds"].append(concept_id)
            return

        try:
            from google.cloud import firestore as gcloud_firestore

            doc_ref = self.db.collection("app_config").document("used_papers")
            updates: Dict[str, Any] = {"updatedAt": now}
            if norm_doi:
                updates["dois"] = gcloud_firestore.ArrayUnion([norm_doi])
            if concept_id:
                updates["conceptIds"] = gcloud_firestore.ArrayUnion([concept_id])
            doc_ref.set(updates, merge=True)
            logger.info(f"Recorded used paper '{concept_id}' (DOI: {norm_doi or 'N/A'}) in app_config/used_papers.")
        except Exception as exc:
            logger.warning(f"Could not record used paper '{concept_id}': {exc}")

    def fetch_used_dois(self) -> set:
        """Fetch normalized DOIs of all previously used/discarded papers."""
        if self.dry_run:
            used = self.app_config_cache.get("used_papers", {})
            return {d.strip().lower() for d in used.get("dois", []) if isinstance(d, str) and d.strip()}

        try:
            doc = self.db.collection("app_config").document("used_papers").get()
            if doc.exists:
                data = doc.to_dict() or {}
                return {d.strip().lower() for d in data.get("dois", []) if isinstance(d, str) and d.strip()}
            return set()
        except Exception as exc:
            logger.warning(f"Failed to read app_config/used_papers: {exc}")
            return set()



