#!/usr/bin/env python3
"""Check if ruff except-tuple bug is fixed upstream.

ruff 0.17.x incorrectly reformats `except (A, B):` to `except A, B:`
(Python 2 syntax, invalid in Python 3).

This script returns:
- exit 1 (failure) if bug is STILL PRESENT
- exit 0 (success) if bug is FIXED upstream
"""

import tempfile
import subprocess
import sys
from pathlib import Path

code = "try:\n pass\nexcept (OSError, ValueError):\n pass"

with tempfile.NamedTemporaryFile(mode="w", suffix=".py", delete=False) as f:
    f.write(code)
    fname = f.name

result = subprocess.run(["uv", "run", "ruff", "format", fname], capture_output=True, text=True)

if "except OSError, ValueError:" in Path(fname).read_text():  # noqa: PTH123
    print("Ruff bug STILL PRESENT: reformats except-tuple to Python 2 syntax")  # noqa: T201
    sys.exit(1)
else:
    print("Ruff bug FIXED upstream! Remove # fmt: skip from except clauses.")  # noqa: T201
    sys.exit(0)
