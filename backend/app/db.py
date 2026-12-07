"""Tiny Supabase (PostgREST) client over urllib.

Reads SUPABASE_URL and SUPABASE_KEY from the environment only. Works with both
the new `sb_secret_...` keys (sent only in the `apikey` header) and legacy
`eyJ...` JWT keys (also sent as `Authorization: Bearer`).
"""
import json
import os
import urllib.parse
import urllib.request
from typing import Any, Dict, Optional, Tuple

SUPABASE_URL = (os.getenv("SUPABASE_URL") or "").rstrip("/")
SUPABASE_KEY = os.getenv("SUPABASE_KEY") or ""

ENABLED = bool(SUPABASE_URL and SUPABASE_KEY)
if not ENABLED:
    print("⚠️ SUPABASE_URL / SUPABASE_KEY not set: cloud archive & custom findings sync disabled.")


class DBError(Exception):
    pass


def _headers(prefer: Optional[str] = None) -> Dict[str, str]:
    h = {"apikey": SUPABASE_KEY, "Content-Type": "application/json", "Accept": "application/json"}
    if SUPABASE_KEY.startswith("eyJ"):  # legacy JWT key
        h["Authorization"] = f"Bearer {SUPABASE_KEY}"
    if prefer:
        h["Prefer"] = prefer
    return h


def request(method: str, table: str, params: Optional[Dict[str, str]] = None,
            body: Any = None, prefer: Optional[str] = None, timeout: float = 8) -> Tuple[Any, Dict[str, str]]:
    """Perform a PostgREST request; returns (parsed_json_or_None, response_headers)."""
    if not ENABLED:
        raise DBError("database not configured")
    url = f"{SUPABASE_URL}/rest/v1/{table}"
    if params:
        url += "?" + urllib.parse.urlencode(params)
    data = json.dumps(body, default=str).encode("utf-8") if body is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers=_headers(prefer))
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read()
            hdrs = {k.lower(): v for k, v in resp.headers.items()}
            return (json.loads(raw) if raw else None), hdrs
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", "replace")[:300]
        raise DBError(f"HTTP {e.code}: {detail}") from e
    except urllib.error.URLError as e:
        raise DBError(f"unreachable: {e.reason}") from e


def count(table: str, filters: Optional[Dict[str, str]] = None) -> int:
    """Exact row count using PostgREST's Content-Range header."""
    params = {"select": "id", "limit": "1", **(filters or {})}
    _, hdrs = request("GET", table, params=params, prefer="count=exact")
    total = hdrs.get("content-range", "*/0").split("/")[-1]
    return int(total) if total.isdigit() else 0
