"""Add the planted slowdown used by the speed-claim tests to a copy of the source.

Inserts a busy loop after image preparation in native/src/inference.cpp, compiled
only when ASL_BUSY_ITERS is defined (for example -DASL_BUSY_ITERS=520000ULL). The
loop changes no output. Use it on a separate checkout, never on the tool itself.

    python native/tools/busy_loop_patch.py /path/to/copy-of-repo
"""

from __future__ import annotations

import sys
from pathlib import Path

ANCHOR = "        const auto preprocessed = Clock::now();\n"
LOOP = (
    "#ifdef ASL_BUSY_ITERS\n"
    "        { volatile unsigned long long sink = 0;\n"
    "          for (unsigned long long i = 0; i < ASL_BUSY_ITERS; ++i) sink = sink + i; }\n"
    "#endif\n"
)


def main() -> None:
    path = Path(sys.argv[1]) / "native/src/inference.cpp"
    source = path.read_text()
    if source.count(ANCHOR) != 1:
        raise SystemExit("anchor not found exactly once")
    path.write_text(source.replace(ANCHOR, LOOP + ANCHOR))


if __name__ == "__main__":
    main()
