"""
Optional protection for administrative endpoints. All admin auth lives in this file.

When the ADMIN_TOKEN environment variable is set, every request to an admin route (reads included,
since they expose CGPA, backlogs and evidence) must carry the same value in the `X-Admin-Token`
header. When ADMIN_TOKEN is empty (the default for the local demo) nothing is enforced, so
`docker compose up` and the test-suite behave as before.

`auth_router` reports only whether a token is required (never the token). It is a separate router so
the admin dependency does not block it.
"""
import hmac
import os
from typing import Optional

from fastapi import APIRouter, Header, HTTPException, Request

# CORS preflight carries no custom headers, so it cannot send the token.
_UNCHECKED_METHODS = {"OPTIONS"}


def configured_admin_token() -> str:
    """Read at request time so the token can be changed without re-importing the app."""
    token = os.getenv("ADMIN_TOKEN")
    if token is None:
        try:
            from app.config import settings
            token = settings.ADMIN_TOKEN or ""
        except Exception:
            token = ""
    return token.strip()


def require_admin_token(request: Request, x_admin_token: Optional[str] = Header(default=None)) -> None:
    expected = configured_admin_token()
    if not expected or request.method.upper() in _UNCHECKED_METHODS:
        return
    supplied = (x_admin_token or "").strip()
    if not supplied or not hmac.compare_digest(supplied.encode("utf-8"), expected.encode("utf-8")):
        raise HTTPException(status_code=401, detail="Admin token required: send the ADMIN_TOKEN value in the X-Admin-Token header.")


auth_router = APIRouter(prefix="/api/auth", tags=["Auth"])


@auth_router.get("/admin-status")
def admin_auth_status():
    """Whether admin routes need a token on this server. Never returns the token itself."""
    return {"token_required": bool(configured_admin_token())}
