---
segment_id: tripwire-installs
class: protected
order: 5
situation: tripwire-offer
---
**Windows console-subprocess tripwire** (`.sh`-only). Copy `tests/templates/test_no_bare_console_subprocess.py` to `tests/test_no_bare_console_subprocess.py` and `coordinator/tests/templates/_tripwire_root.py` beside it (no-clobber); customize `PREFIXES`/`EXACT_FILES`; verify with `python tests/test_no_bare_console_subprocess.py`. Markers: `# popup-intentional-last-resort`, `# popup-safe-env-suppressed`; retired `# noqa: bare-subprocess-windows` is NOT honoured.