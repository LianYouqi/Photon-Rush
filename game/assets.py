"""Finds files under assets/. Paths are built from the project root, so the game
finds its files no matter which folder it is launched from.

Every lookup returns None when the file is missing, so a missing asset never
crashes the game.
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"

SOUND_EXTS = (".wav", ".ogg", ".mp3")
MUSIC_EXTS = (".ogg", ".mp3", ".wav")


def asset_path(*parts) -> Path:
    return ASSETS.joinpath(*parts)


def _find(folder, name, exts):
    for ext in exts:
        path = ASSETS / folder / (name + ext)
        if path.is_file():
            return path
    return None


def find_sound(name):
    """assets/sounds/<name>.wav|ogg|mp3, or None."""
    return _find("sounds", name, SOUND_EXTS)


def find_sounds(name):
    """Every version of a sound: <name>.wav|ogg|mp3 plus numbered variants <name>_1, <name>_2, ...
    (in order, stopping at the first missing number). Empty list if there are none."""
    paths = [path for path in [find_sound(name)] if path is not None]
    n = 1
    while (path := find_sound(f"{name}_{n}")) is not None:
        paths.append(path)
        n += 1
    return paths


def find_music(name):
    """assets/music/<name>.ogg|mp3|wav, or None."""
    return _find("music", name, MUSIC_EXTS)


def find_font(name):
    """assets/fonts/<name>.ttf|otf, or None."""
    return _find("fonts", name, (".ttf", ".otf"))
