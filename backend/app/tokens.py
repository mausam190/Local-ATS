from datetime import UTC, datetime, timedelta
from uuid import UUID

import jwt


class SessionTokens:
    def __init__(self, secret: str, lifetime: timedelta = timedelta(minutes=30)):
        if len(secret.encode("utf-8")) < 32:
            raise ValueError("Session secret must contain at least 32 bytes")
        if lifetime <= timedelta(0):
            raise ValueError("Session lifetime must be positive")
        self._secret = secret
        self._lifetime = lifetime

    def issue(self, session_id: UUID) -> str:
        now = datetime.now(UTC)
        return jwt.encode(
            {
                "sub": str(session_id),
                "iat": now,
                "exp": now + self._lifetime,
                "aud": "recruiting-ats",
                "iss": "recruiting-ats",
            },
            self._secret,
            algorithm="HS256",
        )

    def session_id(self, token: str) -> UUID | None:
        try:
            claims = jwt.decode(
                token,
                self._secret,
                algorithms=["HS256"],
                audience="recruiting-ats",
                issuer="recruiting-ats",
                options={"require": ["sub", "iat", "exp", "aud", "iss"]},
            )
            return UUID(claims["sub"])
        except (jwt.InvalidTokenError, ValueError):
            return None
