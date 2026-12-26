# hansard

`hansard` keeps an index of what people typed to coding agents, and searches it.
It's written in Cinch. Read [README.md](README.md) for what it does. Each module
starts with a comment on its part.

- Logs are private, and so is an index of them. Nothing from real ones goes into
  the repository or a commit message. Tests make up their own. Anything derived
  from real logs stays in `.work`, and is deleted afterwards.
- Logs are only ever read.
- Run project commands with `mise run`: `setup` once, then `check`, `lint` and
  `test`. Before a commit that changes Cinch code, run `test:memory` and
  `test:optimised` too, and after a change in `src/logs`, `test:long`.
- Look for working syntax and library functions in `.work/cinch/packages/stdlib`
  and `.work/cinch/seed/tests/cinch`, and for how to use SQLite in
  `.work/cinch-sqlite/README.md`. Cinch is too new to write from memory.
- SQL goes in src/index/schema.sql and statements.sql. `mise run sql` checks it
  and writes sql.json, which belongs in the same commit.
- If the tables change, or what the program makes of a log, raise `version` in
  src/index/sql.cinch. The next update then reads everything again.
- The random tests compare the program with `tests/reference.py`, a second
  reader in Python. Write that from the format of the logs, without looking at
  the Cinch code.
- Commit small steps with `scope: description` subjects, only when the checks
  pass.
- To release, raise the version in src/hansard.cinch and its test, tag that
  commit with it, as in `v0.1.0`, and push the one tag. CI tests and publishes
  the programs.
