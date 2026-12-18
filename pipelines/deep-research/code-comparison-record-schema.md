# Code-Comparison Record Schema

Neutral intermediate record schema for the deep-research **code-comparison emission mode** — a single self-contained agent (fan-out shape, not the phased scout→specialist→synthesizer orchestrator of Pipelines A/B/C) that compares a subject repo against a peer/competitor code target and emits structured comparison records. The comparison agent emits an **observed, entity-agnostic** record; market-intel's downstream producer resolves entities (`peer_ref` → `competitor_uid`) and computes merge classification. This doc defines the record shape only — dispatch mechanics for the comparison agent live in a sibling doc.

---

## Purpose

Code-comparison mode answers "how does `subject_repo` compare to `peer_repo` on axis X?" for a caller-supplied list of axes, and emits one record per `(repo, axis)` pair. The record is **neutral**: it carries the agent's raw observation (what the agent saw, on which axis, with what evidence) and explicitly omits any resolved-entity or classification data that depends on downstream state the agent does not have visibility into.

---

## Design principle — the emitter observes, the producer resolves

Deep-research has no visibility into market-intel's `competitors[]` table or prior-merge history. The record format reflects that boundary:

- The agent emits `peer_ref` — the raw, unresolved peer handle it observed (a repo coordinate, else a strong-id coordinate). It does **not** emit `competitor_uid`.
- The agent emits `observation.verdict` — a raw peer-relative-to-subject comparison. It does **not** emit CONFIRMED/UPDATED/NEW/REFUTED — that classification requires comparing against existing intelligence state, which only the producer has.

See `## Negative Specs` below for the two hard omissions this implies.

---

## Record Schema

One record per `(repo, axis)` observation:

```yaml
repo: <string>                    # subject repo identifier (owner/name or equivalent)
signal_id: <string>               # deterministic kebab-case slug of axis — see § signal_id below
axis: <string>                    # human-readable axis label, verbatim from the invoker-supplied axis list

peer_ref: <string>                # RAW unresolved peer handle DoE observed — e.g. "owner/peer-repo"
                                   # or a clone URL, else a strong-id coordinate (QID, else
                                   # registrant domain) when no repo coordinate exists. Also present
                                   # as the permalink target inside observation.peer.evidence[].url
                                   # whenever that permalink exists. Carried as a first-class field
                                   # so the producer can resolve it without re-parsing evidence.

observation:
  peer:
    state: <string>                # free-text description of what the agent observed on the peer side
    evidence: [SourceRef, ...]     # see § SourceRef below (code-comparison-local vocabulary)
    evidence_tier: source_read | artifact_forensic   # REQUIRED iff evidence is non-empty
  subject:
    state: <string>                # free-text description of what the agent observed on the subject side
    evidence: [SourceRef, ...]
    evidence_tier: source_read | artifact_forensic   # REQUIRED iff evidence is non-empty
  verdict: MEETS | LAGS | BEATS | INDETERMINATE    # peer relative to subject on this axis — see § verdict below

confidence: HIGH | MEDIUM | LOW    # agent's confidence in this observation — see § confidence below

analysis: <string>                 # free-text annotation — NEVER a recommendation, see § analysis below

observed_at: <ISO-8601 timestamp>  # when the agent made this observation

provenance:
  source_kind: code_comparison
  derivation: "doe-deep-research/code-compare@<run-id>"   # <run-id> = the mode's run identifier
```

---

## Worked Example — paste this, do not retype

The record below is complete, valid, and copy-pasteable. Paste it into a dispatch prompt or an
emit file and replace the values. Do not reconstruct the shape by reading the field reference
below and retyping it.

**Negative spec — the record shape is pasted, never hand-transcribed.** Every field in this
document is specified correctly in prose, and prose is still the wrong thing to retype from: the
first real adopter run emitted three independent shape defects, all three entering at the
retyping step, none at the reading step. The three classes, each of which pasting this instance
makes unreachable:

1. **`verdict` written at the record top level.** It is `observation.verdict` — nested, one level
   down, a sibling of `observation.peer` and `observation.subject`.
2. **`evidence[]` entries with invented or dropped fields.** A `SourceRef` is exactly
   `{url, fetch_date, platform, comment_id}` — all four keys present on every entry, with
   `comment_id: null` when the source is not comment-scoped. There is no `note` key.
3. **`url` written as a bare `blob/<sha>/path#Lx-Ly` fragment.** It is a fully-qualified
   permalink — `https://<host>/<owner>/<repo>/blob/<sha>/path#Lx-Ly` — whenever the target is a
   git repo with a resolvable SHA. The bare-fragment degradation is only for a target that has
   neither, and it must be noted in `analysis`.

```yaml
repo: dbc-oduffy/coordinator-content-repo
signal_id: cli-argument-parsing-robustness
axis: "CLI Argument-Parsing Robustness"

peer_ref: dbc-oduffy/project-rag

observation:
  peer:
    state: >
      project-rag's cli.py builds its CLI with stdlib argparse
      (ArgumentParser + subparsers), which provides typed argument
      validation (type=int, choices=[...]), auto-generated --help/usage
      text, and structural argument grouping via a shared `_db_parent`
      parent parser reused across subcommands (audit, diff, reindex).
      Flag values are enforced at parse time (e.g. --last requires an
      int, --group-by is constrained to {tool, day}) without hand-rolled
      case-statement validation.
    evidence:
      - url: "https://github.com/dbc-oduffy/project-rag/blob/aba9ea96b5b77804de06c07c3fdaf8d2fb22b35c/cli.py#L1565-L1627"
        fetch_date: "2026-07-12"
        platform: github
        comment_id: null
    evidence_tier: source_read
  subject:
    state: >
      coordinator-safe-commit is a bash script that hand-parses flags via
      a manual `while [[ $# -gt 0 ]]; case "$1" in ... esac` loop (lines
      112-186). Each flag (--blanket, --scope-from, --dry-run,
      --include-orphans, --expected-branch, --expected-owner) has its own
      hand-written arity check (e.g. `if [[ $# -lt 2 ]]`) and error
      message; there is no auto-generated usage/help beyond the static
      heredoc in usage() (lines 82-109). --expected-owner additionally
      hand-validates its value against a single literal ("em-only") via
      an explicit string comparison (lines 167-170) rather than a
      declarative choices list.
    evidence:
      - url: "https://github.com/dbc-oduffy/coordinator-content-repo/blob/cbbd7cd220bbb9e2f92a511cd7abfc2f5c7ef354/coordinator/bin/coordinator-safe-commit#L111-L186"
        fetch_date: "2026-07-12"
        platform: github
        comment_id: null
    evidence_tier: source_read
  verdict: BEATS

confidence: HIGH

analysis: >
  Peer's argparse-based parsing centralizes arity/type/choices validation
  declaratively and gets --help generation for free, which the subject's
  hand-rolled bash case-loop must instead reimplement per-flag (each new
  flag needs its own arity check and its own usage() heredoc line kept in
  sync manually). This is a structural robustness gap on this axis: the
  subject's approach has already shown drift risk (the --expected-owner
  literal-value validator at lines 167-170 is exactly the kind of
  per-flag hand validation argparse's `choices=[...]` would express in
  one line). The observation is scoped to this one file; it does not
  speak to the subject's broader bash-tooling conventions elsewhere in
  the repo.

observed_at: "2026-07-12T00:00:00Z"

provenance:
  source_kind: code_comparison
  derivation: "doe-deep-research/code-compare@fixture-c4-2026-07-12"
```

The permalinks above cite real file:line ranges at each repo's sha as of the example's authoring
date — a point-in-time citation, not an invariant that survives either repo's history advancing.

**Explicit-absence variant.** A side documenting a searched-but-absent finding carries
`evidence: []` and **no** `evidence_tier` — there is nothing to qualify. Everything else is
unchanged:

```yaml
  peer:
    state: >
      No rate-limiting mechanism found. Searched `middleware/`, `config/`, and every
      `*.py` matching `rate.?limit`; the request path in `server/app.py` reaches the
      handler with no interposed throttle.
    evidence: []
```

That side still takes a directional verdict — a peer that demonstrably lacks a mechanism is a
callable `LAGS`/`BEATS`, never `INDETERMINATE`. See § `observation.verdict`.

**One record, and a file of records are different shapes.** The block above is one record body.
An emit *file* holds a top-level YAML sequence of these bodies, one entry per `(repo, axis)` pair
— see § Downstream emit.

**The same record lives on disk** at
`${CLAUDE_PLUGIN_ROOT}/pipelines/deep-research/fixtures/code-comparison-sample-record.yaml`, with
`fixtures/validate-code-comparison-record.py` as its checker. Run that validator against your own
records before emitting them; it enforces every rule this section names. **It takes either shape** —
a single record body, or the emit file's top-level sequence, which it validates element-by-element
and reports as `record[<i>]: <violation>`. Point it at the file you are about to emit.

---

## Field Reference

Use the invoker's identifiers and axes. Derive `signal_id` from `axis` per `spec-format.md`.

### `peer_ref`

Emit one unresolved identity. Prefer the repo coordinate, or use a strong identifier for a peer without a repo.

### `observation.peer` / `observation.subject`

Each side carries `state` and evidence. A searched absence may use `evidence: []` with the searched scope in `state`. Nonempty evidence requires an `evidence_tier`. See [identity, evidence tiers and citations](code-comparison-evidence-reference.md#field-reference).

### `observation.verdict`

One of `MEETS`, `LAGS`, `BEATS`, `INDETERMINATE` — expressed **peer relative to subject** on this axis:

| Value | Meaning |
|---|---|
| `MEETS` | Peer is at parity with subject on this axis |
| `LAGS` | Peer is behind subject on this axis |
| `BEATS` | Peer is ahead of subject on this axis |
| `INDETERMINATE` | The axis is genuinely incomparable, or the evidence on one/both sides is too thin to establish any direction |

**`INDETERMINATE` is not the "peer lacks the capability" case.** A peer that demonstrably lacks a
mechanism is a callable `LAGS`/`BEATS` with `evidence: []` (the explicit-absence exception — see
§ `observation.peer` / `observation.subject` above), NOT `INDETERMINATE`. `INDETERMINATE` is the
honest alternative to forcing a directional verdict you cannot support — prefer it over a
`LOW`-confidence directional guess when you genuinely cannot call the direction; do not fabricate
a `MEETS`/`LAGS`/`BEATS` verdict just to avoid it.

This is the agent's raw observed comparison. It is not a merge/change-type classification — see § Merge classification below for the distinct, downstream-only taxonomy.

### `confidence`

One of `HIGH`, `MEDIUM`, `LOW` — the agent's confidence in the observation backing this record.
**The agent emits the enum only; the agent is the SSOT for confidence.** The agent does not compute or emit a float.
Whether a downstream consumer preserves the ordinal verbatim or projects it onto its own scale is
that consumer's choice, not asserted here (market-intel, as one such consumer, preserves it
verbatim — `confidence=None` in its claims ledger, no float projection).

The rubric is evidence-strength / locatability based, not axis-coverage based:

- **`HIGH`** — direct file:line evidence located on both sides; the comparison is unambiguous.
- **`MEDIUM`** — evidence present but partial or indirect (one side thinner, or the call rests on inference across a couple of files).
- **`LOW`** — could not fully locate supporting file:line evidence ("unable to locate"); best-effort observation.

### `analysis`

Free-text annotation elaborating on the observation — context, nuance, caveats.

**Negative spec — `analysis` is never a recommendation.** It documents what was observed and why it matters as a comparison signal; it does not prescribe what the subject repo should do about it. Recommendation authorship, if any, is a downstream/producer or human-consumer concern, not an emission from this stage.

### `observed_at`

ISO-8601 timestamp of when the agent made this observation (not when the record is later ingested downstream). This is the agent's own wall-clock time when the *record* was finalized — a single value per record, independent of and not derived from any per-`SourceRef` `fetch_date` (which timestamps when an individual source was fetched, potentially earlier than `observed_at`).

### `provenance`

| Field | Value | Description |
|---|---|---|
| `source_kind` | `code_comparison` | Fixed literal identifying this record's originating mode |
| `derivation` | `"doe-deep-research/code-compare@<run-id>"` | `<run-id>` is the code-comparison run's identifier, substituted at emission time — see `spec-format.md` § Variable Substitution for `{RUN_ID}` format |

---

## Natural Key (downstream)

The producer's natural key for merging a code-comparison record into its `code_comparisons[]` array is:

```
(repo, competitor_uid, signal_id)
```

`competitor_uid` is **stamped downstream** by the producer resolving `peer_ref` against its `competitors[]` table — it is never present in the emitted record. The record carries `repo` + `signal_id` + `peer_ref`, which together give the producer everything it needs to resolve `competitor_uid` and complete the natural key. See § `peer_ref` negative spec above.

---

## Merge classification (applied downstream by market-intel's producer at merge time — the comparison agent does NOT compute this)

The CONFIRMED/UPDATED/NEW/REFUTED change-type taxonomy documented in `${CLAUDE_PLUGIN_ROOT}/pipelines/deep-research/spec-format.md` § Change Type Taxonomy is **shared vocabulary** — the same four labels and definitions apply — but the **actor differs**: in spec-format.md the taxonomy is applied by Pipeline C's own Phase 2/3 verification and synthesis agents against this pipeline's own prior structured output. Here, it is applied by **market-intel's producer**, at merge time, comparing an incoming code-comparison record's `observation.verdict` against the existing `intelligence[]` entry it resolves to via the natural key above.

**Negative spec 2 — the comparison agent does not compute CONFIRMED/UPDATED/NEW/REFUTED for code-comparison records.** The comparison agent emits `observation.verdict` (MEETS/LAGS/BEATS) only. Whether that verdict is a `NEW` signal, an `UPDATE` to a prior verdict, a `CONFIRMED` restatement, or a `REFUTED` contradiction is determined entirely downstream, because only the producer has the prior `intelligence[]` state to compare against.

---

## Negative Specs — Summary

1. **No `competitor_uid` in the emitted record.** `peer_ref` is emitted raw; entity resolution is producer-side.
2. **No merge classification in the emitted record.** `observation.verdict` is emitted raw; CONFIRMED/UPDATED/NEW/REFUTED is producer-side, computed against prior `intelligence[]` state the agent cannot see.
3. **No agent-coined axes.** The axis list (and thus the `signal_id` slugs derived from it) is invoker-supplied input, never agent-invented.
4. **`analysis` is never a recommendation.** It annotates the observation; it does not prescribe subject-repo action.
5. **`confidence` is an enum, never a float.** The emitting agent is the SSOT for confidence and never computes or emits a float; whether a downstream consumer preserves the ordinal verbatim or projects it is that consumer's choice, not the emitter's concern.
6. **Peer identity is one field.** Both `peer_ref` arms live in `peer_ref`; there is no sibling `peer_coordinate`.
7. **`evidence_tier` has two members and no third.** `behavioral` — a target's self-report about its own capabilities — is excluded, and tier is carried per-side, never per-record.

---

## Downstream emit

This section defines the shape of the downstream emit path for code-comparison records, and what
is wired for it — see § "What is wired" below.

### Handoff shape

The repo running the comparison writes the neutral, entity-agnostic records defined above to its
own handoff path, in its own tree — there is no central source-repo-owned directory other repos write
into. Market-intel's own producer queries across repos' handoff directories, projects each record
into its emission envelope's `code_comparisons[]` array — an own array, not `intelligence[]`
(`intelligence[]` is sentiment-shaped; a code-comparison record carries
`observation{peer,subject,verdict}` on the natural key `(repo, competitor_uid, signal_id)`, which
does not fit that shape) — stamps `competitor_uid` (resolved from `peer_ref` against its
`competitors[]` table — see § `peer_ref` negative spec above), and computes the
CONFIRMED/UPDATED/NEW/REFUTED merge classification (see § Merge classification above). No repo
writes directly into the producer's envelope; the producer is the sole writer of it.

### Path resolution — pointer-seam, not a flat hardcoded path

The handoff path a repo writes records to MUST resolve via a repo-root pointer-seam — the same
in-tree convention used throughout `repo-driver.md` for internal deep-research references (e.g.
`${CLAUDE_PLUGIN_ROOT}/pipelines/deep-research/...`). It MUST NOT be a flat hardcoded filesystem
path (e.g. a bare `~/.claude/...` or absolute-machine path). The seam is stable across the
stub-to-live transition, so live-emit wiring does not migrate the path a second time.

**The bound path is `<repo-root>/state/emissions/code-comparison/`** — `<repo-root>` is the root
of the repo running the comparison, resolved via that repo's own tree-root pointer (for this repo, the
`.content-root` pointer; never `${CLAUDE_PLUGIN_ROOT}`, which names the plugin source tree under
`<repo-root>/coordinator/`, not the repo root that `state/` sits under). Each repo binds its own
code-comparison agent's output path to this directory, relative to its own root, plus a
run-scoped filename; `state/emissions/code-comparison/README.md` states the arrival contract for
this repo's own copy of this directory.

### Emit file format and filename

**Records are emitted as YAML, one file per run, and the file is machine-readable throughout.**
The file's top-level node is a sequence of record bodies (§ Worked Example), one entry per
`(repo, axis)` pair — never a prose document with records in fenced blocks, and never one file per
record. `.json` carrying the same structure is equally readable downstream; `.md` is not read at
all. Market-intel's `_read_raw_records_from_one_dir` globs `*.json`/`*.yaml`/`*.yml` and never
sees anything else — a Markdown writeup emitted here does not fail loudly, it reports as zero
records, indistinguishable from a run that never happened. A human-readable writeup is welcome
alongside it, under any name the glob does not match.

**The filename is the run-id, zero-padded: `YYYY-MM-DD-HHhMM.yaml`** (e.g.
`2026-08-18-10h47.yaml`). The time component is not decoration — the downstream merge is
supersede-latest-per-natural-key and relies on lexical filename order tracking run chronology, so
a date-only or unpadded name makes two runs on one day sort ambiguously. The driver generates
this run-id (`repo-driver.md` § Mode Dispatch step 2); the agent writes to the path it is handed.

### What a live emit-run rests on

Confirm the active consumer and both sides of the DEC-1 boundary. See [consumer wiring and retirement history](code-comparison-evidence-reference.md#what-a-live-emit-run-rests-on).

### What is wired

The code-comparison agent's output path is bound to `<repo-root>/state/emissions/code-comparison/`
(§ Path resolution above) — the driver no longer leaves it an EM fill-in. This repo's own copy of the
directory exists on disk, tracked, and empty: landing this wiring authorizes no comparison run on
its own, and the local-only fence in `code-comparison-agent-prompt-template.md` is unchanged. No
repo writes into `intelligence[]` or any producer envelope — that projection stays market-intel's,
at its own `resolve_code_comparisons`.
