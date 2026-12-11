"""Local, private, git-ignored state: plan working copies, applied state, audit log."""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent


def data_dir() -> Path:
    return Path(os.environ.get("NOUS_DATA_DIR", ROOT / "data"))


def plans_dir() -> Path:
    return data_dir() / "plans"


def _state_path(plan_id: str) -> Path:
    return data_dir() / "state" / "plans" / f"{plan_id}.json"


def load_plan_state(plan_id: str) -> dict[str, Any]:
    p = _state_path(plan_id)
    if not p.exists():
        return {"plan_id": plan_id, "events": {}}
    return json.loads(p.read_text(encoding="utf-8"))


def save_plan_state(plan_id: str, state: dict[str, Any]) -> None:
    p = _state_path(plan_id)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(p)


def append_log(kind: str, payload: dict[str, Any]) -> Path:
    ts = datetime.now(timezone.utc)
    p = data_dir() / "logs" / f"{kind}-{ts:%Y-%m}.jsonl"
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps({"ts": ts.isoformat(timespec="seconds"), **payload}, ensure_ascii=False) + "\n")
    return p
