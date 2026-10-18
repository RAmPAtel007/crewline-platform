import os
import pytest
from config_loader import load_api_key


def test_load_valid_key(monkeypatch):
    monkeypatch.setenv("APP_API_KEY", "env-secret-token-xyz")
    assert load_api_key() == "env-secret-token-xyz"


def test_missing_key_raises_error(monkeypatch):
    monkeypatch.delenv("APP_API_KEY", raising=False)
    with pytest.raises(ValueError, match="API_KEY is required"):
        load_api_key()
