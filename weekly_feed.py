"""Serve the bundled snapshot while checking the project's weekly research feed."""
from datetime import datetime
import json
import logging
from pathlib import Path
import threading
import time

import requests

from scoring import MODEL_VERSION, MAX_QUOTE_DAYS, age_days, utcnow

SOURCE = "https://raw.githubusercontent.com/Thesis-dotom/ThesisRailway/main/data/recommendations.json"
MAX_BYTES = 8 * 1024 * 1024
_lock = threading.Lock()
_next_check = 0.0


def _download():
    with requests.get(SOURCE, stream=True, timeout=(3, 8), allow_redirects=False) as response:
        if response.status_code != 200:
            raise ValueError("Weekly snapshot unavailable")
        body = bytearray()
        for piece in response.iter_content(65536):
            if len(body) + len(piece) > MAX_BYTES:
                raise ValueError("Oversized snapshot")
            body.extend(piece)
    return json.loads(body)


def accept_update(raw, current, directory, now=None):
    """Rebuild the published results from dated inputs before replacing local files."""
    from refresh_recommendations import prepare_snapshot, atomic_write
    now = now or utcnow()
    if raw.get("model_version") != MODEL_VERSION or raw.get("universe") != current["universe"]:
        return False
    age = age_days(raw.get("generated_at"), now)
    if not 0 <= age <= MAX_QUOTE_DAYS or age >= age_days(current["generated_at"], now):
        return False
    stamp = datetime.fromisoformat(raw["generated_at"])
    if stamp.tzinfo is None or not isinstance(raw.get("reports"), dict):
        return False
    for row in raw["reports"].values():
        if row.get("eps_source_at") and not 0 <= age_days(row["eps_source_at"], stamp) <= 90:
            return False
    rebuilt = prepare_snapshot(raw["reports"], current["universe"], current, stamp)
    if rebuilt["id"] != raw.get("id") or rebuilt["complete_count"] != raw.get("complete_count"):
        return False
    for key in ("rankings", "recommendations"):
        if [r["symbol"] for r in rebuilt[key]] != [r["symbol"] for r in raw[key]]:
            return False
    if not 0 <= age_days(rebuilt.get("oldest_quote"), now) <= MAX_QUOTE_DAYS:
        return False
    for key in ("ttm_count", "matched_eps_count", "oldest_quote", "newest_quote"):
        if raw.get(key) != rebuilt.get(key):
            return False
    for expected, actual in zip(raw["rankings"], rebuilt["rankings"]):
        if any(expected.get(k) != actual.get(k) for k in ("quality", "opportunity", "combined", "screen_match")):
            return False
    path = Path(directory)
    atomic_write(path / "history" / (rebuilt["id"] + ".json"), rebuilt)
    atomic_write(path / "recommendations.json", rebuilt)
    return True


def _refresh(current, directory):
    try:
        accept_update(_download(), current, directory)
    except Exception:
        logging.getLogger(__name__).warning("Weekly feed check failed. Retaining the saved research.", exc_info=True)


def schedule_update(current, directory):
    """Keep network requests off the page response path."""
    global _next_check
    with _lock:
        if time.monotonic() < _next_check:
            return
        _next_check = time.monotonic() + 900
        threading.Thread(target=_refresh, args=(current, directory), daemon=True).start()
