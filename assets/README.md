# Assets

Drop files in the folders below using these names and the game picks them up
automatically. Anything missing is simply skipped (the game stays silent / uses
its built-in look), so you can add files one at a time.

## sounds/  (short effects, `.wav` recommended for lowest latency; `.ogg` also works)

| File name | Plays when |
|---|---|
| `shot` | a blaster fires |
| `target_pop` | a target is hit |
| `countdown` | a round starts |
| `round_end` | the timer reaches zero |
| `power_up` | an ability target is hit |
| `ricochet_crack` | a ricochet target is hit (on top of `power_up`) |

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
