"""The ``dlns`` command: one entry point for the pipeline's four steps.

Each step keeps its own argument parser and ``main(argv)``; this module only dispatches, and
imports a step lazily so that ``dlns build`` and ``dlns export`` never load the HTTP client.

    dlns discover [...]        candidates from dlns-stats into the registry (network)
    dlns ingest sync [...]     fetch, archive and enrich pending games (network)
    dlns build [...]           registry + archive -> DuckDB (offline)
    dlns export [...]          DuckDB -> facts and page JSON (offline)
"""

from __future__ import annotations

import importlib
import sys
from collections.abc import Callable, Sequence

#: Step name -> (module whose ``main(argv)`` runs it, one-line help).
STEPS: dict[str, tuple[str, str]] = {
    "discover": ("dlns.discover", "find tournament games in dlns-stats (network)"),
    "ingest": ("dlns.ingest", "fetch, archive and enrich games: sync, reenrich, reset (network)"),
    "build": ("dlns.build", "build the DuckDB file from registry and archive (offline)"),
    "export": ("dlns.export", "export facts and page JSON from the database (offline)"),
}


def _usage() -> str:
    width = max(len(name) for name in STEPS)
    lines = ["usage: dlns <step> [options]", "", "steps:"]
    lines += [f"  {name:<{width}}  {help_}" for name, (_, help_) in STEPS.items()]
    lines += ["", "Run 'dlns <step> --help' for the options of a step."]
    return "\n".join(lines)


def main(argv: Sequence[str] | None = None) -> int:
    """Dispatch to a pipeline step; return its exit code (2 for a bad step name)."""
    args = list(sys.argv[1:] if argv is None else argv)
    if not args or args[0] in {"-h", "--help"}:
        print(_usage())
        return 0 if args else 2
    step, rest = args[0], args[1:]
    if step not in STEPS:
        print(f"dlns: unknown step {step!r}\n\n{_usage()}", file=sys.stderr)
        return 2
    run: Callable[[Sequence[str]], int] = importlib.import_module(STEPS[step][0]).main
    return run(rest)


if __name__ == "__main__":
    raise SystemExit(main())
