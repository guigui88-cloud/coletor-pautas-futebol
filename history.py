"""Controle de histórico local para nunca repetir pautas entre dias."""

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List

from config import HISTORY_FILE, HISTORY_TTL_DAYS
from http_utils import are_similar_titles, normalize_text


class HistoryManager:
    def __init__(self, path: Path = HISTORY_FILE):
        self.path = path
        self.entries: List[Dict[str, str]] = []
        self._load()

    def _load(self) -> None:
        if not self.path.exists():
            self.entries = []
            return
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            raw_entries = data.get("entries", []) if isinstance(data, dict) else []
        except Exception:
            raw_entries = []

        cutoff = datetime.now(timezone.utc) - timedelta(days=HISTORY_TTL_DAYS)
        kept = []
        for entry in raw_entries:
            ts = entry.get("date", "")
            try:
                dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=timezone.utc)
                if dt >= cutoff:
                    kept.append(entry)
            except Exception:
                kept.append(entry)
        self.entries = kept

    def is_seen(self, url: str = "", title: str = "", fingerprint: str = "") -> bool:
        norm_url = (url or "").strip().lower()
        norm_fp = normalize_text(fingerprint) if fingerprint else ""

        for entry in self.entries:
            if norm_fp and entry.get("fingerprint") == norm_fp:
                return True
            if norm_url and entry.get("url") == norm_url:
                return True
            if title and entry.get("title") and are_similar_titles(title, entry["title"]):
                return True
        return False

    def mark_seen(self, url: str = "", title: str = "", fingerprint: str = "", block: str = "") -> None:
        now = datetime.now(timezone.utc).isoformat()
        self.entries.append({
            "date": now,
            "block": block,
            "url": (url or "").strip().lower(),
            "title": (title or "").strip(),
            "fingerprint": normalize_text(fingerprint) if fingerprint else "",
        })

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload: Dict[str, Any] = {
            "updated_at": datetime.now(timezone.utc).isoformat(),
            "count": len(self.entries),
            "entries": self.entries,
        }
        self.path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
