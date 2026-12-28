"""The programs of these skills are imported by their file names."""

import sys
from pathlib import Path

for skill in ("ask-the-crew", "attention-to-detail", "handoff", "is-it-stuck", "persona-test"):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "skills" / skill))
