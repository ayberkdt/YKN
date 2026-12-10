"""Make the flat prototype modules importable when pytest runs from the root."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
