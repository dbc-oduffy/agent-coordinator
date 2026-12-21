---
title: "Canvas Harvest Record — Layout, Fields, Settled Grammar, Reason Codes, Citation Rule"
kind: wiki
audience: coordinator-em
created: 2026-10-13
last-updated: 2026-10-16
system: canvas-harvest
---

# Canvas Harvest Record

A harvest record is the local copy of a design canvas: its frame files, every comment thread
verbatim, and the behaviour the threads settled. A plan or brief that cites a canvas cites the
record by path; execution reads the record, never the link. This page is the contract the check
(`_canvas_harvest_gate.check`), the write leg, the dispatch leg, the recipe
(`skills/design-canvas/SKILL.md`), the tripwires and the engine harvest op build against.

The Artifact and ArtifactComments reads are agent-session tools, not engine calls. One reader agent
(`canvas-harvest reader-dispatch`) performs them and its transcript is passed to the op via
`--transcript`; the EM never hand-reads a canvas. The op lifts those results to disk; enforcement reads disk state only and calls nothing.
Any file-count ceiling on a record counts `project/**` files only.

## Layout

The record is a directory in the consuming repo: `docs/design/<slug>/harvest/`.

| Path | Writer | Content |
|---|---|---|
| `harvest.json` | engine op only | the machine record (fields below) |
| `frames/` | engine op | the canvas's own `project/**` files only, copied from the files the Artifact read saved, each checked against the sha256 the read recorded; the artifact type's runtime files (app bundle, workers, fonts, reference docs, SKILL.md, index.html) are neither required nor copied |
| `threads/<thread_id>.json` | engine op | that thread's entry from the comments read's structured result (`toolUseResult.threads[]`), verbatim |
| `threads.rendered.txt` | engine op | the rendered text of the same comments read, kept for the location and anchor rows |
| `SETTLED.md` | the EM | thread-settled behaviour (grammar below) |

The EM never retypes a frame or a thread into the record. A record assembled by transcription is
a defect; verbatim means the tool's own payload reaches disk through the engine op, from main-loop reads.

## `harvest.json`

All times are UTC ISO-8601 strings. Every field is required except the `probe` object (see below) and
the three marked optional, `harvest.account`, `probe.account` and `probe.record_committed`; a
missing required one is `record-unparseable`. An absent optional field reads as null or false; a wrong-typed one is `record-unparseable`.

| Field | Type | Meaning |
|---|---|---|
| `schema` | string | `canvas-harvest-record/1` |
| `artifact.url` | string | the canvas URL, shape `claude.ai/artifact/<id>` |
| `artifact.id` | string | the `<id>` of that URL |
| `artifact.title` | string | canvas title |
| `artifact.type` | string | artifact type as the list action reports it |
| `harvest.harvested_at` | time | when the op wrote the record |
| `harvest.version` | string | the artifact version (`ver`) the Artifact read reported when it produced the frames |
| `harvest.thread_ids` | list of string | every thread id the read returned |
| `harvest.latest_comment_at` | time or null | newest comment time across all threads; null when no threads |
| `harvest.frames` | list of `{path, sha256}` | frame paths relative to `frames/`, with the sha256 of each file |
| `harvest.account` | string or null, optional | the claude.ai login the harvest ran under; null when the op could not resolve it |
| `probe.probed_at` | time | when the probe was stamped |
| `probe.session_id` | string | the session that took the probe |
| `probe.readable` | bool | false when the canvas could not be read |
| `probe.unreadable_reason` | string or null | `not-found` (unknown or unshared id), `needs-approval` (made by another account, no one to approve) or `other-account` (the read returned not-found, and `harvest.account` and `probe.account` are non-empty strings that differ); null when readable |
| `probe.account` | string or null, optional | the login the probe ran under; null when unresolved |
| `probe.record_committed` | bool, optional | stamped by the op on an unreadable probe: true when `SETTLED.md`, every listed frame and every `threads/<id>.json` equal their blobs at HEAD in the repo holding the record, and `harvest.json` at HEAD equals the on-disk record with the `probe` key removed from both |
| `probe.version` | string | the artifact version (`ver`) at probe |
| `probe.thread_ids` | list of string | thread ids at probe |
| `probe.latest_comment_at` | time or null | newest comment time at probe |

`probe` is rewritten by the op at each execute entry and touches nothing else in the record. A
record with no `probe` is parseable; the dispatch leg refuses it as `probe-missing`.

## The probe

At execute entry the EM, in the main loop, reads the canvas's artifact version and its
ArtifactComments, then runs the engine op's probe mode. The op stamps `probe` from those reads and
binds it to the firing session through `probe.session_id`. The dispatch leg accepts a probe only
from the session it is judging, and refuses when the probed version differs from the harvested
version, when either version is missing or empty (an absent version is never a match), or when the
probed thread ids or latest comment time differ from the harvest values. The version comparison and
the comment comparison run on every readable probe; neither runs on the other-account admit.

## Other-account admit

An `other-account` probe is admitted, not refused, when the two accounts are non-empty and
differ, frames, threads and `SETTLED.md` pass, `harvest.version` is non-empty, `probe.record_committed`
is true, and (dispatch leg) `probe.session_id` is the firing session; a failing check refuses with
its own code. Version and comment comparisons do not run: that is drift unchecked.

`probe.record_committed` is attested by the op that stamped it; the gate reads the bool and does
not re-verify git state.

The admit yields one advisory, `drift-unchecked`, naming `harvest.account` as the login to swap
back to for a re-probe and saying version and comment drift are unchecked. Both legs judge the
admit; only the dispatch leg surfaces the advisory (`additionalContext` and `systemMessage`, no
deny); the write leg admits silently. A plain `not-found` probe is never admitted.

## `SETTLED.md`

```
## Thread-settled behaviour

- [thread:<id>] One decision the thread settled, stated in one sentence.
- [thread:<id>] Another decision.
```

- The file holds a `## Thread-settled behaviour` section; every list item in it starts with
  `[thread:<id>]` and states one decision.
- Each `<id>` is a member of `harvest.thread_ids`.
- A canvas with no threads carries the single item `[no-threads]`, admitted only when
  `harvest.thread_ids` is empty; against a non-empty `thread_ids` it is `settled-uncited`.

The check verifies that each entry cites a real thread. Whether the section is a complete account
of what the threads decided is a review judgment; no heuristic stands in for it.

## Citation rule

The gate matches the URL shape `claude.ai/artifact/<id>` where `<id>` is a concrete id; the
placeholder form `<id>` never matches. A citing text is admitted for a URL only when the same text
names a `harvest/harvest.json` path whose record has `artifact.id` equal to the URL's id. The
record is resolved from that repo-relative path against the git root, after separator
normalisation; a path escaping the root does not resolve. Outside the record and the citing URL itself,
no absolute path, login name or artifact id belongs in any surface, except that a check message
may name `harvest.account`. The write leg judges only a citation the
current write introduces; handoff batons are not judged. A plan can also be judged without citing a
URL, when its writes intersect a registered entry; see `design-registry.md`.

Not every `claude.ai/artifact/<id>` URL is a design canvas: the same shape also names other artifact types (a living doc, for one). The gate judges URL shape only; if harvesting a non-canvas returns nothing, scope goes to the owner before arming. No real-form artifact URL appears in the plan, this page, the recipe or the tripwires; fixtures carry synthetic ids and text.

## Reason codes

One reason per refusal, first match wins, in table order. Every message names its remedy and ends
with a pointer to this page. Remedies: harvest the canvas, re-probe it, or, for a canvas out of
reach, republish from the committed files under the current login or drop the URL and cite the
committed source.

| Code | Fires when | Legs | Remedy |
|---|---|---|---|
| `record-not-cited` | the text cites an artifact URL and either names no `harvest/harvest.json` path at all, or every path it names exists, parses and belongs to another canvas (`artifact.id` differs) | both | harvest the canvas and cite the record path |
| `no-harvest-record` | no named record matches the URL's id and at least one named path does not exist | both | harvest the canvas |
| `record-unparseable` | no named record matches the URL's id and a named `harvest.json` is not valid JSON, or the matching record lacks a contract field other than a version, or carries a time that does not parse | both | re-harvest through the engine op |
| `canvas-unreadable` | `probe.readable` is false, unless the other-account admit applies; the message carries `unreadable_reason`, and names `harvest.account` when known (swap back to it and re-probe; for an `other-account` probe with `record_committed` not true, also commit the record) | both | swap back and re-probe, republish from committed files, or drop the URL |
| `frames-or-threads-missing` | a listed frame is absent or its sha256 differs, or a `thread_ids` entry has no thread file | both | re-harvest |
| `settled-empty` | `SETTLED.md` is absent or its section has no list item | both | settle the threads in `SETTLED.md` |
| `settled-uncited` | a list item carries no thread tag, or a tag naming an id outside `harvest.thread_ids` | both | cite a real thread per entry |
| `probe-missing` | there is no `probe`, or `probe.session_id` is not the firing session | dispatch | re-probe in this session |
| `version-missing` | `harvest.version` is absent or empty (both legs), or `probe.version` is absent or empty (dispatch leg) | both; probe side dispatch | re-harvest |
| `version-mismatch` | `probe.version` differs from `harvest.version` | dispatch | re-harvest |
| `comment-drift` | `probe.thread_ids` or `probe.latest_comment_at` differs from the `harvest` values | dispatch | re-harvest, then update `SETTLED.md` |

**Which record a URL is judged against.** For each cited URL the candidates are every
`harvest/harvest.json` path the text names. A candidate that exists, parses and carries the URL's
id is the record judged, and the rest of the table runs against it. With no such candidate the
refusal is chosen by what the candidates are: a missing path is `no-harvest-record`, an
unparseable one is `record-unparseable`, and no candidates, or only records for other canvases,
is `record-not-cited`. A missing file has no `artifact.id` to compare, so the id match is never
the first test.

The write leg runs the check without a session id and skips the dispatch-only codes and the probe side of `version-missing`.

The dispatch leg exempts the harvest's own reader: an `Agent` whose `description` is exactly `canvas-reader <artifact_id>` is not judged for that one artifact, since it produces the record. Any other canvas its prompt cites is still judged.

## Never a stall

The check reads local files, calls nothing over the network, waits on nothing and retries nothing.
An unreadable canvas is a refusal with the reason named, except the other-account admit, which
warns. There is no override flag, environment
variable or allowlist.
