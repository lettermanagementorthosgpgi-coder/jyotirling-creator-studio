from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.sessions import SessionMiddleware
from pathlib import Path

from app.settings import SESSION_SECRET, DASHBOARD_PASSWORD_HASH, FRONTEND_ORIGIN

app = FastAPI(title="Jyotirling Shivmath Shorts Dashboard")
if FRONTEND_ORIGIN:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[FRONTEND_ORIGIN],
        allow_credentials=True,
        allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type"],
    )
if SESSION_SECRET:
    app.add_middleware(SessionMiddleware, secret_key=SESSION_SECRET, https_only=True, same_site="none")

WEB = Path(__file__).resolve().parent.parent / "web"
app.mount("/assets", StaticFiles(directory=WEB / "assets"), name="assets")


def require_login(request: Request):
    if not request.session.get("authenticated"):
        raise HTTPException(status_code=401, detail="Login required.")


@app.get("/")
def home():
    return FileResponse(WEB / "index.html")


@app.get("/api/health")
def health():
    return {
        "ok": True,
        "service": "shorts-review-dashboard",
        "authentication_configured": bool(DASHBOARD_PASSWORD_HASH and SESSION_SECRET),
    }


@app.post("/api/login")
async def login(request: Request):
    from app.auth import verify_password
    if not DASHBOARD_PASSWORD_HASH or not SESSION_SECRET:
        raise HTTPException(status_code=503, detail="Dashboard authentication is not configured.")
    data = await request.json()
    if not verify_password(str(data.get("password", "")), DASHBOARD_PASSWORD_HASH):
        raise HTTPException(status_code=401, detail="Incorrect password.")
    request.session.clear()
    request.session["authenticated"] = True
    return {"ok": True}


@app.post("/api/logout")
def logout(request: Request):
    request.session.clear()
    return {"ok": True}


@app.get("/api/session")
def session_status(request: Request):
    return {"authenticated": bool(request.session.get("authenticated"))}


@app.get("/api/shorts")
def list_shorts(request: Request):
    require_login(request)
    from app.store import list_items
    return {"items": list_items()}


@app.post("/api/import/latest")
async def import_latest(request: Request):
    require_login(request)
    from app.creator import import_latest_artifact
    return await import_latest_artifact()


@app.put("/api/shorts/{short_id}/copy")
async def update_short_copy(short_id: str, request: Request):
    require_login(request)
    data = await request.json()
    from app.store import update_copy
    try:
        return update_copy(short_id, data.get("title"), data.get("description"))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.post("/api/shorts/{short_id}/decision")
async def decision(short_id: str, request: Request):
    require_login(request)
    data = await request.json()
    from app.store import set_decision
    try:
        return set_decision(short_id, data.get("decision"))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.post("/api/shorts/{short_id}/schedule")
async def schedule(short_id: str, request: Request):
    require_login(request)
    data = await request.json()
    from app.store import schedule_item
    try:
        return schedule_item(short_id, data.get("publish_at"))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.get("/media/{short_id}")
def media(short_id: str, request: Request):
    require_login(request)
    from app.store import get_media_path
    path = get_media_path(short_id)
    if not path:
        raise HTTPException(status_code=404, detail="Video not found.")
    return FileResponse(path, media_type="video/mp4")


@app.get("/api/history")
def history(request: Request):
    require_login(request)
    from app.store import list_history
    return {"items": list_history()}


@app.get("/api/releases")
async def releases(request: Request):
    require_login(request)
    from app.releases import list_releases
    try:
        return {"items": await list_releases()}
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"GitHub Release lookup failed: {exc}")


@app.get("/api/releases/{tag}/short-packages")
async def release_packages(tag: str, request: Request):
    require_login(request)
    from app.releases import list_short_packages
    try:
        return await list_short_packages(tag)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Release package lookup failed: {exc}")


@app.get("/api/releases/{tag}/short-packages/{asset_id}/inspect")
async def inspect_release_package(tag: str, asset_id: int, request: Request):
    require_login(request)
    from app.releases import inspect_short_package
    try:
        return await inspect_short_package(tag, asset_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Package inspection failed: {exc}")


@app.post("/api/releases/{tag}/short-packages/{asset_id}/import")
async def import_release_short(tag: str, asset_id: int, request: Request):
    require_login(request)
    from app.release_import import import_release_package
    try:
        return await import_release_package(tag, asset_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Short import failed: {exc}")


@app.get("/api/facebook/connection")
def facebook_connection_status(request: Request):
    require_login(request)
    from app.facebook_credentials import connection_status
    try:
        return connection_status()
    except RuntimeError:
        raise HTTPException(status_code=503, detail="Facebook token encryption is not configured correctly on the backend.")


@app.post("/api/facebook/connect")
async def facebook_connect(request: Request):
    require_login(request)
    origin = request.headers.get("origin")
    if FRONTEND_ORIGIN and origin != FRONTEND_ORIGIN:
        raise HTTPException(status_code=403, detail="Untrusted request origin.")
    try:
        data = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid request body.")
    token = str(data.get("page_access_token", "")).strip()
    if not token or len(token) > 8192:
        raise HTTPException(status_code=400, detail="Please enter a valid Page Access Token.")
    from app.facebook_credentials import validate_and_store
    try:
        return await validate_and_store(token)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except RuntimeError:
        raise HTTPException(status_code=503, detail="Facebook token encryption is not configured correctly on the backend.")
    except Exception:
        raise HTTPException(status_code=502, detail="Meta could not verify the Page token. Please check the token and permissions.")


@app.delete("/api/facebook/connection")
def facebook_disconnect(request: Request):
    require_login(request)
    origin = request.headers.get("origin")
    if FRONTEND_ORIGIN and origin != FRONTEND_ORIGIN:
        raise HTTPException(status_code=403, detail="Untrusted request origin.")
    from app.facebook_credentials import disconnect
    return disconnect()
