# hansard

`hansard` is a [Cinch](https://cinch.systems/) tool that indexes what you typed
to Claude Code and Codex across all your machines so you can search for past
sessions.

```console
$ hansard find kettle bigger
2026-12-01 09:30  desk  ~/projects/tea  Size of the kettle
  > is our kettle too small?
  > ok, get a bigger one then
  cd /home/alex/projects/tea && claude --resume 0b9f6c1e-5a0e-4c8e-9d53-6f1f3a1f7a52
```

The last line is the command to resume the session, over `ssh` if it ran on
another machine.

## Logs

`hansard` only reads logs. Use something like `rsync` on a timer to copy them
onto one machine, with one directory per host:

- `~/claude-logs/HOST` for `~/.claude/projects`
- `~/codex-logs/HOST` for `~/.codex/sessions`

`hansard update` indexes new log entries into `~/.cache/hansard/index.db` (or
the path in `HANSARD_INDEX`). On my machine, indexing 22,000 sessions in 36 GB
of logs takes 37 seconds the first time. Incremental updates read only what was
appended to each file, and take 0.2 seconds when nothing has changed.

The index stores everything you typed, so only you can read the file. You can
delete it at any time, and the next `hansard update` rebuilds it.

`hansard update --archive` also indexes `~/zed-logs/HOST` for archived Zed
sessions converted to Claude Code's log format.

## Stale hosts

`hansard update` exits with status 1 and names any host that hasn't sent logs
for 7 days (configurable with `--stale-days`). After copying its logs, each host
should write a Unix timestamp (`date +%s`) to `~/claude-logs/HOST/.last-ship`.
Without `.last-ship`, `hansard` falls back to the end of that host's latest
session, so a week without a session looks the same as a failed copy.

If a host will be offline longer, write its return date to
`~/.local/state/host-away/HOST`:

```sh
mkdir -p ~/.local/state/host-away
echo 2027-01-31 >~/.local/state/host-away/lap
```

## Searching

`hansard find TERM...` indexes any new logs first, then lists the ten most
recent sessions in which you typed every term. Matching is case-insensitive, and
terms can appear in different prompts. On the 36 GB of logs above, a search
takes about 0.2 seconds.

`hansard find` searches:

- prompts, including messages queued while the agent was running
- slash commands with their arguments, and `!` shell commands
- free-text answers to agent questions, and messages written when you reject a
  tool call
- custom session names

The index excludes automated text: tool output, system reminders, instruction
files, subagent prompts, and non-interactive sessions such as `claude -p` or
`codex exec`. A few programmatic prompts still appear, because Claude Code
doesn't record the author of every queued message. When Claude Code runs
`hansard find`, its own session is excluded by default; `--skip` takes a session
ID to exclude instead.

Sessions that span multiple days show both start and end timestamps in their
heading, and `--since`, `--until` and `--days` match them on each of those days.

`hansard help` lists the options for filtering by project, host or date range.
`hansard find` exits with status 0 when it finds a match, 1 when none match or
something fails, and 2 for a mistake in the command.

## Installing

[Prebuilt binaries](https://github.com/benswift/hansard/releases) are available
for Linux (x86-64) and macOS (Apple silicon), or you can install `hansard` with
[mise](https://mise.jdx.dev/):

```sh
mise use -g github:benswift/hansard
```

## Building

```sh
mise trust
mise install
mise run setup
mise run install
```

`mise run install` installs `hansard` as a standalone binary in `~/.local/bin`.
`mise run setup` fetches and builds the Cinch compiler, SQLite and
[cinch-sqlite](https://github.com/benswift/cinch-sqlite) under `.work` (about
1.5 GB) without root. The build is tested on Linux and macOS.

## Licence

[MIT](LICENSE)
