from pathlib import Path
import ast

def test_frontend_contains_no_credentials():
    js=Path("web/assets/app.js").read_text()
    assert "YOUTUBE_CLIENT_SECRET" not in js
    assert "GITHUB_TOKEN" not in js

def test_scheduler_requires_approved_queue():
    src=Path("app/store.py").read_text()
    assert 'r["status"]!="approved"' in src

def test_creator_import_is_read_only():
    src=Path("app/creator.py").read_text()
    assert "archive_download_url" in src
    assert "POST" not in src and "PUT" not in src

def test_python_sources_parse():
    for p in Path("app").glob("*.py"):
        ast.parse(p.read_text())
