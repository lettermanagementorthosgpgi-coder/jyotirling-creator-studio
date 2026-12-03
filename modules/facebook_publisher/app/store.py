"""Small SQLite-backed review queue. Set DATA_DIR to persistent storage in production."""
import json, sqlite3, uuid
from datetime import datetime, timezone
from pathlib import Path
from app.settings import DATA_DIR

DB = DATA_DIR / "dashboard.sqlite3"
def _conn():
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    c=sqlite3.connect(DB)
    c.row_factory=sqlite3.Row
    c.execute("""CREATE TABLE IF NOT EXISTS shorts (
      id TEXT PRIMARY KEY, title TEXT, description TEXT, hashtags TEXT, tags TEXT,
      video_path TEXT, srt_path TEXT, source_run_id TEXT, status TEXT NOT NULL,
      created_at TEXT NOT NULL, updated_at TEXT NOT NULL, publish_at TEXT,
      youtube_video_id TEXT, last_error TEXT, raw_metadata TEXT
    )""")
    c.commit()
    return c

def list_items():
    with _conn() as c:
        rows=c.execute("SELECT * FROM shorts ORDER BY created_at DESC").fetchall()
        return [_public(dict(r)) for r in rows]

def _public(r):
    for k in ("hashtags","tags"):
        try:r[k]=json.loads(r.get(k) or "[]")
        except Exception:r[k]=[]
    r.pop("video_path",None);r.pop("srt_path",None);r.pop("raw_metadata",None)
    return r

def add_imported(metadata, video_path, srt_path, run_id):
    sid=str(uuid.uuid4()); now=datetime.now(timezone.utc).isoformat()
    with _conn() as c:
        # A source package is imported only once; retrying the same package is safe.
        existing=c.execute(
            "SELECT id FROM shorts WHERE source_run_id=? AND title=? LIMIT 1",
            (str(run_id), metadata.get("title","Untitled Short"))
        ).fetchone()
        if existing:
            return existing["id"]
        c.execute("""INSERT INTO shorts
        (id,title,description,hashtags,tags,video_path,srt_path,source_run_id,status,created_at,updated_at,raw_metadata)
        VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",
        (sid, metadata.get("title","Untitled Short"), metadata.get("description",""),
         json.dumps(metadata.get("hashtags",[]),ensure_ascii=False),json.dumps(metadata.get("tags",[]),ensure_ascii=False),
         str(video_path),str(srt_path or ""),str(run_id),"pending_review",now,now,
         json.dumps(metadata,ensure_ascii=False)))
    return sid

def _get(c,sid):
    r=c.execute("SELECT * FROM shorts WHERE id=?",(sid,)).fetchone()
    return dict(r) if r else None

def update_copy(sid, title, description):
    title = str(title or "").strip()
    description = str(description or "")
    if not title:
        raise ValueError("Title cannot be empty.")
    if len(title) > 300 or len(description) > 10000:
        raise ValueError("Title or description is too long.")
    now = datetime.now(timezone.utc).isoformat()
    with _conn() as c:
        r = _get(c, sid)
        if not r:
            raise ValueError("Short not found.")
        if r["status"] in ("uploaded", "scheduled", "uploading"):
            raise ValueError("Published or queued items cannot be edited here.")
        raw = json.loads(r.get("raw_metadata") or "{}")
        raw["title"] = title
        raw["description"] = description
        c.execute(
            "UPDATE shorts SET title=?,description=?,raw_metadata=?,updated_at=? WHERE id=?",
            (title, description, json.dumps(raw, ensure_ascii=False), now, sid),
        )
    return {"id": sid, "title": title, "description": description, "saved": True}


def set_decision(sid, decision):
    if decision not in ("approved","rejected"): raise ValueError("Decision must be approved or rejected.")
    now=datetime.now(timezone.utc).isoformat()
    with _conn() as c:
        r=_get(c,sid)
        if not r: raise ValueError("Short not found.")
        if r["status"] in ("uploaded","scheduled","uploading"): raise ValueError("Published or queued items cannot be changed here.")
        c.execute("UPDATE shorts SET status=?,updated_at=? WHERE id=?",(decision,now,sid))
    return {"id":sid,"status":decision}

def schedule_item(sid, publish_at):
    if not publish_at: raise ValueError("Choose a publish date and time.")
    dt=datetime.fromisoformat(publish_at.replace("Z","+00:00"))
    if dt.timestamp() < datetime.now(timezone.utc).timestamp()+900:
        raise ValueError("Choose a time at least 15 minutes in the future.")
    now=datetime.now(timezone.utc).isoformat()
    with _conn() as c:
        r=_get(c,sid)
        if not r or r["status"]!="approved": raise ValueError("Only approved Shorts can be scheduled.")
        c.execute("UPDATE shorts SET status='scheduled',publish_at=?,updated_at=? WHERE id=?",(dt.astimezone(timezone.utc).isoformat(),now,sid))
    return {"id":sid,"status":"scheduled","publish_at":dt.astimezone(timezone.utc).isoformat()}

def get_media_path(sid):
    with _conn() as c:
        r=_get(c,sid)
        p=Path(r["video_path"]) if r and r.get("video_path") else None
        return p if p and p.is_file() else None

def list_history():
    with _conn() as c:
        rows=c.execute("SELECT id,title,status,publish_at,youtube_video_id,last_error,updated_at FROM shorts WHERE status IN ('scheduled','uploaded','upload_failed') ORDER BY updated_at DESC").fetchall()
        return [dict(r) for r in rows]
