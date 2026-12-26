"""Check evidence explicitly because the upstream CLI can swallow exceptions."""
from pathlib import Path
import re
import sys

log = Path(sys.argv[1]).read_text(errors="replace")
for label in ("OFFLINE_MOTION", "SCENE_CHECK_PASS"):
    layouts = sorted(map(int, re.findall(rf"{label} (\d+)\b", log)))
    if layouts != list(range(6)):
        sys.exit(f"Expected layouts 0 through 5 exactly once for {label}, got {layouts}")
for line in log.splitlines():
    if "OFFLINE_MOTION " in line:
        if line.count("'status': 'completed'") != 3 or " done " not in line:
            sys.exit(f"Incomplete command sequence: {line}")
print("Verified camera, hold and motion checks on all six layouts")
