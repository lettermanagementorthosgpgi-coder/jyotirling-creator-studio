"""Safe, approval-first import of one individual Short package from a GitHub Release."""
import io
import json
import re
import zipfile
from pathlib import Path, PurePosixPath

from app.settings import DATA_DIR, MAX_IMPORT_MB, SOURCE_REPOSITORY
from app.releases import _release_for_tag, _get, PACKAGE_RE
from app.store import add_imported

SHORT_RE = re.compile(r"^short_(\d+)_metadata\.json$", re.I)
VIDEO_EXTS = {".mp4", ".mov", ".m4v"}


def _safe_info(info):
    path = PurePosixPath(info.filename)
    mode = (info.external_attr >> 16) & 0o170000
    return (
        not path.is_absolute()
        and ".." not in path.parts
        and "\\" not in info.filename
        and mode != 0o120000
    )


async def import_release_package(tag: str, asset_id: int):
    release = await _release_for_tag(tag)
    asset = next((a for a in release.get("assets", []) if str(a.get("id")) == str(asset_id)), None)
    if not asset or not PACKAGE_RE.match(asset.get("name", "")):
        raise ValueError("Selected asset is not an individual short_NN_package.zip.")
    limit = MAX_IMPORT_MB * 1024 * 1024
    if int(asset.get("size") or 0) > limit:
        raise ValueError("Package exceeds the configured import size limit.")

    response = await _get(
        f"https://api.github.com/repos/{SOURCE_REPOSITORY}/releases/assets/{asset_id}",
        accept="application/octet-stream",
    )
    data = response.content
    if len(data) > limit:
        raise ValueError("Downloaded package exceeds the configured import size limit.")

    try:
        archive = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile as exc:
        raise ValueError("Selected GitHub asset is not a valid ZIP file.") from exc

    with archive:
        members = archive.infolist()
        total = 0
        for info in members:
            if not _safe_info(info):
                raise ValueError("ZIP contains an unsafe path or symbolic link; import stopped.")
            total += info.file_size
            if total > limit:
                raise ValueError("Uncompressed package exceeds the configured size limit.")

        files = {PurePosixPath(i.filename).name: i for i in members if not i.is_dir()}
        metadata_candidates = [i for i in members if SHORT_RE.match(PurePosixPath(i.filename).name)]
        if not metadata_candidates:
            metadata_candidates = [i for i in members if PurePosixPath(i.filename).name.lower().endswith("_metadata.json")]
        if len(metadata_candidates) != 1:
            raise ValueError("Package must contain exactly one Short metadata JSON file.")
        meta_info = metadata_candidates[0]
        if meta_info.file_size > 2 * 1024 * 1024:
            raise ValueError("Metadata JSON is unexpectedly large.")
        try:
            metadata = json.loads(archive.read(meta_info).decode("utf-8-sig"))
        except (ValueError, UnicodeDecodeError) as exc:
            raise ValueError("Short metadata JSON could not be read.") from exc
        if not isinstance(metadata, dict):
            raise ValueError("Short metadata JSON must contain an object.")

        video_name = metadata.get("video_file")
        if not isinstance(video_name, str) or PurePosixPath(video_name).name != video_name:
            raise ValueError("Metadata does not identify a safe video_file.")
        video_info = files.get(video_name)
        if not video_info or PurePosixPath(video_name).suffix.lower() not in VIDEO_EXTS:
            raise ValueError("The video_file named in metadata is missing from this ZIP.")
        if video_info.file_size == 0:
            raise ValueError("The Short video file is empty.")

        subtitle_name = metadata.get("subtitle_file")
        subtitle_info = None
        if isinstance(subtitle_name, str) and PurePosixPath(subtitle_name).name == subtitle_name:
            subtitle_info = files.get(subtitle_name)
        if subtitle_info and (subtitle_info.file_size > 5 * 1024 * 1024 or PurePosixPath(subtitle_name).suffix.lower() != ".srt"):
            raise ValueError("Subtitle file is invalid or too large.")

        title = str(metadata.get("title") or "").strip()
        if not title:
            raise ValueError("Short metadata is missing its title.")
        metadata["hashtags"] = metadata.get("hashtags") if isinstance(metadata.get("hashtags"), list) else []
        metadata["tags"] = metadata.get("tags") if isinstance(metadata.get("tags"), list) else []
        metadata["description"] = str(metadata.get("description") or "")

        short_match = SHORT_RE.match(PurePosixPath(meta_info.filename).name)
        number = short_match.group(1) if short_match else str(metadata.get("short_number") or asset_id)
        folder = DATA_DIR / "imports" / "releases" / re.sub(r"[^A-Za-z0-9_.-]", "_", tag) / str(asset_id)
        folder.mkdir(parents=True, exist_ok=True)
        video_path = folder / f"short_{number}{PurePosixPath(video_name).suffix.lower()}"
        if not video_path.exists():
            video_path.write_bytes(archive.read(video_info))
        srt_path = None
        if subtitle_info:
            srt_path = folder / f"short_{number}.srt"
            if not srt_path.exists():
                srt_path.write_bytes(archive.read(subtitle_info))

    source_key = f"release:{tag}:{asset_id}"
    short_id = add_imported(metadata, video_path, srt_path, source_key)
    return {
        "ok": True,
        "imported": True,
        "id": short_id,
        "title": title,
        "video_url": f"/media/{short_id}",
        "has_subtitles": bool(srt_path),
        "source_release": tag,
        "package": asset["name"],
        "message": "Imported for review only. Nothing has been uploaded or published.",
    }
