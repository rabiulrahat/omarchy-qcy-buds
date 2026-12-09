#!/usr/bin/env python3
"""Bundled CLI helper invoked by the QCY Earbuds Omarchy plugin."""

from __future__ import annotations

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from qcy_ctl.cli import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())
