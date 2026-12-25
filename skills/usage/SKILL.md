---
name: usage
description: Read how much of the Claude subscription limits (5-hour and 7-day windows) is used, and get woken when usage reaches a percentage or a window resets. Use when the user asks about remaining usage or limits, or ties work to them, such as "wind down the agents at 80%", "stop starting new work when we are near the limit" or "continue after the reset".
allowed-tools: Bash(claude-usage), Bash(claude-usage --json), Bash(claude-usage wait *)
---

# Claude subscription usage

`claude-usage` only measures and reports. The numbers cover the whole account, not one session.
What to do at a percentage comes from the user. If they gave no instruction, report the numbers
and carry on. Reaching 100% isn't always a hard stop, because the account may have usage credits.

Run the commands as written, one per call. Pipes, redirects and `||` can trigger a permission
prompt.

## Read it now

- `claude-usage`: readable summary
- `claude-usage --json`: for each of `.windows["5h"]` and `.windows["7d"]`:
  - `used_percentage`: `null` unless `status` is `ok`
  - `resets_at`: Unix seconds
  - `stale`: `true` means no recent response confirmed the number, so real usage may be higher.
    Say so when you report it

## Be woken

Run it with the Bash tool and `run_in_background: true`, then carry on with other work. You are
notified when it exits, so don't poll it or wait in the foreground.

- `claude-usage wait --at 80`: when the 5-hour window reaches 80%. If it already has, the command
  exits at once
- `claude-usage wait --at 80 --window 7d`: the same for the weekly window
- `claude-usage wait --reset`: when the window has reset
- `--timeout 2h` limits the wait

The exit code says what happened. Codes 3, 4 and 5 are normal outcomes, not failures:

| Code | Meaning | Next |
|---|---|---|
| 0 | The percentage is reached | Do what the user asked for at this point |
| 3 | The window has reset | The same |
| 4 | `--timeout` passed | Start it again if it's still needed |
| 5 | No usable data | Usage is unknown, not low. Start it again if it's still needed. If it keeps happening, tell the user |

For several percentages, start one `wait` for each. A `wait` ends when it fires, so start a new one
to watch the next window.

## If it doesn't work

- **Command not found:** the command comes with the `usage-watch` plugin and is on the `PATH` of the
  Bash tool only. If it's missing, the plugin isn't loaded in this session. Point the user to
  https://github.com/aron98/claude-usage and don't install it unasked.
- **"no reading yet":** numbers arrive with the next model response in any session that has the
  plugin loaded. If none come, mods may be turned off (`disableAllHooks`, `--safe-mode`, or an
  organization's policy), or the session isn't signed in with a subscription.
- Don't look for the numbers elsewhere, such as in credentials or undocumented endpoints.
