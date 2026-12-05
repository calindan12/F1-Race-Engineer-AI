"""Shared OpenF1 HTTP client: timeout, retry with backoff, in-memory + disk cache.

Disk cache rules:
- Data for a session that ended more than CACHE_AFTER_END ago never changes, so it
  is cached for good.
- Anything else (session lookups, live sessions) is cached for SHORT_TTL only.
Delete the .cache/openf1 folder to force fresh data.
"""

import hashlib
import json
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests

BASE_URL = "https://api.openf1.org/v1/"
CACHE_DIR = Path(__file__).resolve().parent.parent / ".cache" / "openf1"
SHORT_TTL = timedelta(hours=6)
CACHE_AFTER_END = timedelta(hours=2)
TIMEOUT = 20
RETRIES = 4

_http = requests.Session()
_memory: dict = {}
_lock = threading.Lock()


def _key(endpoint: str, params: dict) -> str:
    return endpoint + "?" + json.dumps(params, sort_keys=True, default=str)


def _cache_path(key: str) -> Path:
    return CACHE_DIR / (hashlib.sha1(key.encode()).hexdigest() + ".json")


def _session_finished(session_key) -> bool:
    sessions = get("sessions", session_key=session_key)
    if not isinstance(sessions, list) or not sessions:
        return False
    end = sessions[0].get("date_end")
    if not end:
        return False
    end_dt = datetime.fromisoformat(end.replace("Z", "+00:00"))
    return datetime.now(timezone.utc) - end_dt > CACHE_AFTER_END


def _read_disk(key: str):
    path = _cache_path(key)
    if not path.exists():
        return None
    try:
        entry = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not entry.get("permanent"):
        age = time.time() - entry.get("saved_at", 0)
        if age > SHORT_TTL.total_seconds():
            return None
    return entry.get("data")


def _write_disk(key: str, data, permanent: bool):
    try:
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        _cache_path(key).write_text(
            json.dumps({"saved_at": time.time(), "permanent": permanent, "data": data}),
            encoding="utf-8",
        )
    except OSError:
        pass


def get(endpoint: str, **params):
    """GET an OpenF1 endpoint. Returns the JSON (a list on success, or a dict
    with a 'detail' key on error), the same shapes the API itself returns."""
    params = {k: v for k, v in params.items() if v is not None}
    key = _key(endpoint, params)

    with _lock:
        if key in _memory:
            return _memory[key]

    cached = _read_disk(key)
    if cached is not None:
        with _lock:
            _memory[key] = cached
        return cached

    data, last_error = None, None
    for attempt in range(RETRIES):
        try:
            response = _http.get(BASE_URL + endpoint, params=params, timeout=TIMEOUT)
        except requests.RequestException as exc:
            last_error = str(exc)
            time.sleep(1.5 * (attempt + 1))
            continue
        if response.status_code == 429 or response.status_code >= 500:
            last_error = f"HTTP {response.status_code}"
            time.sleep(1.5 * (attempt + 1))
            continue
        try:
            data = response.json()
        except ValueError:
            last_error = "invalid JSON"
            continue
        break

    if data is None:
        return {"detail": f"OpenF1 unavailable ({last_error})"}

    if isinstance(data, list) and data:
        permanent = (
            endpoint != "sessions"
            and "session_key" in params
            and _session_finished(params["session_key"])
        )
        _write_disk(key, data, permanent)
        with _lock:
            _memory[key] = data

    return data
