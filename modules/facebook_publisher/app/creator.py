"""Read-only import from the independent Shorts Creator Actions artifacts."""
import io, json, zipfile, re
from pathlib import PurePosixPath
import httpx
from app.settings import GITHUB_TOKEN, CREATOR_REPOSITORY, DATA_DIR, MAX_IMPORT_MB
from app.store import add_imported

API="https://api.github.com"
HEADERS={"Accept":"application/vnd.github+json","X-GitHub-Api-Version":"2022-11-28"}

async def _get(client,url):
    r=await client.get(url,headers={**HEADERS,"Authorization":f"Bearer {GITHUB_TOKEN}"})
    r.raise_for_status()
    return r

async def import_latest_artifact():
    if not GITHUB_TOKEN: raise RuntimeError("Server GITHUB_TOKEN is not configured.")
    async with httpx.AsyncClient(timeout=180,follow_redirects=True) as client:
        runs=(await _get(client,f"{API}/repos/{CREATOR_REPOSITORY}/actions/runs?per_page=15&status=completed")).json().get("workflow_runs",[])
        artifact=None; run_id=None
        for run in runs:
            if run.get("conclusion")!="success": continue
            ar=(await _get(client,f"{API}/repos/{CREATOR_REPOSITORY}/actions/runs/{run['id']}/artifacts")).json().get("artifacts",[])
            candidate=next((a for a in ar if a.get("name")=="jyotirling-shorts-review" and not a.get("expired")),None)
            if candidate: artifact=candidate;run_id=run["id"];break
        if not artifact: return {"imported":0,"message":"No unexpired successful review artifact was found."}
        dl=await _get(client,artifact["archive_download_url"])
        if len(dl.content)>MAX_IMPORT_MB*1024*1024: raise ValueError("Review ZIP exceeds configured import size limit.")
    target=DATA_DIR/"imports"/str(run_id);target.mkdir(parents=True,exist_ok=True)
    imported=[]
    with zipfile.ZipFile(io.BytesIO(dl.content)) as z:
        safe=[]
        for info in z.infolist():
            p=PurePosixPath(info.filename)
            if p.is_absolute() or ".." in p.parts or info.is_dir(): continue
            if info.file_size>MAX_IMPORT_MB*1024*1024: continue
            safe.append(info)
        meta_info=next((i for i in safe if PurePosixPath(i.filename).name=="shorts_metadata.json"),None)
        if not meta_info: raise ValueError("Creator ZIP does not contain shorts_metadata.json.")
        raw=json.loads(z.read(meta_info))
        entries=raw if isinstance(raw,list) else raw.get("shorts",raw.get("items",[])) if isinstance(raw,dict) else []
        if not isinstance(entries,list): raise ValueError("Unrecognized shorts_metadata.json structure.")
        mp4s=[i for i in safe if PurePosixPath(i.filename).suffix.lower()==".mp4"]
        srts=[i for i in safe if PurePosixPath(i.filename).suffix.lower()==".srt"]
        for idx,entry in enumerate(entries):
            if not isinstance(entry,dict): continue
            title=entry.get("title") or entry.get("youtube_title")
            if not title: continue
            # Metadata file schema may identify the clip filename; only use exact safe ZIP member names.
            filename=entry.get("filename") or entry.get("video_file") or entry.get("mp4")
            match=next((i for i in mp4s if i.filename==filename),None) if filename else (mp4s[idx] if idx<len(mp4s) else None)
            if not match: continue
            clip_name=PurePosixPath(match.filename).name
            video=target/clip_name
            if not video.exists(): video.write_bytes(z.read(match))
            srt_match=next((i for i in srts if PurePosixPath(i.filename).stem==PurePosixPath(match.filename).stem),None)
            srt=None
            if srt_match:
                srt_path=target/(PurePosixPath(srt_match.filename).name)
                if not srt_path.exists():srt_path.write_bytes(z.read(srt_match))
                srt=srt_path
            tags=entry.get("tags",[])
            hashtags=entry.get("hashtags",[])
            description=entry.get("description") or entry.get("youtube_description") or ""
            sid=add_imported({"title":title,"description":description,"hashtags":hashtags,"tags":tags},video,srt,run_id)
            imported.append(sid)
    return {"imported":len(imported),"ids":imported,"source_run_id":run_id,"artifact_expires_at":artifact.get("expires_at")}
