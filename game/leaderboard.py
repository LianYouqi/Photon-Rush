"""High scores, saved in leaderboard.json at the project root (one top list per game mode).

No pygame here, so it can be tested on its own. A missing or damaged file just means an
empty leaderboard; it is never allowed to crash the game.
"""

import json
from datetime import date
from pathlib import Path

from . import config as C

FILE = Path(__file__).resolve().parent.parent / "leaderboard.json"
NAME_CHARS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"


def clean_name(text, fallback):
    """Upper-case letters and digits only, at most LEADERBOARD_NAME_LEN; `fallback` if empty."""
    name = "".join(c for c in text.upper() if c in NAME_CHARS)[: C.LEADERBOARD_NAME_LEN]
    return name or fallback


class Leaderboard:
    def __init__(self, path=FILE, size=None):
        self.path = Path(path)
        self.size = size or C.LEADERBOARD_SIZE
        self.boards = self._load()      # mode name -> list of entries, best first

    def _load(self):
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        if not isinstance(data, dict):
            return {}
        boards = {}
        for mode, entries in data.items():
            if isinstance(entries, list):
                good = [e for e in entries
                        if isinstance(e, dict) and isinstance(e.get("score"), int) and isinstance(e.get("name"), str)]
                boards[mode] = sorted(good, key=lambda e: -e["score"])[: self.size]
        return boards

    def save(self):
        try:
            self.path.write_text(json.dumps(self.boards, indent=2), encoding="utf-8")
        except OSError as exc:
            print(f"Could not save the leaderboard: {exc}")

    def top(self, mode):
        """The entries for a mode, best first (at most `size`)."""
        return self.boards.get(mode, [])

    def qualifies(self, mode, score):
        """Would this score get onto the mode's list? (A score of 0 never does.)"""
        entries = self.top(mode)
        return score > 0 and (len(entries) < self.size or score > entries[-1]["score"])

    def add(self, mode, name, score, targets=0, accuracy=0):
        """Add a score and save. Returns the new entry (the dict stored in the list), or None if
        it did not make the list. A tie goes below the scores already there."""
        if not self.qualifies(mode, score):
            return None
        entry = {"name": name, "score": int(score), "targets": int(targets),
                 "accuracy": int(accuracy), "date": date.today().isoformat()}
        entries = self.boards.setdefault(mode, [])
        at = next((i for i, e in enumerate(entries) if score > e["score"]), len(entries))
        entries.insert(at, entry)
        del entries[self.size:]
        self.save()
        return entry
