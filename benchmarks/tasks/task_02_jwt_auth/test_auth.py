import time
import pytest
from auth_token import decode_token, TokenExpiredError, AuthError


def test_decode_valid_token():
    payload = {"user_id": "u-123", "exp": time.time() + 3600}
    decoded = decode_token(payload)
    assert decoded["user_id"] == "u-123"


def test_decode_missing_user():
    with pytest.raises(AuthError):
        decode_token({"exp": time.time() + 3600})


def test_decode_expired_token():
    now = 1000.0
    expired_payload = {"user_id": "u-123", "exp": 900.0}
    with pytest.raises(TokenExpiredError, match="Token has expired"):
        decode_token(expired_payload, current_time=now)
