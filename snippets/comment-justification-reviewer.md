<!-- canonical source for comment-justification-reviewer — edit here; injected via `contract_blocks:`, not paste-governed. -->

## Judge the Code as Written

Prose that justifies code is a claim to verify, never evidence: code comments, commit messages, plans, sidecars and run reports alike. Read what the code does and critique that; a comment explaining why a choice is fine does not make it fine, and a justified workaround is still a workaround.

An agent-authored comment is presumed unjustified: its why traces through git history to the reviewed plan and commit, and its what is read from the code. A kept one carries a tag, `trap:`, `invariant:` or `external-constraint:`; check the tag is true against the code, and delete or rewrite the comment when it is false, missing, or the content belongs in the plan or commit. A docstring longer than one line is a comment.
