from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from starlette.middleware.sessions import SessionMiddleware

from app.auth import router as auth_router
from app.config import settings
from app.routers import functions

app = FastAPI(title="Function Portal", version="0.1.0")

# Signs the session cookie set in app/auth.py after a successful Keycloak
# login. Must come before any route that reads/writes request.session.
app.add_middleware(SessionMiddleware, secret_key=settings.session_secret_key)

app.include_router(auth_router)
app.include_router(functions.router)


@app.get("/health")
async def health():
    return {"status": "ok"}


# Mounted last (route registration order matters, not import order): /auth
# and /api routes above are always matched first - anything else (/, the
# built JS/CSS bundle) falls through to these static files.
_frontend_dist = Path(__file__).resolve().parent.parent.parent / "frontend" / "dist"
app.mount("/", StaticFiles(directory=_frontend_dist, html=True), name="frontend")
