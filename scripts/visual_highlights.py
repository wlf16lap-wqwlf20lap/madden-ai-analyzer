import sys, json, math
from pathlib import Path
import cv2
import numpy as np
from PIL import Image, ImageDraw

root=Path(sys.argv[1])
items=json.loads((root/"selected.json").read_text())
results=[]
for i,item in enumerate(items,1):
    clip=root/item.get("clip","missing.mp4")
    cap=cv2.VideoCapture(str(clip))
    if not cap.isOpened():
        continue
    fps=cap.get(cv2.CAP_PROP_FPS) or 30
    stride=max(1,round(fps/5))
    prev=None
    samples=[]
    n=0
    while True:
        ok,frame=cap.read()
        if not ok: break
        if n%stride==0:
            small=cv2.resize(frame,(320,180))
            gray=cv2.cvtColor(small,cv2.COLOR_BGR2GRAY)
            if prev is not None:
                flow=cv2.calcOpticalFlowFarneback(prev,gray,None,.5,3,15,3,5,1.2,0)
                mag=np.linalg.norm(flow,axis=2)
                # Remove median camera motion; remaining motion is not player identity.
                residual=flow-np.median(flow.reshape(-1,2),axis=0)
                activity=float(np.percentile(np.linalg.norm(residual,axis=2),90))
                cut=float(np.mean(cv2.absdiff(prev,gray)))
                samples.append({"seconds":round(n/fps,2),"activity":round(activity,3),"scene_change_candidate":cut>45})
            prev=gray
        n+=1
    cap.release()
    peaks=sorted([s for s in samples if not s["scene_change_candidate"]],key=lambda s:s["activity"],reverse=True)
    chosen=[]
    for p in peaks:
        if all(abs(p["seconds"]-q["seconds"])>1.5 for q in chosen):
            chosen.append(p)
        if len(chosen)>=4: break
    sheet=Image.new("RGB",(960,4*300),"#111111")
    draw=ImageDraw.Draw(sheet)
    cap=cv2.VideoCapture(str(clip))
    for j,p in enumerate(sorted(chosen,key=lambda p:p["seconds"])):
        for k,offset in enumerate([-0.5,0.5]):
            t=max(0,p["seconds"]+offset)
            cap.set(cv2.CAP_PROP_POS_MSEC,t*1000)
            ok,frame=cap.read()
            if ok:
                im=Image.fromarray(cv2.cvtColor(frame,cv2.COLOR_BGR2RGB))
                im.thumbnail((480,270))
                sheet.paste(im,(k*480,j*300))
                draw.text((k*480+5,j*300+272),f"VOD {item.get('clip_start',0)+t:.1f}s",fill="white")
    cap.release()
    sheetname=f"visual-review-{i:02}.jpg"
    sheet.save(root/sheetname)
    labels=item["labels"]
    lines={"spectacular catch":"What a catch candidate! Review the receiver and defender at the catch point.",
           "elusive run":"Possible tackle-breaking or elusive run. Check the ball carrier.",
           "sideline catch":"Possible sideline grab. Check possession and foot placement.",
           "scoring":"Potential scoring highlight. Verify the scoreboard.",
           "defense":"Potential defensive highlight. Verify the outcome.",
           "excitement":"Exciting commentary cue. Review the action."}
    results.append(dict(item, motion_peaks=chosen, review_sheet=sheetname,
                        commentary_candidates=[lines[x] for x in labels if x in lines],
                        verification="Audio and motion evidence only; play type, player and team not confirmed"))
(root/"visual-analysis.json").write_text(json.dumps(results,indent=2))
report=["# Visual highlight review","Motion peaks are not proof of a specific football action. Camera movement and replays can cause false positives.",""]
for r in results:
    report += [f"## {r['start']:.1f}s — {', '.join(r['labels'])}",f"Review: {r['review_sheet']} | {r['clip']}",*r["commentary_candidates"],""]
(root/"visual-report.md").write_text("\n".join(report))
