"""Per-run persistence: events.jsonl, state.json, sessions.csv, answers.csv, ai_calls.jsonl (design-plan §9)."""

from __future__ import annotations

import csv
import json
import os
from datetime import datetime
from pathlib import Path
from typing import Any


def now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="milliseconds")


class RunStorage:
    def __init__(self, run_dir: str | Path):
        self.dir = Path(run_dir)
        self.dir.mkdir(parents=True, exist_ok=True)
        self._events = open(self.dir / "events.jsonl", "a", encoding="utf-8")
        self._ai = open(self.dir / "ai_calls.jsonl", "a", encoding="utf-8")

    def event(self, type_: str, **data: Any) -> None:
        rec = {"at": now_iso(), "type": type_, **data}
        self._events.write(json.dumps(rec, ensure_ascii=False) + "\n")
        self._events.flush()

    def ai_call(self, record: dict) -> None:
        """Everything about one `claude -p` call: prompt, full output, timing, cost, errors."""
        self._ai.write(json.dumps({"at": now_iso(), **record}, ensure_ascii=False) + "\n")
        self._ai.flush()

    def save_state(self, snapshot: dict) -> None:
        path = self.dir / "state.json"
        tmp = path.with_suffix(".json.tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(snapshot, f, ensure_ascii=False, indent=1)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)

    def append_csv(self, name: str, header: list[str], rows: list[list[Any]]) -> None:
        path = self.dir / name
        new = not path.exists()
        # utf-8-sig writes a BOM only at the start of a new file, so Excel reads Chinese correctly.
        with open(path, "a", encoding="utf-8-sig" if new else "utf-8", newline="") as f:
            w = csv.writer(f)
            if new:
                w.writerow(header)
            w.writerows(rows)

    def close(self) -> None:
        self._events.close()
        self._ai.close()


class NullStorage:
    """Storage that keeps nothing; used by tests."""

    def __init__(self) -> None:
        self.events: list[dict] = []
        self.snapshot: dict | None = None
        self.csv: dict[str, list[list[Any]]] = {}
        self.ai_calls: list[dict] = []

    def event(self, type_: str, **data: Any) -> None:
        self.events.append({"type": type_, **data})

    def ai_call(self, record: dict) -> None:
        self.ai_calls.append(record)

    def save_state(self, snapshot: dict) -> None:
        self.snapshot = snapshot

    def append_csv(self, name: str, header: list[str], rows: list[list[Any]]) -> None:
        self.csv.setdefault(name, []).extend(rows)

    def close(self) -> None:
        pass
