"""Configuration and Firebase Admin setup for Probit research ingestion."""

import logging
import os
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv
import firebase_admin
from firebase_admin import credentials, firestore

# Base paths
TOOL_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = TOOL_DIR.parent.parent

def load_env():
    """Load environment variables from tool and project roots."""
    load_dotenv(TOOL_DIR / ".env")
    load_dotenv(PROJECT_ROOT / ".env")

# Load environment variables on module import
load_env()

FIREBASE_PROJECT_ID = os.getenv("FIREBASE_PROJECT_ID", "probit-488c7")
FIREBASE_SERVICE_ACCOUNT_KEY = os.getenv("FIREBASE_SERVICE_ACCOUNT_KEY", "./serviceAccountKey.json")
POLITE_EMAIL = os.getenv("POLITE_EMAIL", "editor@probit.app")
SEMANTIC_SCHOLAR_API_KEY = os.getenv("SEMANTIC_SCHOLAR_API_KEY")

# Configure structured logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger("probit.ingestion")

_db_instance = None


def get_service_account_path() -> Optional[Path]:
    """Resolve service account JSON path if present."""
    raw_key_path = os.getenv("FIREBASE_SERVICE_ACCOUNT_KEY") or FIREBASE_SERVICE_ACCOUNT_KEY
    candidate = Path(raw_key_path)
    if candidate.is_file():
        return candidate

    cand_tool = TOOL_DIR / raw_key_path
    if cand_tool.is_file():
        return cand_tool

    cand_root = PROJECT_ROOT / raw_key_path
    if cand_root.is_file():
        return cand_root

    default_key = TOOL_DIR / "serviceAccountKey.json"
    if default_key.is_file():
        return default_key

    return None


def get_firebase_cli_credentials():
    """Attempt to load user credentials from Firebase CLI configstore."""
    cli_config = Path.home() / ".config" / "configstore" / "firebase-tools.json"
    if not cli_config.is_file():
        return None

    try:
        import json
        import time
        import subprocess
        from google.oauth2.credentials import Credentials

        with open(cli_config, "r", encoding="utf-8") as f:
            data = json.load(f)

        tokens = data.get("tokens", {})
        expires_at = tokens.get("expires_at", 0)
        # If token is expired or expiring within 60s, auto-refresh via Firebase CLI
        if expires_at and expires_at <= (time.time() + 60) * 1000:
            try:
                import shutil
                fb_bin = shutil.which("firebase") or "firebase.cmd"
                subprocess.run(f'"{fb_bin}" projects:list', capture_output=True, timeout=20, shell=True)
                with open(cli_config, "r", encoding="utf-8") as f:
                    data = json.load(f)
                tokens = data.get("tokens", {})
            except Exception as e:
                logger.debug(f"Firebase CLI token auto-refresh failed: {e}")

        token = tokens.get("access_token")
        refresh_token = tokens.get("refresh_token")
        if not token and not refresh_token:
            return None

        return Credentials(
            token=token,
            refresh_token=refresh_token,
            token_uri="https://oauth2.googleapis.com/token",
            client_id="563584335869-fgrhgmd47bqnekij5i8b5pr03ho85qd6.apps.googleusercontent.com",
        )
    except Exception as exc:
        logger.debug(f"Unable to load Firebase CLI credentials: {exc}")
        return None


def get_credential_source() -> Optional[str]:
    """Return a descriptive label of the active credential source, or None."""
    key_path = get_service_account_path()
    if key_path:
        return f"Service Account Key ({key_path})"
    if get_firebase_cli_credentials() is not None:
        return "Firebase CLI User Credentials (~/.config/configstore/firebase-tools.json)"
    return None


def get_db():
    """Retrieve initialized Firestore client or None if no credentials are configured."""
    global _db_instance
    if _db_instance is not None:
        return _db_instance

    # 1. Try service account key file
    key_path = get_service_account_path()
    if key_path:
        if not firebase_admin._apps:
            cred = credentials.Certificate(str(key_path))
            firebase_admin.initialize_app(cred, {"projectId": FIREBASE_PROJECT_ID})
        _db_instance = firestore.client()
        return _db_instance

    # 2. Try Firebase CLI credentials
    cli_creds = get_firebase_cli_credentials()
    if cli_creds:
        from google.cloud import firestore as gcloud_firestore
        _db_instance = gcloud_firestore.Client(project=FIREBASE_PROJECT_ID, credentials=cli_creds)
        return _db_instance

    return None


def is_firestore_ready() -> bool:
    """Return True if Firestore credentials are ready for live operations."""
    return get_db() is not None


def get_authenticated_editor_identity(
    requested_reviewer: Optional[str] = None,
    allow_mock: bool = False,
) -> str:
    """Resolve and verify the authenticated editor identity.
    
    Order of authority:
    1. Protected environment variable: PROBIT_EDITOR_IDENTITY or EDITOR_EMAIL
    2. Authenticated Firebase CLI user from ~/.config/configstore/firebase-tools.json
    3. If requested_reviewer is provided and differs from authenticated identity, rejects it.
    4. If no credentials exist, allow mock only in dry-run/test mode; otherwise raises ValueError.
    """
    # 1. Protected environment variable
    env_identity = os.getenv("PROBIT_EDITOR_IDENTITY") or os.getenv("EDITOR_EMAIL")
    if env_identity and env_identity.strip():
        resolved = env_identity.strip()
        if requested_reviewer and requested_reviewer.strip() != resolved:
            raise ValueError(
                f"Unauthorized: Requested reviewer '{requested_reviewer}' does not match "
                f"protected environment identity '{resolved}'."
            )
        return resolved

    # 2. Authenticated Firebase CLI credentials
    try:
        cli_config = Path.home() / ".config" / "configstore" / "firebase-tools.json"
        if cli_config.is_file():
            import json
            with open(cli_config, "r", encoding="utf-8") as f:
                data = json.load(f)
            cli_email = data.get("user", {}).get("email")
            if cli_email and cli_email.strip():
                resolved = cli_email.strip()
                if requested_reviewer and requested_reviewer.strip() != resolved:
                    raise ValueError(
                        f"Unauthorized: Requested reviewer '{requested_reviewer}' does not match "
                        f"authenticated Firebase CLI account '{resolved}'."
                    )
                return resolved
    except ValueError:
        raise
    except Exception as exc:
        logger.debug(f"Unable to read Firebase CLI user identity: {exc}")

    # 3. Allow mock in test/dry-run mode
    if allow_mock:
        return requested_reviewer.strip() if requested_reviewer else "test-editor@probit.app"

    # 4. Fail fast
    raise ValueError(
        "Unauthorized: Cannot verify editor identity. "
        "Please log in via 'firebase login' or define PROBIT_EDITOR_IDENTITY in your environment."
    )
