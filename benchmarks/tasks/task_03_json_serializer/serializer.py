import json
from datetime import datetime
from typing import Any


def to_json_safe(data: Any) -> Any:
    """
    Converts Python objects into JSON-serializable primitives.
    BUG: Fails on datetime and set types, causing TypeError during json.dumps!
    """
    if isinstance(data, dict):
        return {k: to_json_safe(v) for k, v in data.items()}
    elif isinstance(data, list):
        return [to_json_safe(v) for v in data]
    return data
