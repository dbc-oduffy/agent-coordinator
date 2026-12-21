---
purpose: Types the three repo-setup lane files so a caller can fire `repo-setup-assemble` unattended with every `round_trip` judgment point pre-answered.
contract_version: "1.0.0"
---

# repo-setup lane contract

A lane is a **pre-answered round-trip set**, not a preset (a recommendation alone does not answer a `round_trip` point: an unattended consumer halts on any `judgment_points` entry): all five `round_trip` rows answered as `round_trip_directives[]` (`step_id`, `value`, `resolves`), differing from every other lane in at least one value. Lanes: `new-project.yaml`, `add-existing-project.yaml` (Phase 1.5 `ratify`), `add-repo.yaml` (`published-artifact` (b); `p1.classification-branch-b-stop` halts).

`round_trip`: `p1.repo-classification-ask`, `p15.ratification-ask`, `p2.ask-project-name`, `p2.ask-project-type`, `p2.ask-workstreams`.

`terminal_offer_defaults[]` holds each lane's terminal-offer policy; the ids it must cover are the `p3*`/`tw.*` offer steps the three lane files already list (`p3x.memo-destination-offer`, `tw.windows-console-offer`, ...). `second_phase_deferred` (every lane; named, not pre-answered): the `p15.*` substrate/peer-extraction/propose steps and the `tw.*` spawn-gate and windows-console customize/tagging steps.

## UNATTENDED-HALT SET

Never pre-answered; returned unresolved: `p3j.1-test-cmd-detect`, `p3m.verify-reachability`, `tw.windows-console-verify-run`, `batch.hook-respect`.

## Roster

`roster_slots:` is data: integer 1-based `slot`; `pickup_ready_condition` is `"immediate"` for slot 1, else `"after: <N>"` (enforced by `coordinator/tests/test_repo_setup_assemble_delivery_seam.py`). A repo with no `repos.<key>` entry resolves `incomplete`; an onboarded repo exits 0 `already-onboarded`.
