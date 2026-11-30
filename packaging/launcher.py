"""Entry point for the packaged executable (see packaging/jobapp.spec).

Double-clicking the executable starts the UI; CLI commands still work from a terminal,
e.g. ``jobapp.exe seed-demo`` or ``jobapp.exe run --demo``.
"""

import multiprocessing
import sys
import traceback


def _main() -> int:
    from jobapp.cli import main

    try:
        main()
    except SystemExit as exc:
        return exc.code if isinstance(exc.code, int) else 0
    except Exception:
        traceback.print_exc()
        # Keep a double-clicked console window open so the error can be read.
        if sys.stdin is not None and sys.stdin.isatty():
            input("\njobapp could not start. Press Enter to close this window...")
        return 1
    return 0


if __name__ == "__main__":
    multiprocessing.freeze_support()
    sys.exit(_main())
