"""TTL JSON cache for validated planner decisions; never stores form values."""

import hashlib
import json
import time
from pathlib import Path
from urllib.parse import urlsplit

CACHE_FILE = Path("workflows/plan_cache.json")
CACHE_TTL_SECONDS = 7 * 24 * 60 * 60
PLAN_FIELDS = {"action", "target_index", "target_signature"}
SIGNATURE_FIELDS = ("tag", "role", "accessible_name", "aria_label", "placeholder", "name", "id", "testid", "text")


def make_key(workflow_id: str, url: str, title: str, control_labels: list[str],
             phase: str = "match", step_index: int | None = None) -> str:
    """Hash workflow/page context while excluding query strings and typed input values."""
    parsed = urlsplit(url)
    host = (parsed.hostname or "").lower()
    if parsed.port:
        host += ":%d" % parsed.port
    raw = json.dumps([workflow_id, host, parsed.path or "/", title,
                      sorted(set(x.strip() for x in control_labels if x and x.strip())),
                      phase, step_index], ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _load() -> dict:
    """Read valid cache records, returning an empty mapping for missing or damaged files."""
    try:
        data = json.loads(CACHE_FILE.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return {}


def _save(data: dict) -> None:
    """Atomically write cache data; cache I/O failures must not stop browser automation."""
    temp = CACHE_FILE.with_suffix(CACHE_FILE.suffix + ".tmp")
    try:
        CACHE_FILE.parent.mkdir(parents=True, exist_ok=True)
        temp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
        temp.replace(CACHE_FILE)
    except OSError:
        try:
            temp.unlink(missing_ok=True)
        except OSError:
            pass


def _clean_plan(actions: list[dict]) -> list[dict]:
    """Keep only action/target metadata, excluding text, URL, values, and provider reasoning."""
    clean = []
    for item in actions:
        if not isinstance(item, dict) or not isinstance(item.get("action"), str):
            continue
        plan = {"action": item["action"]}
        target = item.get("target_index")
        if target is None or (type(target) is int and target >= 0):
            plan["target_index"] = target
        signature = item.get("target_signature")
        if isinstance(signature, dict):
            plan["target_signature"] = {k: signature[k] for k in SIGNATURE_FIELDS if k in signature}
        clean.append(plan)
    return clean


def target_signature(element: dict) -> dict:
    """Return non-value DOM identity fields used to reject a cached target that moved or changed."""
    return {key: element.get(key) for key in SIGNATURE_FIELDS}


def get_plan(key: str) -> list[dict] | None:
    """Return an unexpired action plan, or remove and miss an expired/malformed entry."""
    data = _load()
    entry = data.get(key)
    if not isinstance(entry, dict):
        return None
    expires = entry.get("expires_at")
    actions = entry.get("actions")
    if not isinstance(expires, (int, float)) or expires <= time.time() or not isinstance(actions, list):
        drop_plan(key)
        return None
    clean = _clean_plan(actions)
    return clean or None


def put_plan(key: str, actions: list[dict]) -> None:
    """Store a sanitized planner result with a seven-day expiry."""
    clean = _clean_plan(actions)
    if not clean:
        return
    now = time.time()
    data = {k: v for k, v in _load().items()
            if isinstance(v, dict) and isinstance(v.get("expires_at"), (int, float)) and v["expires_at"] > now}
    data[key] = {"expires_at": now + CACHE_TTL_SECONDS, "actions": clean}
    _save(data)


def drop_plan(key: str) -> None:
    """Delete a stale or failed plan so the next pass asks the planner again."""
    data = _load()
    if key in data:
        del data[key]
        _save(data)
