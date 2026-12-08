"""Reconstruct candidate game-state transitions from free scouting OCR."""
import csv
import json
import re
import sys
from pathlib import Path

root = Path(sys.argv[1])
rows = json.loads((root / "timeline.json").read_text())
down_pattern = re.compile(r"\b([1-4])(?:ST|ND|RD|TH)\s*(?:&|AND)\s*(\d{1,2}|GOAL)\b", re.I)
events = []
previous = None
pending = None
count = 0
for row in rows:
    raw = row.get("ocr", "")
    matches = set((m.group(1), m.group(2).upper()) for m in down_pattern.finditer(raw))
    if len(matches) != 1:
        pending, count = None, 0
        continue
    state = next(iter(matches))
    if state != pending:
        pending, count, first = state, 1, row
    else:
        count += 1
    if count != 2:
        continue
    if previous is not None and state != previous:
        events.append({
            "timestamp": first["timestamp"],
            "seconds": first["seconds"],
            "previous_down_distance": " & ".join(previous),
            "observed_down_distance": " & ".join(state),
            "frame": first["frame"],
            "confirmation_frame": row["frame"],
            "status": "unverified state transition",
            "description": "Possible play or game-state change; review video. Exact outcome unknown."
        })
    previous = state

(root / "play-by-play.json").write_text(json.dumps(events, indent=2))
fields = ["timestamp","seconds","previous_down_distance","observed_down_distance","frame","confirmation_frame","status","description"]
with (root / "play-by-play.csv").open("w", newline="") as f:
    writer = csv.DictWriter(f, fieldnames=fields)
    writer.writeheader()
    writer.writerows(events)
lines = ["# Candidate play-by-play", "", "Two consecutive matching OCR readings are required. These are not verified snaps. Repeated downs, penalties, menus, missed readings and possession changes can distort the timeline.", ""]
for e in events:
    lines.append(f"- {e['timestamp']}: {e['previous_down_distance']} -> {e['observed_down_distance']} (review {e['frame']})")
if not events:
    lines.append("No stable transitions detected. Manual video review required.")
(root / "play-by-play.md").write_text("\n".join(lines))
print(f"Found {len(events)} candidate state transitions.")
