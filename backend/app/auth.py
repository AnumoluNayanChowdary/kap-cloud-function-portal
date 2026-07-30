"""
Standard OIDC login against an existing Keycloak instance (not deployed by
this repo - point keycloak_server_url/realm/client_id/client_secret at
whatever Keycloak already runs).

Flow: /auth/login redirects to Keycloak -> user logs in there (Keycloak's
own UI, own user database, own admin console for adding users) -> Keycloak
redirects back to /auth/callback with a code -> we exchange it for tokens,
verify the ID token, and set a signed session cookie. Every other route
depends on require_user, which just checks that cookie.

User management (who can log in at all, who has the "admin" role) lives
entirely in Keycloak - this file never creates/lists/modifies users itself.
"""
from authlib.integrations.starlette_client import OAuth
from fastapi import APIRouter, Depends, HTTPException, Request
from starlette.responses import RedirectResponse

from app.config import settings

router = APIRouter(prefix="/auth", tags=["auth"])

oauth = OAuth()
oauth.register(
    name="keycloak",
    server_metadata_url=(
        f"{settings.keycloak_server_url}/realms/{settings.keycloak_realm}"
        "/.well-known/openid-configuration"
    ),
    client_id=settings.keycloak_client_id,
    client_secret=settings.keycloak_client_secret,
    client_kwargs={"scope": "openid email profile"},
)


@router.get("/login")
async def login(request: Request):
    return await oauth.keycloak.authorize_redirect(request, settings.oidc_redirect_uri)


@router.get("/callback")
async def callback(request: Request):
    token = await oauth.keycloak.authorize_access_token(request)
    userinfo = token.get("userinfo") or {}
    email = userinfo.get("email")

    if not email or not email.lower().endswith(f"@{settings.allowed_email_domain}"):
        raise HTTPException(403, f"Only @{settings.allowed_email_domain} accounts may log in")

    # Keycloak realm roles live under this claim by default; adjust here if
    # your realm maps roles differently (e.g. client roles under
    # resource_access.<client_id>.roles).
    roles = token.get("realm_access", {}).get("roles", [])

    request.session["user"] = {
        "email": email,
        "name": userinfo.get("name", email),
        "is_admin": "admin" in roles,
    }
    return RedirectResponse(url="/")


@router.post("/logout")
async def logout(request: Request):
    request.session.clear()
    return {"status": "logged out"}


@router.get("/me")
async def me(request: Request):
    user = request.session.get("user")
    if not user:
        raise HTTPException(401, "Not logged in")
    return user


def require_user(request: Request) -> dict:
    """FastAPI dependency - every /api/* route depends on this. Accepts
    either a human's Keycloak session cookie, or a machine caller (CI)
    presenting the portal's own API key as a Bearer token - CI can't do an
    interactive browser login, so it needs its own credential, distinct
    from a human's identity and never able to log into Keycloak itself.
    Raises 401 if neither is present/valid, so the frontend knows to
    redirect a human to /auth/login."""
    auth_header = request.headers.get("authorization", "")
    if auth_header.startswith("Bearer "):
        token = auth_header.removeprefix("Bearer ").strip()
        if settings.portal_api_key and token == settings.portal_api_key:
            return {"email": "ci@service", "name": "CI", "is_admin": False}
        raise HTTPException(401, "Invalid API key")

    user = request.session.get("user")
    if not user:
        raise HTTPException(401, "Not logged in")
    return user


def require_admin(request: Request) -> dict:
    """For anything that should be admin-only within the portal itself -
    currently nothing needs this, since user management lives in Keycloak,
    not here. Kept for whichever portal-side action might need it later."""
    user = require_user(request)
    if not user.get("is_admin"):
        raise HTTPException(403, "Admin role required")
    return user
