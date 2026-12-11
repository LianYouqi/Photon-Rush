"""Sound effects and music. Reacts to the events the simulation emits
(see Game.events), so game rules never contain any audio code.

If the audio device is unavailable or a file is missing, the affected sound
is skipped and the game carries on silently.
"""

import pygame

from . import assets
from . import config as C

# event name -> sound file name (assets/sounds/<name>.wav)
EVENT_SOUNDS = {
    "shot": "shot",
    "target": "target_pop",
    "ability": "power_up",
    "round_start": "countdown",
    "round_end": "round_end",
}

# game phase -> music file name (assets/music/<name>.ogg)
PHASE_MUSIC = {"ready": "menu", "over": "menu", "playing": "round"}


class AudioManager:
    def __init__(self):
        self.enabled = False
        self.muted = False
        self._sounds = {}        # name -> pygame Sound, or None if missing/unloadable
        self._music_name = None
        self._phase = None
        try:
            # Small buffer keeps sound latency low (the game is about immediate feedback).
            pygame.mixer.quit()
            pygame.mixer.init(frequency=44100, size=-16, channels=2, buffer=256)
            self.enabled = True
        except pygame.error as exc:
            print(f"Audio disabled: {exc}")

    # ---- sound effects -------------------------------------------------
    def _sound(self, name):
        if name not in self._sounds:
            sound = None
            path = assets.find_sound(name)
            if path is not None:
                try:
                    sound = pygame.mixer.Sound(str(path))
                except pygame.error as exc:
                    print(f"Could not load sound {path.name}: {exc}")
            self._sounds[name] = sound
        return self._sounds[name]

    def play(self, name):
        if not self.enabled or self.muted:
            return
        sound = self._sound(name)
        if sound is not None:
            sound.set_volume(C.SFX_VOLUME)
            sound.play()

    def handle(self, events):
        """Play the sound for each game event (events are tuples starting with a name)."""
        for event in events:
            name = EVENT_SOUNDS.get(event[0])
            if name:
                self.play(name)

    # ---- music ---------------------------------------------------------
    def play_music(self, name):
        """Switch to the named track, looping. The old track fades out and the new one fades in
        over MUSIC_FADE_SECONDS; with no file for the name (e.g. no round music), it just fades out."""
        if not self.enabled or name == self._music_name:
            return
        self._music_name = name
        fade_ms = max(0, int(C.MUSIC_FADE_SECONDS * 1000))
        path = assets.find_music(name) if name else None
        if path is None:
            if fade_ms:
                pygame.mixer.music.fadeout(fade_ms)   # does not block: the game keeps running
            else:
                pygame.mixer.music.stop()
            return
        try:
            pygame.mixer.music.load(str(path))
            pygame.mixer.music.set_volume(0.0 if self.muted else C.MUSIC_VOLUME)
            pygame.mixer.music.play(-1, fade_ms=fade_ms)
        except pygame.error as exc:
            print(f"Could not play music {path.name}: {exc}")

    def update(self, game):
        """Switch music when the game phase changes."""
        if game.phase != self._phase:
            self._phase = game.phase
            self.play_music(PHASE_MUSIC.get(game.phase))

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
