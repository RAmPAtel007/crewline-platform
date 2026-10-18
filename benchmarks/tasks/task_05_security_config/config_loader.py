import os


def load_api_key() -> str:
    """
    Loads API key.
    BUG: Falls back to a hardcoded string if missing, creating a credential leak!
    Should raise ValueError('API_KEY is required') when missing instead!
    """
    key = os.getenv("APP_API_KEY", "default-dummy-key")
    return key
