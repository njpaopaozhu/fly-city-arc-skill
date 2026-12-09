#!/usr/bin/env python3
"""Detect and mathematically lock the 33 CityArc source shots to y=50.5%."""
from __future__ import annotations
import argparse, json, math, subprocess, sys
from pathlib import Path
import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

PACKAGE = Path(__file__).resolve().parents[1]
W, H = 1920, 1080
TX, TY = W * .5, H * .505

def detect_apex(rgb: np.ndarray, dark_video: bool = False) -> tuple[float, float, dict]:
    """Find the central arc silhouette, using a robust quadratic over edge candidates."""
    gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    if dark_video:
        # Per specification, Blender black-stage clips use the outermost luminous edge.
        center = gray[:, int(.45*W):int(.55*W)]
        ys = np.where(center > 18)[0]
        if len(ys) == 0:
            raise ValueError("no pixels above gray 18 in dark video center band")
        return W/2, float(ys.min()), {"method": "dark_video_threshold", "threshold": 18}
    smooth = cv2.GaussianBlur(gray, (0, 0), 1.15)
    gy = cv2.Sobel(smooth, cv2.CV_32F, 0, 1, ksize=3)
    # Compare each column with its own top background band so gradual sky gradients cancel.
    top = np.median(smooth[:int(.12*H), :], axis=0)
    diff = np.abs(smooth.astype(np.float32) - top[None, :])
    x0, x1 = int(.35*W), int(.65*W)
    y0, y1 = int(.28*H), int(.78*H)
    # Keep multiple edge candidates per column: the first skyline/cloud boundary
    # is often unrelated to the arc (for example, a sunset horizon above a bridge).
    # Collapse adjacent threshold hits to one local edge peak.
    candidates=[]
    for col in range(x0,x1,4):
        d=diff[y0:y1,col]; g=np.abs(gy[y0:y1,col])
        active=(d>20)&((g>7)|(d>48))
        idx=np.where(active)[0]
        if len(idx)==0: continue
        groups=np.split(idx,np.where(np.diff(idx)>2)[0]+1)
        for group in groups:
            if len(group):
                k=int(group[np.argmax(g[group])]); candidates.append((col,float(y0+k),float(g[k])))
    if len(candidates)<30: raise ValueError(f"insufficient silhouette candidates ({len(candidates)})")
    pts=np.asarray(candidates,dtype=np.float64); unique_x=np.unique(pts[:,0]);
    xc_all=pts[:,0]-W/2; y_all=pts[:,1]
    # Deterministic-seed RANSAC avoids skyline/cloud boundaries and isolated details.
    rng = np.random.default_rng(20261209)
    best_model=None; best_count=0; best_error=float("inf"); best_columns=None; hypotheses={}
    if len(pts) >= 3:
        for _ in range(5200):
            pick = rng.choice(len(pts), 3, replace=False)
            if len(set(pts[pick,0]))<3: continue
            try: candidate = np.polyfit(xc_all[pick], y_all[pick], 2)
            except np.linalg.LinAlgError: continue
            aa, bb, cc = candidate
            if aa <= 0: continue
            vx = W/2 - bb/(2*aa); vy = cc - bb*bb/(4*aa)
            if not (x0 <= vx <= x1 and y0 <= vy <= y1): continue
            residual = np.abs(y_all - np.polyval(candidate, xc_all))
            inliers = residual <= 8.0
            cols=np.unique(pts[inliers,0]); count=len(cols)
            err=float(np.median(residual[inliers])) if count else float("inf")
            key=int(round(vy/16.0))
            if count>=18 and (key not in hypotheses or count>hypotheses[key][0] or (count==hypotheses[key][0] and err<hypotheses[key][1])):
                hypotheses[key]=(count,err,candidate.copy(),cols.copy(),float(vx),float(vy))
            if count>best_count or (count==best_count and err<best_error):
                best_model=candidate; best_count=count; best_error=err; best_columns=cols
    # The required contour is the *outermost* upward-convex silhouette. When
    # both a bridge rail and its inner arch fit, choose the upper supported arc.
    credible=[v for v in hypotheses.values() if v[0]>=max(30,int(best_count*.35))]
    if credible:
        chosen=min(credible,key=lambda v:v[5])
        best_count,best_error,best_model,best_columns,_,_=chosen
    if best_model is None or best_count < 18:
        raise ValueError(f"robust convex arc fit found only {best_count} supporting columns")
    # Choose the nearest candidate edge per supporting x column and refine the fit.
    picked_x=[]; picked_y=[]
    for col in best_columns:
        sel=pts[pts[:,0]==col]; expected=float(np.polyval(best_model,col-W/2))
        q=sel[np.argmin(np.abs(sel[:,1]-expected))]
        if abs(q[1]-expected)<=8.0: picked_x.append(col); picked_y.append(q[1])
    x=np.asarray(picked_x,dtype=np.float64); y=np.asarray(picked_y,dtype=np.float64); xc=x-W/2
    keep=np.ones(len(x),dtype=bool)
    # Refine RANSAC consensus using MAD rejection.
    for _ in range(5):
        coeff = np.polyfit(xc[keep], y[keep], 2)
        residual = y - np.polyval(coeff, xc)
        med = np.median(residual[keep]); mad = np.median(np.abs(residual[keep] - med))
        new_keep = np.abs(residual - med) <= max(4.0, 3.0 * 1.4826 * mad)
        if new_keep.sum() < 18 or np.array_equal(new_keep, keep): break
        keep = new_keep
    coeff = np.polyfit(xc[keep], y[keep], 2)
    a, b, c = coeff
    if a <= 0:
        # If asymmetric edge picks make the fit concave, retain the central low edge cluster.
        central = np.abs(xc) <= W*.075
        if central.sum() >= 10:
            vals = y[central]
            return W/2, float(np.percentile(vals, 8)), {"method":"central_edge_fallback", "edge_samples":int(central.sum())}
        raise ValueError(f"quadratic is not upward convex (a={a:.6g})")
    xv = float(W/2 - b/(2*a)); yv = float(c - b*b/(4*a))
    if not (x0 <= xv <= x1 and y0 <= yv <= y1):
        raise ValueError(f"fitted apex outside search area: ({xv:.1f}, {yv:.1f})")
    residual = y - np.polyval(coeff, xc)
    return xv, yv, {"method":"top_band_diff_sobel_ransac_mad_quadratic", "edge_candidates":len(pts), "supporting_columns":best_count, "inliers":int(keep.sum()), "fit_a":float(a), "fit_median_abs_error_px":float(np.median(np.abs(residual[keep])))}

def get_middle_frame(path: Path) -> np.ndarray:
    cap = cv2.VideoCapture(str(path))
    if not cap.isOpened(): raise RuntimeError(f"cannot open {path}")
    n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT)); cap.set(cv2.CAP_PROP_POS_FRAMES, max(0, n//2))
    ok, bgr = cap.read(); cap.release()
    if not ok: raise RuntimeError(f"cannot read middle frame from {path}")
    return cv2.cvtColor(cv2.resize(bgr, (W,H), interpolation=cv2.INTER_LANCZOS4), cv2.COLOR_BGR2RGB)

def fit_frame(rgb: np.ndarray, shot: dict, cal: dict) -> tuple[np.ndarray, dict]:
    entry = cal[shot["shot_id"]]
    xv, yv = float(entry["xv"]), float(entry["yv"])
    s0 = max(1.0, TX/xv, (W-TX)/(W-xv), TY/yv, (H-TY)/(H-yv))
    s = s0 * 1.005 * float(entry.get("extra_scale", 1.0))
    matrix = np.array([[s, 0, TX-s*xv], [0, s, TY-s*yv]], dtype=np.float32)
    out = cv2.warpAffine(rgb, matrix, (W,H), flags=cv2.INTER_LANCZOS4, borderMode=cv2.BORDER_REPLICATE)
    if shot.get("needs_top_black_rolloff", False):
        yy = np.arange(H, dtype=np.float32) / H
        # smoothstep from zero at the top to unity by 4%; preserve true highlights.
        t = np.clip(yy / .04, 0, 1)
        weight = t*t*(3-2*t)
        lum = cv2.cvtColor(out, cv2.COLOR_RGB2GRAY)
        out = out.astype(np.float32)
        # Row broadcast, applying attenuation only to dark gray haze/noise; bright accents stay intact.
        rows = np.broadcast_to(weight[:,None,None], out.shape)
        low = lum < 80
        out[low] *= rows[low]
        out = np.clip(out, 0, 255).astype(np.uint8)
    else:
        low = None
    top = out[:int(.04*H)]
    topgray = cv2.cvtColor(top, cv2.COLOR_RGB2GRAY)
    metrics = {"s":float(s), "s_base":float(s0), "matrix":matrix.tolist(), "apex_output_px":[TX,TY],
               "coverage_scale_ok":bool(s >= s0*1.005 - 1e-7), "top_max_lowlight_after_rolloff":int(topgray[topgray < 80].max()) if np.any(topgray < 80) else 0,
               "top_max_luma":int(topgray.max()), "top_edge_max_luma":int(cv2.cvtColor(out[:1],cv2.COLOR_RGB2GRAY).max())}
    return out, metrics

def font(size=20):
    for p in [r"C:\Windows\Fonts\msyh.ttc", r"C:\Windows\Fonts\simhei.ttf", r"C:\Windows\Fonts\arial.ttf"]:
        if Path(p).exists(): return ImageFont.truetype(p, size)
    return ImageFont.load_default()

def make_montage(images, shots, metrics, cal, outpath, ids):
    sheet = Image.new("RGB", (2880,1620), (10,12,18)); draw = ImageDraw.Draw(sheet, "RGBA")
    f = font(18)
    for slot, sid in enumerate(ids):
        shot = next(s for s in shots if s["shot_id"]==sid)
        im = Image.fromarray(images[sid]).resize((960,540), Image.Resampling.LANCZOS)
        x, y = (slot%3)*960, (slot//3)*540
        sheet.paste(im,(x,y))
        draw.line((x,y+int(.505*540),x+959,y+int(.505*540)), fill=(255,0,24,255), width=3)
        draw.line((x+480,y,x+480,y+539), fill=(0,235,255,125), width=1)
        text=f"{sid} {shot.get('subject','')} | s={metrics[sid]['s']:.4f} | yv={cal[sid]['yv']/H*100:.2f}%"
        if shot.get("needs_top_black_rolloff"): text += f" | top={metrics[sid]['top_edge_max_luma']}"
        draw.rectangle((x+6,y+5,x+950,y+33), fill=(0,0,0,170)); draw.text((x+10,y+7),text,fill=(255,255,255,255),font=f)
    sheet.save(outpath, quality=94, subsampling=0)

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--project-dir", type=Path, default=Path.cwd(), help="Project directory (default: current directory)")
    ap.add_argument("--calibration", help="Optional calibration JSON path; relative paths use project directory")
    ap.add_argument("--redetect", action="store_true", help="ignore saved xv/yv and regenerate detections")
    args=ap.parse_args()
    root=args.project_dir.resolve(); data=json.loads((root/"timeline.json").read_text(encoding="utf-8")); shots=data["shots"]
    assets=root/"assets"; outdir=root/"locked_assets"; qa=root/"qa"; outdir.mkdir(exist_ok=True); qa.mkdir(exist_ok=True)
    calpath=Path(args.calibration) if args.calibration else root/"arc_calibration.json"; calpath=calpath if calpath.is_absolute() else root/calpath
    calibration={}
    if calpath.exists():
        try: calibration=json.loads(calpath.read_text(encoding="utf-8"))
        except Exception: calibration={}
    calibration.setdefault("metadata", {"target_x_px":TX,"target_y_px":TY,"target_x_ratio":.5,"target_y_ratio":.505,"frame_size":[W,H],"algorithm":"top-band diff + Sobel-y + MAD robust quadratic; dark MP4 threshold gray>18"})
    records={}; transformed={}
    for shot in shots:
        sid=shot["shot_id"]; video_src=assets/f"{sid}.mp4"
        src=video_src if video_src.exists() else next((assets/f"{sid}{ext}" for ext in (".png",".jpg",".jpeg",".webp") if (assets/f"{sid}{ext}").exists()),assets/f"{sid}.png")
        isvid=src.suffix.lower()==".mp4"
        if not src.exists(): raise FileNotFoundError(src)
        probe=get_middle_frame(src) if isvid else np.asarray(Image.open(src).convert("RGB").resize((W,H),Image.Resampling.LANCZOS))
        old=calibration.get(sid,{})
        if args.redetect or not all(k in old for k in ("xv","yv")):
            xv,yv,det=detect_apex(probe,dark_video=isvid)
            calibration[sid]={"xv":xv,"yv":yv,"extra_scale":1.0,"detection":det}
        else:
            # Keep recorded detector evidence, but allow direct manual xv/yv/scale tuning.
            xv,yv,det=float(old["xv"]),float(old["yv"]),old.get("detection",{"method":"manual_or_cached"})
        calibration[sid].setdefault("extra_scale",1.0)
        frame,met=fit_frame(probe,shot,calibration)
        records[sid]={**met,"source":src.name,"detection":det,"manual_xv_yv":[float(calibration[sid]["xv"]),float(calibration[sid]["yv"])],"warn":"WARN_HIGH_SCALE" if met["s"]>1.35 else None}
        transformed[sid]=frame
        if isvid:
            # Stream every decoded frame through the same transform and encode with FFmpeg.
            cap=cv2.VideoCapture(str(src)); fps=cap.get(cv2.CAP_PROP_FPS) or 24
            temp=outdir/f".{sid}_locked_temp.mp4"
            cmd=["ffmpeg","-y","-f","rawvideo","-pix_fmt","rgb24","-s",f"{W}x{H}","-r","24","-i","-","-an","-c:v","libx264","-crf","15","-pix_fmt","yuv420p","-movflags","+faststart",str(temp)]
            proc=subprocess.Popen(cmd,stdin=subprocess.PIPE,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE)
            count=0
            try:
                while True:
                    ok,bgr=cap.read()
                    if not ok: break
                    rgb=cv2.cvtColor(cv2.resize(bgr,(W,H),interpolation=cv2.INTER_LANCZOS4),cv2.COLOR_BGR2RGB)
                    locked,_=fit_frame(rgb,shot,calibration)
                    proc.stdin.write(locked.tobytes()); count+=1
                cap.release(); proc.stdin.close(); err=proc.stderr.read().decode("utf-8",errors="replace"); code=proc.wait()
            finally:
                cap.release()
            if code: temp.unlink(missing_ok=True); raise RuntimeError(f"ffmpeg encode failed for {sid}: {err[-1500:]}")
            temp.replace(outdir/f"{sid}.mp4")
            Image.fromarray(frame).save(outdir/f"{sid}_mid.png")
            records[sid]["video_frames_encoded"]=count; records[sid]["source_fps_detected"]=fps
        else:
            Image.fromarray(frame).save(outdir/f"{sid}.png",compress_level=3)
        print(f"{sid}: apex=({calibration[sid]['xv']:.1f},{calibration[sid]['yv']:.1f}) scale={met['s']:.4f}" + (" WARN_HIGH_SCALE" if met["s"]>1.35 else ""))
    calibration["results"]={k:{kk:vv for kk,vv in val.items() if kk not in ("matrix",)} for k,val in records.items()}
    calpath.parent.mkdir(parents=True,exist_ok=True); calpath.write_text(json.dumps(calibration,ensure_ascii=False,indent=2),encoding="utf-8")
    # Compose all 33 cells plus 3 summary/legend cells.
    canvas=Image.new("RGB",(3840,2160),(12,14,20)); d=ImageDraw.Draw(canvas,"RGBA"); f=font(19)
    for i,shot in enumerate(shots):
        sid=shot["shot_id"]; x=(i%6)*640; y=(i//6)*360
        im=Image.fromarray(transformed[sid]).resize((640,360),Image.Resampling.LANCZOS); canvas.paste(im,(x,y))
        d.line((x,y+182,x+639,y+182),fill=(255,0,20,255),width=2)
        d.line((x+320,y,x+320,y+359),fill=(0,235,255,125),width=1)
        label=f"{sid} {shot.get('subject','')} | s={records[sid]['s']:.3f} | yv={calibration[sid]['yv']/H*100:.2f}%"
        if shot.get("needs_top_black_rolloff"): label += f" | top={records[sid]['top_edge_max_luma']}"
        d.rectangle((x+3,y+3,x+637,y+27),fill=(0,0,0,185)); d.text((x+6,y+4),label,font=f,fill=(255,255,255,255))
    legend_y=5*360
    for j in range(3):
        x=(3+j)*640; y=legend_y
        d.rectangle((x,y,x+639,y+359),fill=(18,23,33,255))
        if j==0:
            d.text((x+30,y+35),"CITY ARC — STAGE 3 LOCK CHECK",font=font(25),fill="white")
            d.text((x+30,y+90),"33 shots | output 1920 × 1080 | target apex x=50.0%, y=50.5%",font=f,fill="white")
            d.line((x+30,y+160,x+130,y+160),fill=(255,0,20,255),width=3); d.text((x+145,y+150),"Apex line: 50.5%",font=f,fill="white")
            d.line((x+30,y+220,x+30,y+290),fill=(0,235,255,180),width=2); d.text((x+50,y+240),"Center guide: 50.0%",font=f,fill="white")
        elif j==1:
            warns=[sid for sid,r in records.items() if r["warn"]]
            d.text((x+25,y+35),"CALIBRATION SUMMARY",font=font(24),fill="white")
            d.text((x+25,y+100),f"Assets transformed: {len(records)} / 33",font=f,fill="white")
            d.text((x+25,y+150),f"WARN_HIGH_SCALE: {', '.join(warns) if warns else 'none'}",font=f,fill="white")
            d.text((x+25,y+205),"PNG: Lanczos resize + affine | MP4: all frames, H.264 CRF 15",font=f,fill="white")
        else:
            d.text((x+25,y+35),"TOP BLACK ROLLOFF",font=font(24),fill="white")
            d.text((x+25,y+100),"Low-light values attenuated smoothly",font=f,fill="white")
            d.text((x+25,y+150),"0–4% height fades to zero; highlights preserved",font=f,fill="white")
            d.text((x+25,y+205),"Scale includes 0.5% coverage margin",font=f,fill="white")
    canvas.save(qa/"qa_33shots_lock_check.jpg",quality=94,subsampling=0)
    for g in range(4):
        ids=[s["shot_id"] for s in shots[g*9:(g+1)*9]]
        make_montage(transformed,shots,records,calibration,qa/f"qa_grid_{g+1}.jpg",ids)
    print(f"Wrote {outdir} (33 shots), {qa/'qa_33shots_lock_check.jpg'}, four 3x3 grids, {calpath}")

if __name__=="__main__": main()
