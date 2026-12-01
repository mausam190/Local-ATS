from app.passwords import hash_password, verify_password


def test_argon2id_password_round_trip() -> None:
    password = "synthetic-test-passphrase"
    encoded = hash_password(password)
    assert encoded.startswith("$argon2id$")
    assert verify_password(password, encoded)
    assert not verify_password("different-password", encoded)
    assert hash_password(password) != encoded


def test_invalid_stored_hash_is_rejected() -> None:
    assert not verify_password("synthetic-test-passphrase", "invalid")
