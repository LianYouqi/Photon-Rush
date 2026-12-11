"""Scores, saved in leaderboard.json at the project root.

EVERY player's result is kept (the full history of each game mode, best first); the screen
shows the top LEADERBOARD_SIZE. No pygame here, so it can be tested on its own. A missing or
damaged file just means an empty leaderboard; it is never allowed to crash the game.
"""

import json
from datetime import datetime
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
        self.size = size or C.LEADERBOARD_SIZE     # how many the screen shows
        self.boards = self._load()      # mode name -> every entry ever saved, best first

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
                boards[mode] = sorted(good, key=lambda e: -e["score"])
        return boards

    def save(self):
        try:
            self.path.write_text(json.dumps(self.boards, indent=2), encoding="utf-8")
        except OSError as exc:
            print(f"Could not save the leaderboard: {exc}")

    def all(self, mode):
        """Every saved result for a mode, best first."""
        return self.boards.get(mode, [])

    def top(self, mode):
        """The entries the screen shows: the best `size`."""
        return self.all(mode)[: self.size]

    def rank(self, mode, entry):
        """1 for the best score of the mode, and so on."""
        return next((i + 1 for i, e in enumerate(self.all(mode)) if e is entry), 0)

    def add(self, mode, name, score, **stats):
        """Save a result (every result is kept) and return its entry. `stats` are extra numbers
        to keep with it, e.g. targets, shots, accuracy, best_streak. A tie goes below the
        scores already there."""
        entry = {"name": name, "score": int(score), **{k: int(v) for k, v in stats.items()},
                 "date": datetime.now().strftime("%Y-%m-%d %H:%M")}
        entries = self.boards.setdefault(mode, [])
        at = next((i for i, e in enumerate(entries) if score > e["score"]), len(entries))
        entries.insert(at, entry)
        self.save()
        return entry

    def rename(self, entry, name):
        """Change the name on a saved entry (after the player types initials) and save."""
        entry["name"] = name
        self.save()
