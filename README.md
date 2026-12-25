# claude-usage

Lets Claude Code agents read how much of your subscription limits is used, and be woken when
usage reaches a percentage you choose.

It only measures and reports. It never blocks, pauses or stops a session, denies a tool call, or
tells an agent what to do. It makes no network requests and doesn't read credentials.

This is an unofficial tool, not made or supported by Anthropic.

```
$ claude-usage
5h: 62% used, resets 18:40 (in 1h 23m), confirmed 12s ago
7d: 31% used, resets Tue 29 Dec 13:00 (in 4d 19h), confirmed 12s ago
```

## Install

```sh
claude plugin install usage-watch --marketplace aron98/claude-usage
```

Or type `/plugin install usage-watch --marketplace aron98/claude-usage` in a session. In sessions
that are already open, run `/reload-plugins`.

Needs macOS or Linux, Claude Code 2.1.287 or later signed in with a Pro, Max, Team or similar
claude.ai plan, and Python 3.9 or later as `python3`.

The plugin has three parts:

- a [mod](https://code.claude.com/docs/en/plugins/mods/overview) that saves the usage after every
  model response and shows it in the terminal, below your own status line if you have one
- the `claude-usage` command, for Claude's Bash tool
- a skill that tells Claude how to use the command

A mod runs inside Claude Code with your permissions, so look before you install. This one is a
[single short file](hooks/register.js), and `claude plugin validate` on a clone lists all it hooks
and calls. The only program it starts is the plugin's own `claude-usage`.

| To | Run |
|---|---|
| Update | `claude plugin marketplace update aron98`, then `claude plugin update usage-watch@aron98` |
| Remove | `claude plugin uninstall usage-watch@aron98` |
| Use the command in your own terminal too | `ln -s ~/.claude/plugins/marketplaces/aron98/bin/claude-usage ~/.local/bin/` |

The collected numbers stay in `~/.claude/claude-usage`, which you can delete.

**Coming from version 1** (installed with `curl` or `claude-usage install`)? Run
`~/.local/bin/claude-usage uninstall` first. It restores your previous status line.

## For agents

The [skill](skills/usage/SKILL.md) tells Claude how to use the tool. Just say, for example, "wind
down the implementers at 80%", or type `/usage-watch:usage`.

Claude Code may ask for permission the first time, because the skill pre-approves the tool's
commands. For unattended runs, allow `Skill(usage-watch:usage)`.

For agents that don't load your skills, paste this into their instructions:

> **Subscription usage.** `claude-usage` prints how much of the 5-hour and 7-day limits is used,
> for the whole account. `claude-usage --json` gives the same as JSON: read
> `.windows["5h"].used_percentage`, and check `.windows["5h"].stale`. If `stale` is true, real
> usage may be higher.
>
> To be woken at a percentage, run this with the Bash tool and `run_in_background: true`, then
> carry on. You are notified when it exits:
>
> ```
> claude-usage wait --at 80
> ```
>
> Add `--window 7d` for the weekly limit. To be woken when the window resets, run
> `claude-usage wait --reset`. The exit code says what happened: 0 = percentage reached,
> 3 = window has reset, 4 = `--timeout` passed, 5 = no usable data, so usage is unknown.
> Codes 3, 4 and 5 are normal outcomes, not failures. After 4 or 5, start the command again
> if you still need it.
>
> The numbers are information only. What to do at a percentage is up to your instructions.

## Commands

| Command | Does |
|---|---|
| `claude-usage` | Readable summary |
| `claude-usage --json` | [JSON report](#json) |
| `claude-usage wait --at 80` | Blocks until the window is at 80% or more. Returns at once if it already is |
| `claude-usage wait --reset` | Blocks until the window has reset. Returns at once if the last known window is over |

Options for `wait`: `--window 5h|7d`, `--timeout DURATION`, `--give-up-after DURATION`,
`--poll DURATION`, `--json`. Durations look like `90s`, `15m`, `1h30m`, `2d`; a plain number is
seconds. `--config FILE` and `--config-dir DIR` work with every command.

`wait --at` continues into the next window if the current one resets first. It exits with 5 when
no response has confirmed a reading for 30 minutes (`--give-up-after`), counted from its start at
the earliest. `wait --reset` does that only while no reset time is known, because a known one needs
no new readings.

In unattended sessions (`claude -p`, the Agent SDK, cloud), Claude Code itself
[stops background commands](https://code.claude.com/docs/en/tools-reference#time-limit-for-background-commands)
after 30 minutes by default. Interactive local sessions have no such limit.

### Exit codes

| Code | Meaning |
|---|---|
| 0 | Success. For `wait --at`: the percentage is reached |
| 1 | Error |
| 2 | Wrong arguments |
| 3 | `wait --reset`: the window has reset |
| 4 | `wait`: `--timeout` passed |
| 5 | No usable data. For `claude-usage` and `--json`: neither window has a current reading |
| 130 | Interrupted with Ctrl+C |

### JSON

`claude-usage --json` returns `version` (1), `checked_at`, `checked_at_iso`, `config_dir`, and
`windows` with the keys `5h` and `7d`. Each window has:

| Field | Meaning |
|---|---|
| `status` | `ok`; `reset`: the last known window is over and nothing newer is known; `unknown`: never reported |
| `used_percentage` | 0–100, or `null` unless `status` is `ok` |
| `resets_at` | When the window resets, or did (Unix seconds) |
| `confirmed_at` | When a real response last confirmed this window (Unix seconds). `null` if that isn't known |
| `age_seconds` | Seconds since `confirmed_at` |
| `stale` | `true` if not confirmed within `stale_after`, if `confirmed_at` is `null`, or if `status` isn't `ok` |

`resets_at_iso` and `confirmed_at_iso` hold the same times as text in UTC.

`claude-usage wait --json` returns `result` (`reached`, `reset`, `timeout` or `no-data`),
`window`, `threshold`, `checked_at`, and `reading` with the fields above.

## Configuration

Optional: `~/.config/claude-usage/config.json` (or under `$XDG_CONFIG_HOME`, or the file named by
`$CLAUDE_USAGE_CONFIG`). Give only what you want to change. Flags override the file. A bad value is
reported and its default used. These are the defaults:

```json
{
  "window": "5h",
  "threshold": 80,
  "stale_after": "15m",
  "give_up_after": "30m",
  "statusline": {
    "show": true,
    "segments": ["5h {5h_pct}%{5h_stale} (resets {5h_reset})", "7d {7d_pct}%{7d_stale}"],
    "separator": " · ",
    "stale_mark": "?",
    "no_data": "usage: no data yet",
    "color": true,
    "warn_at": 60,
    "alert_at": 80,
    "colors": { "normal": "", "warn": "yellow", "alert": "red", "stale": "dim" }
  }
}
```

- `window` and `threshold` are what `wait` uses without `--window` and `--at`.
- `"show": false` collects without displaying.
- `segments`: a segment is left out while its window has no data. Placeholders, also with `7d_`:
  `{5h_pct}`, `{5h_reset}` (time), `{5h_left}` (time until then), `{5h_age}` (since confirmed),
  `{5h_stale}` (the stale mark).
- Colours: `black`, `red`, `green`, `yellow`, `blue`, `magenta`, `cyan`, `white`, `gray`, `dim`,
  `bold`, or a code such as `"1;31"`. `warn_at` and `alert_at` only choose the colour.

Percentages are shown rounded down, so 79.9 shows as 79%. `wait` and the JSON use the exact number.

## How it works, and what it can't know

After each model request, a subagent's too, the mod reads the usage that Claude Code got with the
response ([`$.session.usage()`](https://code.claude.com/docs/en/plugins/mods/api)) and gives it to
`claude-usage record`. That is what "confirmed" means. Checked on Claude Code 2.1.358:

- The numbers can be there right after launch, before any response. Their age is unknown, so they
  don't count as confirmed.
- Readings keep coming while a permission dialog is open.
- Sessions started with `claude -p` or the Agent SDK report too.

The file `~/.claude/claude-usage/usage.json` keeps one record per session:

1. The later window wins.
2. Within one window the higher percentage wins, because usage only grows and responses overlap.
3. A reading is dropped when another session has had a response more than 15 minutes later. That
   way a limit that was really lowered, for example by a plan change, shows up.

Limits of this approach:

- **Only sessions with the plugin report.** Usage from claude.ai and other computers shows up with
  the next response here.
- **Mods can be turned off:** by `disableAllHooks`, `--safe-mode`, `--bare`, or an organization's
  policy. Then nothing is collected.
- The line is drawn in the terminal only, not in the desktop app or VS Code.
- **Accounts:** data is kept per config directory (`CLAUDE_CONFIG_DIR`), which is how Claude Code
  [separates accounts](https://code.claude.com/docs/en/authentication#log-in-with-multiple-accounts).
  If you switch accounts with `/login` inside one directory, the old account's numbers can show for
  up to 15 minutes after the new one's first response.

Version 1 collected the numbers with a status line command. That needed a timer, changed your
settings, paused while a dialog was open and missed `claude -p`.

## Development

- `tests/run.sh` tests the command in temporary folders. `PYTHON=/usr/bin/python3 tests/run.sh`
  picks another Python.
- `claude plugin test .` tests the mod, without a session or an account.
- `claude --plugin-dir .` starts a session with your working copy.

The command is written in Python because the standard library has everything needed: file locks,
atomic renames, JSON and time zones, the same on macOS and Linux.

## License

[MIT](LICENSE)
