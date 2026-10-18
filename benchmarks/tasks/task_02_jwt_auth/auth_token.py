import time
from typing import Dict, Any


class AuthError(Exception):
    pass


class TokenExpiredError(AuthError):
    pass


def decode_token(payload: Dict[str, Any], current_time: float = None) -> Dict[str, Any]:
    """
    Decodes and validates a token payload.
    BUG: Fails to check expiration 'exp' timestamp against current_time!
    """
    if "user_id" not in payload:
        raise AuthError("Invalid payload: missing user_id")

    # BUG: Expiration check is missing!
    return payload
