from app.facebook_credentials import connection_status

def test_connection_status_without_saved_token(tmp_path, monkeypatch):
    import app.facebook_credentials as credentials
    monkeypatch.setattr(credentials, "STORE", tmp_path / "missing.enc")
    assert connection_status() == {"connected": False}
