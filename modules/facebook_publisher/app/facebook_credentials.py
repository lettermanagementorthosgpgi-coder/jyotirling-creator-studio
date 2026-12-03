"""Encrypted server-side storage for the connected Facebook Page token."""
import json
import os

import httpx
from cryptography.fernet import Fernet, InvalidToken

from app.settings import DATA_DIR, FACEBOOK_TOKEN_ENCRYPTION_KEY, FACEBOOK_PAGE_ID, META_GRAPH_VERSION

STORE = DATA_DIR / "facebook_page_connection.enc"


def _fernet():
    if not FACEBOOK_TOKEN_ENCRYPTION_KEY:
        raise RuntimeError("FACEBOOK_TOKEN_ENCRYPTION_KEY is not configured on the backend.")
    try:
        return Fernet(FACEBOOK_TOKEN_ENCRYPTION_KEY.encode("ascii"))
    except Exception as exc:
        raise RuntimeError("FACEBOOK_TOKEN_ENCRYPTION_KEY is invalid.") from exc


async def validate_and_store(token: str):
    # Fail fast on backend configuration before sending the user's token to Meta.
    cipher = _fernet()
    url = f"https://graph.facebook.com/{META_GRAPH_VERSION}/me"
    async with httpx.AsyncClient(timeout=25) as client:
        response = await client.get(url, params={"fields": "id,name", "access_token": token})
    if response.status_code >= 400:
        raise ValueError("Meta rejected this token. Please create a valid Page Access Token with the required Page permissions.")
    try:
        data = response.json()
    except ValueError as exc:
        raise ValueError("Meta returned an unreadable response while checking the Page token.") from exc
    page_id = str(data.get("id", ""))
    page_name = str(data.get("name", "Facebook Page"))
    if not page_id or not data.get("name"):
        raise ValueError("This does not appear to be a Page Access Token.")
    if FACEBOOK_PAGE_ID and page_id != FACEBOOK_PAGE_ID:
        raise ValueError(f"Token belongs to a different Page (ID {page_id}), not the configured Jyotirling Shivmath Page.")

    payload = json.dumps({"token": token, "page_id": page_id, "page_name": page_name}).encode("utf-8")
    encrypted = cipher.encrypt(payload)
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    temp = STORE.with_suffix(".tmp")
    fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(encrypted)
        os.replace(temp, STORE)
        try:
            os.chmod(STORE, 0o600)
        except OSError:
            pass
    finally:
        if temp.exists():
            try:
                temp.unlink()
            except OSError:
                pass
    return {"ok": True, "connected": True, "page_id": page_id, "page_name": page_name}


def connection_status():
    if not STORE.exists():
        return {"connected": False}
    try:
        data = json.loads(_fernet().decrypt(STORE.read_bytes()))
        return {"connected": True, "page_id": data["page_id"], "page_name": data["page_name"]}
    except (InvalidToken, KeyError, ValueError):
        return {"connected": False, "error": "Stored connection cannot be decrypted; check the persistent encryption key."}


def get_page_token():
    if not STORE.exists():
        raise RuntimeError("Facebook Page is not connected.")
    return json.loads(_fernet().decrypt(STORE.read_bytes()))["token"]


def disconnect():
    if STORE.exists():
        STORE.unlink()
    return {"ok": True, "connected": False}
