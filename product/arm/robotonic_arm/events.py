"""Persistent event log (requirement SR-13): every stop, torque-cap trip, servo fault, self-test and box firmware
version goes to product/arm/logs/events.jsonl, one JSON object per line, never overwritten. The box keeps its own
last 32 events in flash too (EVENTS command)."""

from __future__ import annotations

import json
import time
from pathlib import Path

from .config import LOG_DIR

PATH: Path = LOG_DIR / "events.jsonl"


def log_event(kind: str, **data) -> None:
    try:
        PATH.parent.mkdir(parents=True, exist_ok=True)
        with PATH.open("a") as f:
            f.write(json.dumps({"time": time.strftime("%Y-%m-%d %H:%M:%S"), "kind": kind, **data}, default=str) + "\n")
    except OSError:
        pass  # a full disk must not stop a stop


def read_events(path: Path | None = None) -> list[dict]:
    p = Path(path) if path else PATH
    return [json.loads(x) for x in p.read_text().splitlines() if x.strip()] if p.exists() else []
