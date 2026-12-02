---
segment_id: diff-incoming-triage
surface: diff
class: protected
order: 60
---

- _Performative-agreement urge?_ ("you're absolutely right!", "great catch!", "thanks for catching that") _(`--surface diff`)_
  → STOP. Delete the urge. State the fix factually.

**`--surface diff` — executor brief out-of-scope reminder.** An executor brief built from these findings includes: removing/weakening production safeguards to satisfy pre-existing test mocks is OUT OF SCOPE. Tests follow production; surface the conflict instead.

- _Premise / hypothesis question?_ (reviewer challenges the artifact's framing, or claims a bug/gap where the artifact is correct) _(`--surface diff`)_
  → Read the cited code at the cited line, not the reviewer's paraphrase. Confirm or revise the premise either way.
- _Worker Dispatch Recommendations block present?_ _(`--surface diff`)_
  → Both workers are in scope (`security-audit-worker`, `doc-link-checker`); reviewers name only those that fire on this diff. For test evidence, the EM runs the recommended invocation, captures stdout/stderr to a file, and runs `"$_py" <plugin-root>/bin/weekly-gate-tests.py --test-output` on it.
