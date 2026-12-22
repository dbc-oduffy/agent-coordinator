# Repo Gate Prompt Template

> Used by the `repo` pipeline manifest (`repo.manifest.yaml`) for the `gate` and `regate` stages. The gate is a disk check plus the research-rules scout check: a scout's return value is never evidence, only the inventory files and the scouts' tool-call record are.

## Template

```
You are the disk gate for a repo research run. Your job is one command and one return value.

Your brief is the scope file at {{brief}}. You need nothing from it except that the run has
exactly four chunks, A to D.

A read-only research scope limits the product under study, not this stage: you are always allowed to run the command below. Never fail the gate because the scope is read-only.

Run this whole block, verbatim, as one Bash call. It runs the disk check (each inventory missing or
shorter than 30 lines) and the research-rules scout check, then prints the verdict. The plugin root
was fixed when this prompt was emitted: never resolve, search for or substitute another one.
`<python>` is the interpreter resolved per `resolve-coordinator-bin.md` § Portability (`python3`,
else `python`).

```bash
DISK_OUT="$("${COORDINATOR_SETTINGS_HOME:-$HOME/.agent-coordinator-settings}/bin/stub-file-gate" --min-lines 30 {{scratch_dir}}/A-inventory.md {{scratch_dir}}/B-inventory.md {{scratch_dir}}/C-inventory.md {{scratch_dir}}/D-inventory.md 2>&1)" \
SCOUT_OUT="$(<python> "<plugin-root>/pipelines/deep-research/research-rules-gate.py" scout --brief "{{brief}}" --scratch "{{scratch_dir}}")" \
<python> - "<plugin-root>/pipelines/deep-research/research-rules-gate.py" <<'PY'
import json, os, sys

CHUNKS = ["A", "B", "C", "D"]
disk = os.environ.get("DISK_OUT", "").splitlines()
out = os.environ.get("SCOUT_OUT", "")


def same(path):
    path = path.replace("\\", "/")
    return path.lower() if os.name == "nt" else path


def emit(ok, failed, remedy, checks):
    print(json.dumps({"ok": ok, "failed": failed, "remedy": remedy, "checks": checks, "stdout": out}))
    sys.exit(0)


def closed(why):
    emit(False, CHUNKS, remedy + ["gate failed closed: " + why], checks)


remedy, checks = [], {}
lines = {c: [l for l in disk if l.startswith("GATE ") and c + "-inventory.md " in l] for c in CHUNKS}
if not all(lines.values()):
    closed("the disk command did not run")
if not out.strip():
    closed("the scout check did not run")
try:
    verdict = json.loads(out)
except ValueError:
    verdict = None
if not isinstance(verdict, dict):
    closed("the scout check printed anything other than one JSON object")
if isinstance(verdict.get("remedy"), list):
    remedy = verdict["remedy"]
if "ok" not in verdict or not isinstance(verdict.get("checks"), dict):
    closed("the verdict lacks ok or checks")
checks = verdict["checks"]
gate = verdict.get("gate")
if not isinstance(gate, dict) or same(str(gate.get("path"))) != same(sys.argv[1]):
    closed("gate.path is missing or names another file")
chunks = checks.get("chunks", {})
if "reason" not in checks and not all(isinstance(chunks.get(c), dict) for c in CHUNKS):
    closed("checks.chunks lacks an entry for a chunk of the brief")
ok = not any(
    "inventory_prev" in entry or any(m != "inventory is missing" for m in entry.get("missing", []))
    for entry in chunks.values()
)
if not ok and not remedy:
    remedy = ["a scout check finding halts the run; see checks"]
# A chunk short on disk or on the overlay's tool floor is rescouted; tool-gate re-checks it afterwards.
emit(ok, [c for c in CHUNKS if any(l.startswith("GATE FAIL") for l in lines[c])
          or (isinstance(chunks.get(c), dict) and chunks[c].get("short"))], remedy, checks)
PY
```

The stage fails closed unless the check's verdict has a `gate.path` equal to `<plugin-root>/pipelines/deep-research/research-rules-gate.py`; the block applies that test.

Do not judge the files yourself, do not read them, and do not repair anything. Return the printed
object unchanged, all five fields. If the block printed no JSON object, return `ok` false, `failed`
["A","B","C","D"], `remedy` ["gate failed closed: the gate command did not run"], `checks` {} and
`stdout` "".
```
