"""Kimmy control app: a control screen for the Kimmy arm (simulator now, real arm later) with an optional
Claude Opus "test pilot" that sees through the cameras and picks checked actions.

Run from product/control:  python -m kimmy_control  (see README.md)
"""

from __future__ import annotations

import sys
from pathlib import Path

_PRODUCT = Path(__file__).resolve().parents[2]
for _p in (_PRODUCT / "sim", _PRODUCT / "teach"):  # robotonic_sim (arm model), retarget.fastik (IK)
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))
