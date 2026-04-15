import hashlib
import os

from dotenv import load_dotenv
from fastapi import HTTPException, Request

load_dotenv()


def verify_passkey(request: Request):
    """
    FastAPI dependency to protect endpoints.
    Checks the WEBUI_PASSKEY from the environment and verifies the user's cookie.
    If WEBUI_PASSKEY is not set or empty, authentication is bypassed.
    """
    expected_passkey = os.getenv("WEBUI_PASSKEY", "").strip()
    if not expected_passkey:
        return True

    # User token is hashed inside the cookie to prevent plain text sniffing
    user_token = request.cookies.get("auth_token", "")

    expected_hash = hashlib.sha256(expected_passkey.encode()).hexdigest()

    if user_token != expected_hash:
        raise HTTPException(status_code=401, detail="Unauthorized")

    return True
