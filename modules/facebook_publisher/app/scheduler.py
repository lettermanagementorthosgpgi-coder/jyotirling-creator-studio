"""Scheduled uploader entry point. Run from a persistent worker every minute."""
from datetime import datetime, timezone
from app.store import DB, DATA_DIR
from app.youtube import upload_video
import sqlite3

def run_once():
    DATA_DIR.mkdir(parents=True,exist_ok=True)
    c=sqlite3.connect(DB,timeout=30);c.row_factory=sqlite3.Row
    try:
        c.execute("BEGIN IMMEDIATE")
        row=c.execute("SELECT * FROM shorts WHERE status='scheduled' AND publish_at<=? ORDER BY publish_at LIMIT 1",(datetime.now(timezone.utc).isoformat(),)).fetchone()
        if not row: c.commit();return {"processed":False}
        c.execute("UPDATE shorts SET status='uploading',updated_at=? WHERE id=?",(datetime.now(timezone.utc).isoformat(),row["id"]))
        c.commit()
        try:
            video_id=upload_video(row["video_path"],row["title"],row["description"],__import__("json").loads(row["tags"] or "[]"))
            c.execute("UPDATE shorts SET status='uploaded',youtube_video_id=?,last_error=NULL,updated_at=? WHERE id=?",(video_id,datetime.now(timezone.utc).isoformat(),row["id"]))
            c.commit();return {"processed":True,"video_id":video_id}
        except Exception as exc:
            c.execute("UPDATE shorts SET status='upload_failed',last_error=?,updated_at=? WHERE id=?",(str(exc)[:1000],datetime.now(timezone.utc).isoformat(),row["id"]))
            c.commit();raise
    finally:c.close()

if __name__=="__main__":
    print(run_once())
