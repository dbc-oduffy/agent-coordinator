# Code-comparison identity and evidence

## Field Reference

### `repo`

The subject repo identifier — the repo being evaluated, expressed in the same identifier form the invoker used to name it (owner-qualified slug or equivalent). Stable across all records emitted in a run.

### `signal_id`

A deterministic kebab-case slug of `axis`, using the **same conversion `spec-format.md` documents for `{TOPIC_NAME}`**: lowercase, spaces → hyphens, strip special characters. See `${CLAUDE_PLUGIN_ROOT}/pipelines/deep-research/spec-format.md` § Variable Substitution — cite that conversion rule verbatim; do not redefine it here.

Example: axis `"API Rate Limiting"` → `signal_id: api-rate-limiting`.

**Negative spec — the agent does not coin axes.** The axis list is an **input** to code-comparison mode, supplied by the invoker at dispatch time. The comparison agent never invents a new axis or a `signal_id` beyond what appears in the supplied list — it slugs the given axes, it does not extend them.

### `axis`

The human-readable axis label, carried verbatim from the invoker-supplied axis list (the pre-slug source string for `signal_id`).

### `peer_ref`

The raw, unresolved peer entity handle the agent observed. Its vocabulary has two arms, in preference order:

1. **Repo coordinate** — an owner-qualified peer/repo slug (`"peer-org/peer-repo"`) or a clone URL. This is the same identity already present as the permalink target inside `observation.peer.evidence[].url`; it is duplicated here as a first-class field so a downstream consumer can resolve identity without parsing evidence payloads.
2. **Strong-id coordinate** — a Wikidata QID, else the peer's registrant domain. Used when **no repo coordinate exists**, which is the normal case for an `artifact_forensic` peer: there is no repository, so there is no permalink to ground arm 1 on, and a free string of unspecified shape is not a substitute. See § `evidence_tier` below.

**Negative spec — peer identity is one field, never two.** Both arms live in `peer_ref`; there is no sibling `peer_coordinate`. One identity field keeps one producer-side resolution path: market-intel's `resolve_peer_ref` falls through a `NON_GITHUB_STRONG_ID_LADDER = ("qid", "cik", "domain")` reading `peer_ref` itself. A second field would strand that ladder and fork the natural-key join on which field to read.

**Negative spec 1 — the agent does not emit `competitor_uid`.** The record omits it entirely. Resolving `peer_ref` → `competitor_uid` is a stateful join against market-intel's `competitors[]` table, which is producer-side state the agent has no access to. The agent emits observed identity; the producer resolves entities.

### `observation.peer` / `observation.subject`

Each side carries:

| Field | Type | Description |
|---|---|---|
| `state` | string | Free-text description of what the agent directly observed on that side of the comparison for this axis |
| `evidence` | `SourceRef[]` | One or more source citations backing `state` — see the explicit-absence exception below |
| `evidence_tier` | enum \| absent | Provenance class of that side's evidence. Required iff `evidence` is non-empty — see § `evidence_tier` below |

**Explicit-absence exception — `evidence: []` is permitted.** When a side's `state` documents a
searched-but-absent finding (e.g. "no rate-limiting middleware found; searched `middleware/`,
`config/`, and all `*.py` files matching `rate.limit`"), the absence itself is the evidence and
`evidence` MAY be an empty array — a synthetic `SourceRef` pointing at the searched scope is NOT
required. The "no X found; searched Y" text lives in `state`, not in a fabricated citation. This
is the schema-side statement of the rule the agent template documents in Phase 2 (peer lacking a
capability).

### `evidence_tier`

A closed two-member enum naming the **provenance class of the bytes** a side's evidence was read
from. Ordinal: `source_read` > `artifact_forensic`.

| Value | Meaning |
|---|---|
| `source_read` | Evidence located in source code — a repo clone or equivalent source tree on disk |
| `artifact_forensic` | Evidence located in a lawfully-obtained compiled/packaged artifact corpus on disk — `strings` dumps, PDB symbol tables, a decompiled `.asar`, route manifests, SQL migrations, dependency trees |

**Carried per-side, never per-record.** Tier qualifies evidence, and evidence lives on the side; a
record is an aggregate of two independent evidence sets with no evidence of its own to qualify. A
record-level tier is derivable from per-side as weakest-of-sides, and the reverse does not hold, so
per-side is strictly more expressive. A source-read subject compared against an artifact-forensic
peer is the common case and is representable only per-side. Market-intel's counterpart is
`CodeComparisonSide.evidence_tier`, on the side for the same reason.

**Required iff the side carries evidence.** A side with `evidence: []` — the explicit-absence
exception above — carries no tier, because there is nothing to qualify. A side with evidence and no
tier is rejected, with no default-fill: such a record would serialize identically to a
properly-tiered one, which is the laundering this field exists to prevent, so the honest gap beats
the guess.

**Mixed provenance takes the weakest tier on that side.** Any single `artifact_forensic` citation
makes the whole side `artifact_forensic`, even alongside `source_read` citations. **This is the agent's
obligation as the producer, not something a consumer can compute** — `SourceRef` carries no
per-citation tier, so nothing downstream can recover the mix. The agent resolves it deliberately;
it never takes the first citation's tier as the side's.

**Literals are snake_case** — one closed wire vocabulary takes one spelling across both repos.
Market-intel's `EvidenceTier` (`market_intel/contract/enums.py`) is the same closed two-member set,
wire-carried at `EMISSION_SCHEMA_VERSION = "3.6.0"`, and its `CodeComparisonSide` enforces both
rules above.

**Negative spec — the exclusion of behavioral evidence is categorical, not ordinal.** A target's
self-report about its own capabilities — vendor documentation, conversational probing of the
running product, network observation of its behaviour — has **no position on this ordinal at all**,
not a rung below `artifact_forensic`. A claim about an implementation and an observation of one are
different kinds of thing and do not share a scale; admitting the first as a tier would launder
claim as evidence, which is what this field exists to prevent. Should published vendor
documentation ever be wanted as a signal, it belongs in a separate field with its own semantics —
never as a third rung here, however carefully sourced.

`docs/research/aura-investigation-no-source-calibration/2026-07-11-aura-investigation-no-source-calibration/synthesis.md` § Preamble corroborates the
exclusion — five behavioral claims refuted by artifact forensics one day later — but is **not the
reason for it**. Cite the categorical argument, which survives a contrary study; the n=5 result
would not.

**The local-only fence binds identically at both tiers.**
`code-comparison-agent-prompt-template.md` :100-102, :107-108 and :128-134 forbid network fetches
and recollection from training data, and require the agent to find the code on disk. An
artifact-forensic corpus satisfies every one of those rules literally when passed as
`[PEER_TARGET_PATH]` — the fence is about **provenance of bytes**, not about the bytes being
source. `file:line` evidence against a strings dump is a real citation, and the explicit-absence
exception above applies unchanged. No fence text is weakened to admit tier 2, and none may be.

### `SourceRef`

Code-comparison-local vocabulary, inspired by (but not identical to) spec-format.md's `sources[]`
shape (`url, date, type` — see `${CLAUDE_PLUGIN_ROOT}/pipelines/deep-research/spec-format.md`
§ Minimal Example):

```yaml
url: <string>                      # source URL / permalink — see § url below for permalink-vs-local-path rule
fetch_date: <ISO-8601 date>        # when the agent fetched/observed this source
platform: <string>                 # e.g. "github", "gitlab", docs host, etc.
comment_id: <string | null>        # discussion/comment anchor, or null if the source is not comment-scoped
```

`SourceRef` is defined and owned here, not in spec-format.md. If a code-comparison-specific need
arises, extend it here directly.

#### `SourceRef.url`

`url` is a fully-qualified permalink in `https://.../blob/<sha>/path#Lx-Ly` form when the peer or
subject target is a git repo with a resolvable SHA. When the target is not a git repo, or has no
resolvable SHA, `url` degrades to a bare local `path#Lx-Ly` fragment (no scheme, no host) — this
degradation MUST be noted in the record's `analysis` field. See the agent template's Phase 1 /
Per-Axis Record Construction sections for the same rule stated for the dispatched agent.

### What a live emit-run rests on

An emit-run is in contract at either `evidence_tier`. Two properties hold, and a run is out of
contract if either stops holding:

- **A consumer exists for what this path writes.** Market-intel's ingest counterpart —
  `resolve_code_comparisons`, `market_intel/ingest/code_comparison.py` on `example-market-data-repo`
  `origin/main` — queries across repos' handoff directories and projects results into
  `code_comparisons[]`. No repo emits into a void.
- **The DEC-1 boundary is ratified on both sides.** DEC-1 is the boundary this whole schema
  expresses: the comparison agent emits a neutral, entity-agnostic intermediate record, and the producer resolves
  entities and classifies merges. Both repos carry the same wire vocabulary, market-intel's at
  `EMISSION_SCHEMA_VERSION = "3.6.0"`.

Every run binds to the local-only fence in `code-comparison-agent-prompt-template.md`, identically
at both tiers — see § `evidence_tier`.

### Downstream consumers (cited, not re-specified here)

- `example-market-data-repo:docs/06-agent-klabauter-consumer-boundary.md` — market-intel's producer-side consumer boundary doc; defines how it projects incoming neutral records into its `code_comparisons[]` array.
- cockpit's `ingestEmission` — the downstream ingestion entry point that ultimately receives the producer's projected emission envelope (now carrying a `code_comparisons[]` array for this record type, not `intelligence[]`). **⚠ WIRED BUT RETIRED — do not build against this consumer.** The consuming repo retired the `code_comparisons` emission path on 2026-08-22 as one of seven dropped emission sections: zero rows, no consumer. The Zod bridge and the SQLite table still physically exist and an emission still *validates*, so this path fails silently rather than loudly — a run lands a well-formed record that nothing reads. The wiring described above is accurate; its disposition is not. What replaced it is read-not-emit: the consumer parses a GitHub-flavoured pipe table straight out of a peer repo's `docs/research/`, gated on a `docs/research/.fleet-readable` opt-in marker in that repo. Pipeline B feeds that reader through its output *naming*, not through this schema — the table itself is emitted by `repo-synthesizer-prompt-template.md` § Fleet-Readable Competitor Row, which carries the column spec.
