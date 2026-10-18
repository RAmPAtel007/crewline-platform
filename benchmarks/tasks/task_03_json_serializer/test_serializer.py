import json
from datetime import datetime, timezone
import pytest
from serializer import to_json_safe


def test_serialize_primitives():
    data = {"num": 42, "text": "hello", "active": True}
    res = to_json_safe(data)
    assert json.dumps(res) == '{"num": 42, "text": "hello", "active": true}'


def test_serialize_datetime():
    dt = datetime(2026, 10, 18, 12, 0, 0, tzinfo=timezone.utc)
    res = to_json_safe({"timestamp": dt})
    assert json.dumps(res) == '{"timestamp": "2026-10-18T12:00:00+00:00"}'


def test_serialize_set():
    res = to_json_safe({"tags": {1, 2}})
    serialized = json.loads(json.dumps(res))
    assert sorted(serialized["tags"]) == [1, 2]
