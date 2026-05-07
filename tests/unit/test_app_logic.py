from d2.api.app import _extract_auth_token, _split_origins

def test_extract_auth_token_bearer():
    auth = {"token": "Bearer my-secret-token"}
    assert _extract_auth_token(auth) == "my-secret-token"

def test_extract_auth_token_plain():
    auth = {"token": "plain-token"}
    assert _extract_auth_token(auth) == "plain-token"

def test_extract_auth_token_invalid():
    assert _extract_auth_token(None) is None
    assert _extract_auth_token({}) is None
    assert _extract_auth_token({"no_token": "foo"}) is None

def test_split_origins_single():
    assert _split_origins("http://localhost:3000") == ["http://localhost:3000"]

def test_split_origins_multiple():
    raw = "http://localhost:3000, https://myapp.com "
    assert _split_origins(raw) == ["http://localhost:3000", "https://myapp.com"]

def test_split_origins_empty():
    assert _split_origins(None) == []
    assert _split_origins("") == []
