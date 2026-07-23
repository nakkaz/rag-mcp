from web_demo.security import hash_password, verify_password


def test_hash_roundtrip():
    h = hash_password("s3cret")
    assert h.startswith("pbkdf2_sha256$")
    assert verify_password("s3cret", h) is True


def test_wrong_password_fails():
    h = hash_password("s3cret")
    assert verify_password("nope", h) is False


def test_malformed_hash_is_false():
    assert verify_password("x", "no-es-un-hash") is False
