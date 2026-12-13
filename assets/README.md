# Assets

Drop files in the folders below using these names and the game picks them up
automatically. Anything missing is simply skipped (the game stays silent / uses
its built-in look), so you can add files one at a time.

## sounds/  (short effects, `.wav` recommended for lowest latency; `.ogg` also works)

| File name | Plays when |
|---|---|
| `shot` | a blaster fires |
| `target_<type>` (e.g. `target_small_1`, `_2`, `_3`) | a target of that type is hit; falls back to `target_pop` |
| `target_pop` | a target is hit (when its type has no sounds of its own) |
| `countdown` | a round starts |
| `round_end` | the timer reaches zero |
| `power_up` | an ability target is hit |
| `ricochet_crack` | a ricochet target is hit (on top of `power_up`) |
| `streak_2`, `streak_3`, `streak_4` | a player's streak multiplier goes up to x2 / x3 / x4 (fallback: `streak_up`) |
| `streak_lost` | a player's streak multiplier is lost |
| `milestone_5000`, `milestone_10000`, `milestone_20000` | a player's score passes that value (fallback: `milestone`) |

Any sound can have several versions: name them `<name>_1`, `<name>_2`, and so on (no gaps
in the numbers), and each time it plays one of them is picked at random.

## music/  (`.ogg` recommended; `.mp3` and `.wav` also work)

| File name | Plays during |
|---|---|
| `menu` | start screen and game-over screen |
| `round` | a round in progress |

## fonts/ and images/

Reserved for a custom HUD font and any sprites or logo. Not used by the code yet.

## Licensing

Record the source and license of every file you did not make yourself in
`CREDITS.md`.
