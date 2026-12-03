"""Nexus backend package (FastAPI service).

Ensures the project root is importable so backend modules can import the
shared ``core`` package (LLM engine, and later agent/tools).
"""

from __future__ import annotations

import sys
from pathlib import Path

# nexus_backend/ -> backend/ -> app/ -> <project root>
_PROJECT_ROOT = Path(__file__).resolve().parents[3]
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

__version__ = "0.1.0"
