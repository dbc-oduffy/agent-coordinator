"""Single registered hook entry per event: ``hook-dispatch.py <Event>`` runs every manifest handler in-process.

Reads the hook payload from stdin, hands it to ``_inproc_dispatch.run_chain`` and relays the merged response.
Fail-open: a missing manifest, an unknown event or an unexpected error exits 0 with a stderr banner.
"""
import os
import sys


_REAL_EXIT = os._exit  # trap: run_script swaps os._exit while a handler runs; the watchdog needs the real one


def _relay(result) -> None:
    if result.stdout:
        sys.stdout.write(result.stdout)
        sys.stdout.flush()
    if result.stderr:
        sys.stderr.write(result.stderr)
        sys.stderr.flush()


def _timeout_exit(result) -> None:
    # trap: a running handler has swapped sys.stdout/stderr, so write the process fds directly.
    if result.stdout:
        os.write(1, result.stdout.encode("utf-8", "replace"))
    if result.stderr:
        os.write(2, result.stderr.encode("utf-8", "replace"))
    _REAL_EXIT(0)


def main(argv, stdin_bytes, manifest=None, scripts_dir=None, production=False) -> int:
    """Run the chain for ``argv[0]`` (the event name) and write its response; returns the exit code.

    ``--python-hooks`` marks a start from ``hooks.python.json``, for ``hook-launch-select.py``.
    ``--only a,b`` after the event runs just those handlers; ``--no-rewrite`` drops their ``updatedInput``. ``production`` arms the per-handler watchdog and detaches async handlers; the script entry sets it."""
    here = os.path.dirname(os.path.abspath(__file__))
    if here not in sys.path:
        sys.path.insert(0, here)
    _inproc_dispatch = None
    try:
        import _inproc_dispatch

        if not argv:
            sys.stderr.write("COORDINATOR HOOK DISPATCH: no event argument -- failing OPEN\n")
            return 0
        os.environ["COORDINATOR_PYTHON_HOOKS"] = "1" if "--python-hooks" in argv[1:] else ""
        only = None
        if "--only" in argv[1:]:
            at = argv.index("--only") + 1
            only = [n for n in (argv[at] if at < len(argv) else "").split(",") if n]
        result = _inproc_dispatch.run_chain(argv[0], stdin_bytes, manifest=manifest, scripts_dir=scripts_dir,
                                            on_timeout=_timeout_exit if production else None, detach_async=production,
                                            only=only, no_rewrite="--no-rewrite" in argv[1:])
    except Exception as exc:
        if (_inproc_dispatch is not None and argv and argv[0] == "PreToolUse"
                and _inproc_dispatch.is_workflow_submission(stdin_bytes)):
            sys.stdout.write(_inproc_dispatch.workflow_deny("hook dispatcher failed: %s" % type(exc).__name__))
            return 0
        sys.stderr.write("COORDINATOR HOOK DISPATCH: %s: %s -- failing OPEN\n" % (type(exc).__name__, exc))
        return 0
    _relay(result)
    return result.exit_code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:], sys.stdin.buffer.read(), production=True))
