from datetime import UTC, datetime, timedelta
from secrets import token_urlsafe
from uuid import uuid4

import jwt
import pytest

from app.tokens import SessionTokens


def test_session_round_trip() -> None:
    sessions = SessionTokens(token_urlsafe(48))
    session_id = uuid4()
    assert sessions.session_id(sessions.issue(session_id)) == session_id


def test_wrong_signature_and_malformed_token_are_rejected() -> None:
    sessions = SessionTokens(token_urlsafe(48))
    other = SessionTokens(token_urlsafe(48))
    assert sessions.session_id(other.issue(uuid4())) is None
    assert sessions.session_id("invalid") is None


def test_expired_session_is_rejected() -> None:
    secret = token_urlsafe(48)
    now = datetime.now(UTC)
    token = jwt.encode(
        {
            "sub": str(uuid4()),
            "iat": now - timedelta(hours=1),
            "exp": now - timedelta(minutes=1),
            "aud": "recruiting-ats",
            "iss": "recruiting-ats",
        },
        secret,
        algorithm="HS256",
    )
    assert SessionTokens(secret).session_id(token) is None


def test_short_secret_is_rejected() -> None:
    with pytest.raises(ValueError, match="at least 32 bytes"):
        SessionTokens("short")
