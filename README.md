# claude-usage

Lets Claude Code agents read how much of your subscription limits is used, and be woken when
usage reaches a percentage you choose.

It only measures and reports. It never blocks, pauses or stops a session, denies a tool call, or
tells an agent what to do. It makes no network requests and doesn't read credentials
(only the one-line installer downloads something: this repo).

This is an unofficial tool, not made or supported by Anthropic.

```
$ claude-usage
5h: 62% used, resets 18:40 (in 1h 23m), confirmed 12s ago
7d: 31% used, resets Tue 29 Dec 13:00 (in 4d 19h), confirmed 12s ago
```

## Install

Needs macOS or Linux, Python 3.9 or later, and Claude Code signed in with a Pro, Max, Team or
similar claude.ai plan. There is nothing else to install.

```sh
curl -fsSL https://raw.githubusercontent.com/aron98/claude-usage/main/install.sh | bash
```

It shows the change to your Claude Code settings and asks before making it. To only see the change,
or to pass other [install options](#commands), put them after `bash -s --`:

```sh
curl -fsSL https://raw.githubusercontent.com/aron98/claude-usage/main/install.sh | bash -s -- --dry-run
```

Or from a clone, for example to read the code first:

```sh
git clone https://github.com/aron98/claude-usage.git
claude-usage/bin/claude-usage install
```

Then run `claude-usage`. It has numbers after the next response in any open session. If the command
isn't found, add `~/.local/bin` to your `PATH`.

**If an agent installs it for you:** it should show you the output with `--dry-run`, get your OK,
and only then run it with `--yes`, because the command can't ask you by itself there.

The installer:

- changes only the `statusLine` key in `~/.claude/settings.json`, after a backup
- wraps an existing status line: it keeps running and shows above the usage line. Its `padding`,
  `refreshInterval` and other options stay
- copies the program to `~/.claude/claude-usage/app`, so a clone can be moved or deleted
- links the skill as `~/.claude/skills/claude-usage` (`--no-skill` to leave it out)
- links the command as `~/.local/bin/claude-usage` (`--bin-dir DIR` or `--no-link` to change that)

Open sessions pick up the change on their own. To update, run the same line again.

`claude-usage uninstall` puts the previous status line back. If the settings file hasn't changed
since the install, it is restored byte for byte. Otherwise only `statusLine` is changed. Backups
stay in `~/.claude/claude-usage/backups`. They are copies of your settings, so treat them as
private if your settings hold secrets.

If the line doesn't appear: a `statusLine` in a project's or your organization's settings takes
precedence over yours, `disableAllHooks` turns status lines off, and an untrusted folder shows none.

## For agents

`install` adds a [skill](skills/claude-usage/SKILL.md), so Claude knows how to use the tool in every
session. Just say, for example, "wind down the implementers at 80%", or type `/claude-usage`.

Claude Code may ask for permission the first time, because the skill pre-approves the reading
commands (`claude-usage`, `--json` and `wait`, never `install`). For unattended runs, allow
`Skill(claude-usage)`.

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
| `claude-usage install` | See above. Options: `--dry-run`, `--yes`, `--refresh-interval SECONDS`, `--bin-dir DIR`, `--no-link`, `--no-skill` |
| `claude-usage uninstall` | See above. Options: `--dry-run`, `--yes` |
| `claude-usage statusline` | The status line command. Claude Code runs it |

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
| 1 | Error, or you declined an install or uninstall |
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
  "refresh_interval": 10,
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
- `refresh_interval` (seconds) is written into Claude Code's settings, so run `install` again after
  changing it. If your status line already had a `refreshInterval`, that one is kept unless you
  pass `--refresh-interval`.
- `"show": false` collects without displaying. A wrapped status line still shows.
- `segments`: a segment is left out while its window has no data. Placeholders, also with `7d_`:
  `{5h_pct}`, `{5h_reset}` (time), `{5h_left}` (time until then), `{5h_age}` (since confirmed),
  `{5h_stale}` (the stale mark).
- Colours: `black`, `red`, `green`, `yellow`, `blue`, `magenta`, `cyan`, `white`, `gray`, `dim`,
  `bold`, or a code such as `"1;31"`. `warn_at` and `alert_at` only choose the colour.
- The `statusline` command takes `--show`, `--hide`, `--color`, `--no-color`, `--segment TEXT`
  (repeatable) and `--separator TEXT`.

Percentages are shown rounded down, so 79.9 shows as 79%. `wait` and the JSON use the exact number.

## How it works, and what it can't know

Claude Code passes the limits to the [status line command](https://code.claude.com/docs/en/statusline)
only. Each session knows just the numbers from its own last response. Checked on Claude Code 2.1.358:

- A timed run repeats the session's last numbers. It is no sign that they are current.
- `cost.total_api_duration_ms` grows with every response, including those of background subagents
  while the main session is idle. The timer is what lets the tool see these.
- The numbers can be there right after start-up, before any response. Their age is unknown.

So the state file, `~/.claude/claude-usage/state.json`, keeps one record per session. A reading
counts as confirmed when that API time grew or a number changed while the session was running. Then:

1. The later window wins.
2. Within one window the higher percentage wins, because usage only grows. An idle session can't
   hide the numbers of a busy one.
3. A reading is dropped when another session has had a response more than 15 minutes later. That
   way a limit that was really lowered, for example by a plan change, shows up.

Limits of this approach:

- **Only sessions with a status line report.** `claude -p` and Agent SDK runs don't. Their usage
  shows up with the next response of an interactive session. The same goes for claude.ai and
  other computers.
- **The status line pauses while a dialog is open**, for example a permission prompt.
- `confirmed_at` is when the tool noticed the response, up to one refresh interval later.
- **Accounts:** data is kept per config directory (`CLAUDE_CONFIG_DIR`), which is how Claude Code
  [separates accounts](https://code.claude.com/docs/en/authentication#log-in-with-multiple-accounts).
  If you switch accounts with `/login` inside one directory, the old account's numbers can show for
  up to 15 minutes after the new one's first response.

### A possible better source

Claude Code [mods](https://code.claude.com/docs/en/plugins/mods/overview) get a `session.measure`
event with the same limits after each turn and whenever a window moves by a whole point. It needs
no timer, and mods also run in `claude -p` and the Agent SDK, so it should close the first gap
above (not tested). It isn't built here, because a mod is a plugin running inside Claude Code with
your permissions, which is a bigger step than a status line.

## Development

`tests/run.sh` runs all tests in temporary folders. `PYTHON=/usr/bin/python3 tests/run.sh` picks
another Python.

It is written in Python because the standard library has everything needed: file locks, atomic
renames, JSON and time zones, the same on macOS and Linux. Bash would need `jq` and has no
file locks on macOS. Go would need a build. A status line run takes about 10 ms with Homebrew's
Python and 40 ms with Apple's.

## License

[MIT](LICENSE)
