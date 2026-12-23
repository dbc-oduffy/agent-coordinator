# Changelog and release surfaces

Every repo carries a root `CHANGELOG.md`, and the merge ceremony writes it at `/merging-to-main` Step 3 on every merge, creating it when it is absent. Three surfaces hold release information, one job each, and this page fixes their relation and the shape of the root file.

## The rule

- **Writer and moment:** the merging EM, at Step 3, committed on the branch before the PR is opened. Always.
- **Written once:** the PR body's release-notes section is the changelog section passed through.
- **Existing files** keep their content unreformatted, their own opening line included; new sections follow the shape below.

## Shape

- `## [X.Y.Z] - YYYY-MM-DD` per release tag, newest first, with Added / Changed / Fixed (Deps / Internal when they apply).
- A merge that cuts no tag writes under `## [Unreleased]`; the next tagged merge renames that heading to the tag. The rename is the move [versioning-convention.md](../install-playbook-rationale/versioning-convention.md) describes for the bundle changelog.
- A `tasks/`- or `tmp/`-only merge gets one Internal line.
- A section's key is its `## [X.Y.Z]` prefix. New sections separate the date with a plain hyphen; an existing section that uses an em dash is the same key and is not rewritten. Matching a section to a tag matches on the prefix, never the separator.

## The three surfaces

| Surface | Keyed by | Writer | Holds |
|---|---|---|---|
| `CHANGELOG.md` (repo root) | release tag | merge ceremony, Step 3 | terse: what changed for someone using the repo |
| `state/week-changelog/*-pending-release.md` | week | `/workweek-complete` | the weekly working draft; preferred input to Step 3 when one exists |
| `archive/release-notes/` | week | `/workweek-complete` | the narrative; names the tags the week covered, does not restate their bullets |

The pending-release file is a weekly draft, not a per-merge log: it is keyed by week, so a tag cut between weekly ceremonies has no entry in it. Its sections are documented in [completion-log-release-loop.md](completion-log-release-loop.md). `archive/release-notes/` does not restate per-tag bullets because the root file is where a tag's bullets live; the narrative names the tags and points there.

## Create-if-absent and backfill

A file created at Step 3 opens with `# Changelog`, a blank line, then the begins-at line, exactly:

```
Begins at vX.Y.Z. Earlier releases are in archive/release-notes/ and the git tags.
```

`vX.Y.Z` is the oldest tag the file has a section for. The backfill is bounded: one section for every tag cut after the repo's last release that has durable notes. Never a tag that already has a release-notes file; never prose written from the git log. Each backfilled section is the merged PR body's release-notes section, copied. Where the PR body has none, the section is the tag, its date, and the no-notes line, exactly:

```
No notes recorded at release; see git log <prev>..<tag>.
```

The begins-at line exists only to say where older releases are:

- A repo with no release tag older than the oldest sectioned tag writes no begins-at line.
- A repo with no `archive/release-notes/` directory drops the words `archive/release-notes/ and`.
- A file created by a merge that cuts no tag and backfills nothing is `# Changelog` and `## [Unreleased]` only. It stays without the line: the line is written by the create path or not at all, never owed to a later merge.

A repo whose tags have no durable notes anywhere backfills nothing; the file begins at the next tag cut. An existing file with no section for tags cut after its newest section gets the same bounded backfill, from the same source, at the next merge.

## Not the version anchor

The version anchor of [versioning-convention.md](../install-playbook-rationale/versioning-convention.md) is the bundle changelog. In an authoring repo whose bundle root is not the repo root, it lives under `dist/` (for example `dist/CHANGELOG.md`) and is keyed by published version. There the repo-root file is keyed by repo tags and is not a candidate of the anchor check, whereas a file at `coordinator/CHANGELOG.md` would be one, so none is created there.

Where the bundle root is the repo root (a published mirror), the root `CHANGELOG.md` is the anchor, keyed by published version, and it is the only changelog.

In an authoring repo, a change that ships in the published product is written in the `dist/` changelog only, and the root section carries one line pointing at it.

## Local day versus UTC instant

- Day-granularity keys use the local day everywhere. When a date window and its key disagree, move the window to local; never move the key to UTC, which breaks the evening timezone-coherence tests.
- Instant timestamps (`created_at`, audit lines, review-trail timestamps) stay UTC. `coordinator_local_day` is for day granularity only.
- A backfill entry point wraps the existing scan, analyst and step9 logic rather than forking it, so it cannot drift from the auto-scan path.
- The regex that excludes step9's own changelog commit from the commit count must tolerate the `[backfill]` token.

_Source dated 2026-07-07._
