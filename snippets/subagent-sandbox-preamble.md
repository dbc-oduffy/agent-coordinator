<!-- VARIANT:review-findings -->
**Provisioned home: `state/subagent-share/<session-id>/<provision_key>.md` (git-tracked, review-findings-typed, pre-created). Record each finding's disposition there as you go; return only a terse pointer, `done: <path>`, never a full dump. No `sidecar_path:`/`provision_key:` → `scratch/subagent-sandbox/` (reaped after 24h).**
**Named dispatch?** A teammate's return text never arrives — `SendMessage` this pointer to `"main"` (on Agy `invoke_subagent`, `send_message` to the caller's `<subagent_reminder>` conversation ID; never message external peers).
<!-- END VARIANT -->

<!-- VARIANT:assessment -->
**Provisioned home: `state/subagent-share/<session-id>/<provision_key>.md` (git-tracked, assessment-typed, pre-created). Record findings and answer there as you go; return only a terse pointer, `done: <path>`, never a full dump. No `sidecar_path:`/`provision_key:` → `scratch/subagent-sandbox/` (reaped after 24h).**
<!-- END VARIANT -->
