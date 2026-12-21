# Corpus-first declaration and ledger contract

A domain that keeps a documentation corpus declares it in the repo. The generic corpus-first guard
reads the declaration and advises, never denies: web retrieval on a declared topic gets the entry point
as PreToolUse `additionalContext` until the declared corpus was searched for it and came back empty,
and a corpus search that names no declared band gets the remedy. The plugin
holds no domain literal; bands, doc hosts, topic terms and remedy text come only from the
declaration. A repo with no declaration, or a malformed one, gets no guidance.

Reader and writer: `coordinator/hooks/scripts/_corpus_first.py`.

## Declaration

`<repo root>/.claude/corpus-first.json`, where repo root is the nearest ancestor of the payload cwd
holding `.git`. A second search root (a plugin-shipped declaration) would be added here, in this
contract, and in `load_declaration` only.

| key | type | meaning |
|---|---|---|
| `v` | int | `1`; any other value makes the declaration invalid |
| `domain` | str | label for messages |
| `bands` | list[str] | band-name prefixes, lowercased on load; required, non-empty |
| `band_params` | list[str] | `tool_input` keys that carry a band; default `["source", "bands"]` |
| `topic_terms` | list[str] | terms matched case-insensitively on word boundaries |
| `doc_hosts` | list[str] | hosts; a URL whose host equals one or is a subdomain of one is a declared topic |
| `remedy` | str | guidance a band-less corpus search on a declared topic carries |
| `entry_point` | str | guidance a declared-topic web retrieval carries, naming the domain's corpus entry point |
| `override` | any | reserved, unread by `v` 1 |

Any wrong type, unreadable file or invalid JSON yields no declaration. The loader caches per process
by path and mtime.

## API

- `load_declaration(cwd) -> dict | None`
- `is_declared_topic(decl, text) -> bool`: a topic term or a `doc_hosts` URL appears in `text`.
- `names_declared_band(decl, tool_input) -> bool`: any `band_params` value (string, comma list or
  list), lowercased, starts with a declared prefix.
- `record(session_id, tool, query, declared_band, empty) -> None`
- `empty_declared_query_for(session_id, text) -> bool`: the session holds a row with `declared_band`
  and `empty` true whose query shares at least one content token (4+ characters, not a stopword)
  with `text`.

Every function swallows errors: `None`, `False` or no-op.

## Ledger

`<settings_home>/state/corpus-first-ledger.jsonl`, where `settings_home` is
`$COORDINATOR_SETTINGS_HOME` when set and non-empty, else `~/.agent-coordinator-settings`. One file
per machine and user. Past 1 MiB the writer replaces `<ledger>.old` with the live file; the reader
reads both.

One JSON object per line, UTF-8, `\n`-terminated, keys in this order.

| key | type | value |
|---|---|---|
| `v` | int | `1` |
| `ts` | str | UTC ISO-8601, seconds precision, `Z` suffix |
| `session_id` | str | payload `session_id` |
| `tool` | str or null | the corpus tool name |
| `query` | str | the query text, cut to 200 characters |
| `declared_band` | bool | the call named a declared band |
| `empty` | bool | the call returned no hits, timed out or failed |

Writes are append-only, one `os.write` to an `O_APPEND` descriptor. A reader skips any line that
fails to parse or is not an object.
