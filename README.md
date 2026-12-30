# hansard

A record of what you typed to Claude Code and Codex on all of your machines, and
a search that finds the session again. It's written in
[Cinch](https://cinch.systems/).

```console
$ hansard find kettle bigger
2026-12-01 09:30  desk  ~/projects/tea  Size of the kettle
  > is our kettle too small?
  > ok, get a bigger one then
  cd /home/alex/projects/tea && claude --resume 0b9f6c1e-5a0e-4c8e-9d53-6f1f3a1f7a52
```

The last line is the command that goes on with the session. If the session was
on another machine, the command goes there with `ssh`.

## The logs

`hansard` only reads logs. Something else, such as `rsync` on a timer, has to
copy them to one machine, where each host has a folder:

- `~/claude-logs/HOST` for the files of `~/.claude/projects`
- `~/codex-logs/HOST` for the files of `~/.codex/sessions`

`hansard update` reads what's new into an index, which is
`~/.cache/hansard/index.db`, or the file that `HANSARD_INDEX` names. My machine
has 22,000 sessions in 36 GB of logs. The first update takes 37 seconds for
them. Later ones only read what was added to each file, and take 0.2 seconds if
there's nothing new.

The index has everything that you typed, so only you can read the file. You can
delete it, and the next update makes it again.

`hansard update --archive` also reads `~/zed-logs/HOST`, for old sessions of Zed
that have been turned into the format of Claude Code.

## When a host stops sending its logs

An update ends with status 1 and names the host if one has sent nothing for 7
days, or for as many as `--stale-days` says. For that, each host should write
the time to `~/claude-logs/HOST/.last-ship` after it has copied its logs, as
`date +%s` prints it. If a host doesn't, the end of its latest session counts
instead, and a week without a session looks the same as a copy that fails.

For a host that will be off for longer, write the date when it's back to a file
with its name:

```sh
mkdir -p ~/.local/state/host-away
echo 2027-01-31 >~/.local/state/host-away/lap
```

## Searching

`hansard find TERM...` reads what's new, then shows the latest ten sessions in
which a person typed every term. The terms can be in different prompts, and in
small letters or capitals. With the logs above, that takes about 0.2 seconds.

It searches

- prompts, including those that you typed while the agent was working
- slash commands with their arguments, and shell commands that you ran with `!`
- the answers that you wrote to an agent's questions, and what you said when you
  turned down something that it wanted to do
- the names that you gave to sessions

It leaves out what programs wrote: the output of tools, reminders, instruction
files, the prompts of subagents, and all of the sessions that a program started,
as with `claude -p` or `codex exec`. A few prompts from programs are still in
there, because Claude Code doesn't record who wrote what was waiting while the
agent worked. If Claude Code runs the search, its own session is left out too.
Anywhere else, `--skip` takes the ID of a session to leave out.

A session can run over several days. Its heading then has the end as well as the
start, and `--since`, `--until` and `--days` find it by each of its days.

`hansard help` lists the options for a project, a host or some days. The status
is 0 if there's a session, 1 if there's none, and 2 for an option that it
doesn't know.

## Installing

The [releases](https://github.com/benswift/hansard/releases) have the program
for Linux on x86-64 and for macOS on Apple silicon.
[mise](https://mise.jdx.dev/) can install it:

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

That puts `hansard` in `~/.local/bin`. It needs no other files. `mise run setup`
fetches and builds the Cinch compiler, SQLite and
[cinch-sqlite](https://github.com/benswift/cinch-sqlite) under `.work`, which
takes about 1.5 GB. It doesn't need root. It's tested on Linux and on macOS.

## Licence

[MIT](LICENSE)
