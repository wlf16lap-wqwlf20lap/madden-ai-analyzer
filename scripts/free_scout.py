import csv
import json
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from PIL import Image, ImageDraw, ImageOps

root = Path(sys.argv[1])
interval = int(sys.argv[2])
video_id = sys.argv[3]
frames = sorted((root / "frames").glob("*.jpg"))
if not frames:
    raise RuntimeError("No gameplay frames extracted")

def stamp(t):
    return f"{t//3600:02}:{t//60%60:02}:{t%60:02}"

def scan(pair):
    i, path = pair
    seconds = i * interval
    with Image.open(path) as im:
        gray = ImageOps.autocontrast(ImageOps.grayscale(im))
        # Full frame OCR avoids assuming a fixed scoreboard layout.
        result = subprocess.run(
            ["tesseract", "stdin", "stdout", "--psm", "11"],
            input=to_png(gray), capture_output=True, timeout=45
        )
        if result.returncode:
            return {"seconds": seconds, "timestamp": stamp(seconds), "frame": path.name,
                    "ocr": "", "candidates": "", "error": "OCR failed"}
    raw = result.stdout.decode("utf-8", errors="replace").strip()
    terms = re.findall(r"\b(?:TOUCHDOWN|INTERCEPTION|FUMBLE|SACK|FINAL|HALFTIME|PASSING|RUSHING|[1-4](?:ST|ND|RD|TH)\s*(?:&|AND)\s*\d+)\b", raw, re.I)
    return {"seconds": seconds, "timestamp": stamp(seconds), "frame": path.name,
            "ocr": raw, "candidates": "; ".join(dict.fromkeys(x.upper() for x in terms)), "error": ""}

def to_png(im):
    from io import BytesIO
    b = BytesIO()
    im.save(b, format="PNG")
    return b.getvalue()

def safe_scan(pair):
    try:
        return scan(pair)
    except Exception as e:
        i, path = pair
        return {"seconds": i*interval, "timestamp": stamp(i*interval), "frame": path.name,
                "ocr": "", "candidates": "", "error": type(e).__name__}

with ThreadPoolExecutor(max_workers=2) as pool:
    rows = list(pool.map(safe_scan, enumerate(frames)))

with (root / "timeline.csv").open("w", newline="", encoding="utf-8") as f:
    writer = csv.DictWriter(f, fieldnames=list(rows[0]))
    writer.writeheader()
    writer.writerows(rows)
(root / "timeline.json").write_text(json.dumps(rows, indent=2), encoding="utf-8")

candidates = [r for r in rows if r["candidates"]]
# Include nearby frames and the last minute even when OCR misses an event.
indices = set(range(max(0,len(rows)-max(1,60//interval)),len(rows)))
for r in candidates:
    i = r["seconds"]//interval
    indices.update(range(max(0,i-1),min(len(rows),i+2)))
selected = sorted(indices)
sheets = root / "review"
sheets.mkdir(exist_ok=True)
for start in range(0,len(selected),12):
    sheet = Image.new("RGB",(1280,6*390),"#111111")
    draw = ImageDraw.Draw(sheet)
    for j,i in enumerate(selected[start:start+12]):
        with Image.open(frames[i]) as im:
            im.thumbnail((640,360))
            x,y=(j%2)*640,(j//2)*390
            sheet.paste(im,(x,y))
            draw.text((x+8,y+365),rows[i]["timestamp"]+" "+rows[i]["candidates"][:65],fill="white")
    sheet.save(sheets/f"review-{start//12+1:03}.jpg",quality=90)

lines = ["# Madden scouting evidence", "", f"Broadcast: https://www.twitch.tv/videos/{video_id}",
         f"Frames: {len(rows)} | Interval: {interval}s | OCR errors: {sum(bool(r['error']) for r in rows)}",
         "", "## Candidate events (unverified OCR, not confirmed plays)",
         "Review screenshots before assigning scores, players, or play outcomes. Repeated text may refer to the same event.", ""]
for r in candidates:
    t=r["seconds"]
    lines.append(f"- [{r['timestamp']}](https://www.twitch.tv/videos/{video_id}?t={t}s): {r['candidates']} ({r['frame']})")
lines += ["", "## Review files", "timeline.csv and timeline.json contain raw OCR; review/ contains candidate and closing frames.",
          "No final score, formation, coverage, or player statistic is automatically certified. Sampling can miss plays."]
(root / "scouting-report.md").write_text("\n".join(lines), encoding="utf-8")
print(f"Processed {len(rows)} frames; {len(candidates)} OCR candidate frames.")
