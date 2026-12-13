"""Sound effects and music. Reacts to the events the simulation emits
(see Game.events), so game rules never contain any audio code.

If the audio device is unavailable or a file is missing, the affected sound
is skipped and the game carries on silently.
"""

import random
import time

import pygame

from . import assets
from . import config as C

# event name -> sound file name (assets/sounds/<name>.wav). Numbered variants (<name>_1, <name>_2,
# ...) are loaded too, and each play picks one of them at random.
EVENT_SOUNDS = {
    "shot": "shot",
    "target": "target_pop",
    "ability": "power_up",
    "round_start": "countdown",
    "round_end": "round_end",
}

# A streak plays streak_<multiplier> (e.g. streak_3) and a milestone milestone_<score> (e.g.
# milestone_10000), falling back to streak_up / milestone. Both lean toward the player's side.
# A target hit plays target_<kind> (e.g. target_small_1..3) if that exists, otherwise target_pop.

# ability name -> an extra sound for picking up that ability, played on top of "power_up"
ABILITY_SOUNDS = {"ricochet": "ricochet_crack"}

# game phase -> music file name (assets/music/<name>.ogg)
PHASE_MUSIC = {"ready": "menu", "over": "menu", "playing": "round"}


class AudioManager:
    def __init__(self):
        self.enabled = False
        self.muted = False
        self._sounds = {}        # name -> list of pygame Sounds (empty if missing/unloadable)
        self._music_name = None
        self._next_track = None  # (path, when, seconds into it): plays once the old track has faded out
        self._phase = None
        try:
            # Small buffer keeps sound latency low (the game is about immediate feedback).
            pygame.mixer.quit()
            pygame.mixer.init(frequency=44100, size=-16, channels=2, buffer=256)
            self.enabled = True
        except pygame.error as exc:
            print(f"Audio disabled: {exc}")

    # ---- sound effects -------------------------------------------------
    def _variants(self, name):
        if name not in self._sounds:
            sounds = []
            for path in assets.find_sounds(name):
                try:
                    sounds.append(pygame.mixer.Sound(str(path)))
                except pygame.error as exc:
                    print(f"Could not load sound {path.name}: {exc}")
            self._sounds[name] = sounds
        return self._sounds[name]

    def play(self, name, pan=0.0):
        """Play a sound (a random one of its variants). pan: -1 = left speaker, 0 = both, 1 = right."""
        if not self.enabled or self.muted:
            return
        sounds = self._variants(name)
        if sounds:
            sound = random.choice(sounds)
            boost = next((b for prefix, b in C.SOUND_BOOST.items() if name.startswith(prefix)), 1.0)
            sound.set_volume(min(1.0, C.SFX_VOLUME * boost))
            channel = sound.play()
            if channel is not None and pan:
                channel.set_volume(1 - max(0.0, pan), 1 + min(0.0, pan))

    def _first(self, *names):
        """The first of these sound names that has a file, or None."""
        return next((n for n in names if self._variants(n)), None)

    @staticmethod
    def _pan(idx, players):
        """Where player idx's sounds sit: spread from left to right in player order."""
        if players < 2:
            return 0.0
        return (-1 + 2 * idx / (players - 1)) * max(0.0, min(1.0, C.SOUND_PAN))

    def handle(self, events, players=1):
        """Play the sound for each game event (events are tuples starting with a name).
        players: how many are playing, so streak and milestone sounds can lean to their side."""
        for event in events:
            if event[0] == "streak_up":
                name = self._first(f"streak_{event[2]}", "streak_up")
                if name:
                    self.play(name, self._pan(event[1], players))
                continue
            if event[0] == "streak_lost":
                name = self._first("streak_lost")
                if name:
                    self.play(name, self._pan(event[1], players))
                continue
            if event[0] == "milestone":
                name = self._first(f"milestone_{event[2]}", "milestone")
                if name:
                    self.play(name, self._pan(event[1], players))
                continue
            name = EVENT_SOUNDS.get(event[0])
            if event[0] == "target" and len(event) > 6 and self._variants(f"target_{event[6]}"):
                name = f"target_{event[6]}"     # this target type has its own sounds
            if name:
                self.play(name)
            if event[0] == "ability" and event[2] in ABILITY_SOUNDS:
                self.play(ABILITY_SOUNDS[event[2]])

    # ---- music ---------------------------------------------------------
    def play_music(self, name, start=0.0):
        """Switch to the named track, looping, beginning `start` seconds in. The old track fades out
        over MUSIC_FADE_SECONDS, then the new one fades in over the same time. With no file for
        the name, it just fades out. Already playing that track: it carries on where it is."""
        if not self.enabled or name == self._music_name:
            return
        self._music_name = name
        fade = max(0.0, C.MUSIC_FADE_SECONDS)
        path = assets.find_music(name) if name else None
        self._next_track = None
        if pygame.mixer.music.get_busy() and fade > 0:
            pygame.mixer.music.fadeout(int(fade * 1000))   # does not block: the game keeps running
            if path is not None:   # start the new track once the old one has faded (see update)
                self._next_track = (path, time.perf_counter() + fade, start)
            return
        pygame.mixer.music.stop()
        if path is not None:
            self._start_track(path, fade, start)

    def _start_track(self, path, fade, start=0.0):
        try:
            pygame.mixer.music.load(str(path))
            pygame.mixer.music.set_volume(0.0 if self.muted else C.MUSIC_VOLUME)
            try:
                pygame.mixer.music.play(-1, start=start, fade_ms=int(fade * 1000))
            except pygame.error:   # a format that can't seek: play from the beginning instead
                pygame.mixer.music.play(-1, fade_ms=int(fade * 1000))
        except pygame.error as exc:
            print(f"Could not play music {path.name}: {exc}")

    def update(self, game):
        """Switch music when the game phase changes, and start a track that is waiting for the
        previous one to finish fading out."""
        if game.phase != self._phase:
            self._phase = game.phase
            start = C.RESULTS_MUSIC_START if game.phase == "over" else 0.0
            self.play_music(PHASE_MUSIC.get(game.phase), max(0.0, start))
        if self._next_track and time.perf_counter() >= self._next_track[1]:
            path, _, start = self._next_track
            self._next_track = None
            self._start_track(path, max(0.0, C.MUSIC_FADE_SECONDS), start)

    def set_paused(self, paused):
        """Freeze every playing sound and the music where they are, or carry on from there."""
        if not self.enabled:
            return
        if paused:
            pygame.mixer.pause()
            pygame.mixer.music.pause()
        else:
            pygame.mixer.unpause()
            pygame.mixer.music.unpause()

    def toggle_mute(self):
        self.muted = not self.muted
        if self.enabled:
            pygame.mixer.music.set_volume(0.0 if self.muted else C.MUSIC_VOLUME)
            if self.muted:
                pygame.mixer.stop()

    def close(self):
        if self.enabled:
            pygame.mixer.music.stop()
            pygame.mixer.quit()
            self.enabled = False
