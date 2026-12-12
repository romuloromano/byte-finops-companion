import secrets
from pathlib import Path
import keyring

SERVICE_NAME = "ByteFinOpsCompanion"
API_KEY_ACCOUNT = "llm_api_key"
TOKEN_FILE = Path("byte_local.token")


def save_api_key(api_key: str) -> None:
    clean = (api_key or "").strip()
    if clean:
        keyring.set_password(SERVICE_NAME, API_KEY_ACCOUNT, clean)


def get_api_key() -> str:
    try:
        return keyring.get_password(SERVICE_NAME, API_KEY_ACCOUNT) or ""
    except Exception:
        return ""


def delete_api_key() -> None:
    try:
        keyring.delete_password(SERVICE_NAME, API_KEY_ACCOUNT)
    except Exception:
        pass


def get_or_create_local_token() -> str:
    if TOKEN_FILE.exists():
        token = TOKEN_FILE.read_text(encoding="utf-8").strip()
        if token:
            return token
    token = secrets.token_urlsafe(24)
    TOKEN_FILE.write_text(token, encoding="utf-8")
    return token