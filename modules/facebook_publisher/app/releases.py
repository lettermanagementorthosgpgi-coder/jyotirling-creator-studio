"""Read-only discovery and safe inspection of individual Shorts in GitHub Releases."""
import httpx, re, io, json, zipfile
from pathlib import PurePosixPath
from app.settings import GITHUB_TOKEN, SOURCE_REPOSITORY, MAX_IMPORT_MB

API = "https://api.github.com"
HEADERS = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"}
PACKAGE_RE = re.compile(r"^short_(\d+)_package\.zip$", re.I)

async def _get(url, accept=None):
    if not GITHUB_TOKEN:
        raise RuntimeError("Server GITHUB_TOKEN is not configured.")
    headers = {**HEADERS, "Authorization": f"Bearer {GITHUB_TOKEN}"}
    if accept:
        headers["Accept"] = accept
    async with httpx.AsyncClient(timeout=180, follow_redirects=True) as client:
        response = await client.get(url, headers=headers)
        response.raise_for_status()
        return response

async def list_releases():
    response = await _get(f"{API}/repos/{SOURCE_REPOSITORY}/releases?per_page=100")
    data = response.json()
    return [{"tag": r.get("tag_name"), "name": r.get("name") or r.get("tag_name"),
             "published_at": r.get("published_at"), "draft": r.get("draft"),
             "prerelease": r.get("prerelease")} for r in data if not r.get("draft")]

async def _release_for_tag(tag):
    from urllib.parse import quote
    response = await _get(f"{API}/repos/{SOURCE_REPOSITORY}/releases/tags/{quote(tag, safe='')}")
    return response.json()

async def list_short_packages(tag):
    release = await _release_for_tag(tag)
    packages = []
    for asset in release.get("assets", []):
        match = PACKAGE_RE.match(asset.get("name", ""))
        if not match:
            continue
        packages.append({"number": int(match.group(1)), "name": asset["name"],
                         "asset_id": asset["id"], "size": asset.get("size", 0),
                         "content_type": asset.get("content_type"),
                         "updated_at": asset.get("updated_at")})
    packages.sort(key=lambda item: item["number"])
    return {"tag": tag, "release_id": release.get("id"), "packages": packages,
            "count": len(packages), "source_repository": SOURCE_REPOSITORY}

def _safe_member(name):
    path = PurePosixPath(name)
    return not path.is_absolute() and ".." not in path.parts and "\\" not in name

async def inspect_short_package(tag, asset_id):
    release = await _release_for_tag(tag)
    asset = next((a for a in release.get("assets", []) if str(a.get("id")) == str(asset_id)), None)
    if not asset or not PACKAGE_RE.match(asset.get("name", "")):
        raise ValueError("Selected asset is not an individual short_NN_package.zip in this Release.")
    limit = MAX_IMPORT_MB * 1024 * 1024
    if int(asset.get("size") or 0) > limit:
        raise ValueError("Package exceeds the configured import size limit.")
    response = await _get(f"{API}/repos/{SOURCE_REPOSITORY}/releases/assets/{asset_id}",
                          accept="application/octet-stream")
    data = response.content
    if len(data) > limit:
        raise ValueError("Downloaded package exceeds the configured import size limit.")
    try:
        archive = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile as exc:
        raise ValueError("GitHub asset is not a valid ZIP archive.") from exc
    inventory, metadata = [], []
    total_uncompressed = 0
    with archive:
        for info in archive.infolist():
            if not _safe_member(info.filename):
                raise ValueError("ZIP contains an unsafe file path; import was stopped.")
            if info.is_dir():
                continue
            total_uncompressed += info.file_size
            if total_uncompressed > limit:
                raise ValueError("Uncompressed package exceeds the configured size limit.")
            suffix = PurePosixPath(info.filename).suffix.lower()
            inventory.append({"name": info.filename, "size": info.file_size, "type": suffix or "file"})
            if suffix == ".json" and info.file_size <= 2 * 1024 * 1024:
                try:
                    parsed = json.loads(archive.read(info))
                    if isinstance(parsed, dict):
                        metadata.append({"file": info.filename, "json_type": "object",
                                         "top_level_keys": list(parsed.keys())[:60],
                                         "sample_item_keys": _sample_item_keys(parsed)})
                    elif isinstance(parsed, list):
                        metadata.append({"file": info.filename, "json_type": "array",
                                         "item_count": len(parsed),
                                         "sample_item_keys": list(parsed[0].keys())[:60] if parsed and isinstance(parsed[0], dict) else []})
                    else:
                        metadata.append({"file": info.filename, "json_type": type(parsed).__name__})
                except (ValueError, UnicodeDecodeError):
                    metadata.append({"file": info.filename, "json_type": "unreadable-json"})
    return {"tag": tag, "asset_name": asset["name"], "asset_id": asset["id"],
            "files": inventory, "metadata_candidates": metadata,
            "video_files": [x for x in inventory if x["type"] in (".mp4", ".mov", ".m4v")],
            "subtitle_files": [x for x in inventory if x["type"] in (".srt", ".vtt")],
            "note": "Inspection only: no files were extracted, stored, uploaded, or published."}

def _sample_item_keys(obj):
    for key, value in obj.items():
        if isinstance(value, list) and value and isinstance(value[0], dict):
            return list(value[0].keys())[:60]
    for value in obj.values():
        if isinstance(value, dict):
            keys = _sample_item_keys(value)
            if keys:
                return keys
    return []
