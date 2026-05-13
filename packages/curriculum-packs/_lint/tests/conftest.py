"""Make the parent `_lint` directory importable as a flat module.

The pack directory is `packages/curriculum-packs/` (hyphenated, not a valid
Python package name), so we adjust sys.path here rather than restructure
the tree.
"""

from __future__ import annotations

import sys
from pathlib import Path

LINT_DIR = Path(__file__).resolve().parent.parent
if str(LINT_DIR) not in sys.path:
    sys.path.insert(0, str(LINT_DIR))
