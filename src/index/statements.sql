-- The statements of the index. The compiler makes a typed value of each: see sql.cinch.

-- name: identity
-- gives: application INTEGER, version INTEGER, tables INTEGER
SELECT application_id AS application, user_version AS version, (SELECT count(*) FROM sqlite_master) AS tables
FROM pragma_application_id, pragma_user_version;

-- What drops all of the tables, whichever version made them
-- name: clearing
-- gives: TEXT
SELECT coalesce(group_concat(format('DROP TABLE IF EXISTS "%w";', name), ''), '')
FROM sqlite_schema
WHERE type = 'table' AND name NOT LIKE 'sqlite^_%' ESCAPE '^';

-- Reading the logs

-- name: known
SELECT id, path, agent, size, written FROM session;

-- name: session-at
SELECT id, cwd, project, branch, repository, version, interactive, name, title, started, ended, records, read, mark
FROM session WHERE path = :path;

-- name: put-session
INSERT INTO session (path, agent, host, folder, uuid, cwd, project, branch, repository, version, interactive, name, title, started, ended, records, size, written, read, mark)
VALUES (:path, :agent, :host, :folder, :uuid, :cwd, :project, :branch, :repository, :version, :interactive, :name, :title, :started, :ended, :records, :size, :written, :read, :mark)
ON CONFLICT (path) DO UPDATE SET
  cwd = excluded.cwd, project = excluded.project, branch = excluded.branch, repository = excluded.repository,
  version = excluded.version, interactive = excluded.interactive, name = excluded.name, title = excluded.title,
  started = excluded.started, ended = excluded.ended, records = excluded.records,
  size = excluded.size, written = excluded.written, read = excluded.read, mark = excluded.mark
RETURNING id;

-- name: forget-prompts
DELETE FROM prompt WHERE session = :session;

-- name: last-prompt
-- gives: INTEGER
SELECT coalesce(max(number), 0) FROM prompt WHERE session = :session;

-- name: add-prompt
-- takes: session INTEGER, number INTEGER, text TEXT, folded TEXT
INSERT INTO prompt (session, number, text, folded)
SELECT :session, :number, :text, :folded
WHERE NOT EXISTS (SELECT * FROM prompt WHERE session = :session AND text = :text);

-- name: drop-session
DELETE FROM session WHERE id = :id;

-- name: count-sessions
SELECT count(*) FROM session;

-- name: latest
-- gives: ended INTEGER?
SELECT host, max(ended) AS ended FROM session GROUP BY host;

-- Searching

-- The latest sessions with every term somewhere in what was typed. `terms` is a JSON array of
-- texts from `folding/folded`. A log from before Claude Code said who ran it counts as a
-- person's. A session that went on for days counts for each of them.
-- name: matching
-- takes: terms TEXT, skip TEXT?, host TEXT?, project TEXT?, since INTEGER?, until INTEGER?
-- gives: project TEXT, title TEXT?
SELECT id, agent, uuid, host, cwd, started, ended, coalesce(project, folder) AS project, coalesce(name, title) AS title
FROM session
WHERE interactive IS NOT 0
  AND uuid IS NOT :skip
  AND (:host IS NULL OR host = :host)
  AND (:project IS NULL OR instr(lower(coalesce(project, folder)), lower(:project)) > 0)
  AND (:since IS NULL OR ended >= :since)
  AND (:until IS NULL OR started < :until)
  AND NOT EXISTS (
    SELECT * FROM json_each(:terms) AS term
    WHERE NOT EXISTS (SELECT * FROM prompt WHERE session = session.id AND instr(folded, term.value) > 0)
  )
ORDER BY ended DESC, id DESC
LIMIT :most;

-- name: first-with
-- takes: session INTEGER, term TEXT
SELECT text FROM prompt WHERE session = :session AND instr(folded, :term) > 0 ORDER BY number LIMIT 1;
