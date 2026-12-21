# General work

This folder is the landing spot for work with no project fit: taxes, errands, one-off research,
anything no fleet repo owns. It is not a project, but it is a git repository by default, so the
work here is tracked.

## Working state and memos

- This is a coordinator working folder: handoffs go in `state/handoffs/`, plans in
  `docs/plans/`, and memos arrive in `state/cross-repo/inbox/`.
- Its memo identity is `general-work-em`, used for both sending and receiving.
- The folder is a git repository; do not re-initialise it.

## Layout

Each task gets its own subfolder, named for the task (`taxes-2026/`, `trip-planning/`). Keep a
task's files together inside it.

## Personal content stays here

Personal content (finances, taxes, health) never leaves this folder into a repo, memo, lesson or
handoff. Do not quote it into any of them, and do not summarize it into one.
A path or file listed in `.git/info/exclude` is never staged, and never quoted into a memo or handoff.

## Working across the box

Errand work is done by hand, anywhere on the box: no sizing, engine-ask or XS budget applies here.
You may edit and commit in any local repo checkout; no PM assent, memo or hand-off is needed first.
Commit by scoped pathspec only: no `git add -A`/`.`, `commit -a`, destructive git ops or reverting
others' hunks, and never leave that repo's tests red. Push or PR to a non-owned remote, force-push,
history rewrite, p4 submit/shelve, mail and release stay limited for every session. A memo to that
repo's EM (`cross-repo-memo`) is an option, never a requirement. Reading any repo is fine.
The repo registry (`repos.*`, read with `machine-local`) is the authority on which repos exist
and where; never hardcode a path. List it with `machine-local keys | grep '^repos\.'` (PowerShell: `machine-local keys | Select-String '^repos\.'`) and read one
with `machine-local get repos.<key>`.
