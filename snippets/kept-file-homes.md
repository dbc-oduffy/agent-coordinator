## Moving a scratch citation

A handoff, or a report on an inherited one, never cites a file under `paths.scratch_root`, another scratch root or a
session scratchpad. Copy the file to its kept home, cite the copy, and commit a repo copy:

- **Small text:** `state/run-evidence/`, or the record's own `state/` home.
- **Large files:** the repo's `stores.<name>.path` for that data, else
  `paths.durable_root/<repo folder name>/<purpose>/`. That key unset or its folder missing: name it and drop the citation.
- **A file already gone** is recorded as lost.
- **A `scratch_citations` report or diagnostic** after `apply` or the commit: run its copy calls for small text (they
  target the repo; large or binary files go to the kept folder instead), repoint the handoff and commit before
  reporting done.
- **A claimed body stays unedited:** cite the copy in the report and the successor.

No handoff step needs a scratch folder: pass small JSON inline to `coordinator-invoke`, and use the decisions file at
the path the brief names.

## Before a session closes: save, then clear

A folder a session made under `paths.scratch_root`, `paths.build_root` or `paths.durable_root` is that session's to settle
before it closes, in this order:

1. **Save.** Anything a record in any repo on the box cites, or a successor needs, goes to its kept home, and the
   citation moves with it (above). A check that could not finish counts as "needed", never as free to delete.
2. **Clear.** The session then deletes only its own remaining folders, each named in full after looking inside. A
   delete ban on the box wins: list the folders in the close report instead.
3. **State what stays.** A folder left on purpose has a named reason and an end condition in the close report or the handoff.

- **A regular build** replaces the last one in place and stays: it is not a leftover. A one-off build goes under
  scratch; one found under `paths.build_root` is a leftover.
- **A rescue copy** (a backup made before a risky step) names, where it is made, what it protects and the event that
  ends it. Its maker, or the successor the handoff names, deletes it when that event happens.
- **A folder with no known owner** is reported with its size and never deleted automatically. Its repo's EM decides.

**To see what is there,** call `coordinator-invoke box.root_inventory '{}'`, passing `cursor` back until `complete` is
true. It lists each entry of the scratch, build and durable roots with size, age, owner and use, and deletes nothing. It is not a delete list:

- `citations_checked` false means list or report the entry, never delete it. That includes `owner_not_found`. A delete
  needs its own check for mentions first (project-rag path citations), and `not_checked` means keep.
- `refusal_lists` other than `ok` means names only, nothing was opened: keep every entry.
- An unfinished size, an unchecked use or an `unknown` owner means keep.
