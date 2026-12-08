import sys, re, json, subprocess
from pathlib import Path
from faster_whisper import WhisperModel

video = Path(sys.argv[1])
root = Path(sys.argv[2])
out = root / "highlights"
out.mkdir(exist_ok=True)
model = WhisperModel("base.en", device="cpu", compute_type="int8", cpu_threads=2)
segments, _ = model.transcribe(str(video), language="en", vad_filter=True)
patterns = {
    "spectacular catch": r"mossed|one.hand(?:ed)?|spectacular catch|incredible catch|contested catch",
    "elusive run": r"broken tackle|breaks? (?:a|the) tackle|spin move|juke|ankle",
    "scoring": r"touchdown",
    "defense": r"intercept(?:ed|ion)?|fumble|big hit|sacked",
    "sideline catch": r"toe.tap|both feet|sideline catch",
    "excitement": r"unbelievable|incredible|what a play|are you kidding"
}
transcript, candidates = [], []
for s in segments:
    row = {"start":round(s.start,2),"end":round(s.end,2),"text":s.text.strip()}
    transcript.append(row)
    labels = [k for k,p in patterns.items() if re.search(p,s.text,re.I)]
    if labels:
        candidates.append(dict(row, labels=labels, status="unverified audio cue"))
(out/"transcript.json").write_text(json.dumps(transcript,indent=2))
# Merge nearby cues so one moment does not generate many clips.
groups = []
for c in candidates:
    if groups and c["start"]-groups[-1]["end"] < 12:
        g=groups[-1]
        g["end"]=c["end"]
        g["labels"]=sorted(set(g["labels"]+c["labels"]))
        g["text"]+=" "+c["text"]
    else:
        groups.append(dict(c))
priority=lambda g: (any(x in g["labels"] for x in ["spectacular catch","elusive run","sideline catch"]),len(g["labels"]))
selected=sorted(sorted(groups,key=priority,reverse=True)[:20],key=lambda g:g["start"])
for i,g in enumerate(selected,1):
    start=max(0,g["start"]-12)
    duration=min(45,g["end"]-start+8)
    clip=out/f"candidate-{i:02}.mp4"
    p=subprocess.run(["ffmpeg","-nostdin","-y","-loglevel","error","-ss",str(start),"-i",str(video),"-t",str(duration),"-vf","scale=854:-2","-c:v","libx264","-preset","veryfast","-crf","25","-c:a","aac",str(clip)])
    if p.returncode==0:
        g["clip"]=clip.name
        g["clip_start"]=start
(out/"candidates.json").write_text(json.dumps(groups,indent=2))
(out/"selected.json").write_text(json.dumps(selected,indent=2))
lines=["# Highlight candidates","Audio cues only. Verify video before claiming a catch, juke, player identity or outcome.",""]
for g in selected:
    lines.append(f"- {g['start']:.1f}s: {', '.join(g['labels'])} | {g['text']} | {g.get('clip','clip unavailable')}")
(out/"report.md").write_text("\n".join(lines))
