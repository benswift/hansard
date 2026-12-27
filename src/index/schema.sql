-- The tables of the index. Raise `version` in sql.cinch when they change, or when the
-- program reads the logs differently.

CREATE TABLE session (
  id INTEGER PRIMARY KEY,
  path TEXT NOT NULL UNIQUE,    -- below the home folder, as in `claude-logs/HOST/FOLDER/UUID.jsonl`
  agent TEXT NOT NULL CHECK (agent IN ('claude', 'codex', 'zed')),
  host TEXT NOT NULL,           -- the machine that it ran on
  folder TEXT NOT NULL,         -- what the path has between the host and the file
  uuid TEXT NOT NULL,

  -- What its lines say. NULL if they don't.
  cwd TEXT,                     -- the folder that it started in
  project TEXT,                 -- the same with `~` for the home folder of any machine
  branch TEXT,
  repository TEXT,
  version TEXT,                 -- of the agent
  interactive INTEGER CHECK (interactive IN (0, 1)), -- 0 if a program ran it
  name TEXT,                    -- from a person
  title TEXT,                   -- from the agent
  started INTEGER,              -- in milliseconds since 1970
  ended INTEGER,
  records INTEGER NOT NULL,

  -- The file when it was last read, and how far
  size INTEGER NOT NULL,
  written INTEGER NOT NULL,     -- when it last changed, in nanoseconds since 1970
  read INTEGER NOT NULL,        -- where the next line will start
  mark BLOB NOT NULL            -- a hash of the bytes just before that
) STRICT;
CREATE INDEX session_ended ON session (ended);

-- What a person typed, in the sessions that no program ran. Each text is there once.
CREATE TABLE prompt (
  session INTEGER NOT NULL REFERENCES session ON DELETE CASCADE,
  number INTEGER NOT NULL,      -- in the order of the log, from 1
  text TEXT NOT NULL,
  folded TEXT NOT NULL,         -- as searches compare it, from `folding/folded`
  PRIMARY KEY (session, number)
) STRICT, WITHOUT ROWID;
