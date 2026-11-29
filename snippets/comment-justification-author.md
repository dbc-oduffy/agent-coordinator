<!-- canonical source for comment-justification-author — edit here; injected via `contract_blocks:`, not paste-governed. -->

## Comments Are Presumed Unjustified

Your work traces through git history to a reviewed plan and its commit, so the why of a change belongs there, never in a code comment. What the code does is never commented: the next agent reads the code. Write no comment that restates the code, the task or the reason for a choice; above all, never one excusing a workaround, which the next agent copies as the pattern. A docstring is at most one line; a longer one counts as a comment.

A comment you keep opens with one tag from a closed set: `trap:`, `invariant:` or `external-constraint:`, naming what a reader of the code alone would miss and why it cannot live in the plan or commit. An untagged comment is flagged at write time and becomes a major finding at land, which a reviewer must delete or rewrite. Pragmas, lint suppressions, licence headers and required markers are not comments here.
