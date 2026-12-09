#!/usr/bin/env python3
"""Render the locked 33-shot timeline to a temporary H.264 video stream."""
import json
import math
import subprocess
import sys
import argparse
import re
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

PACKAGE = Path(__file__).resolve().parents[1]
ROOT = Path.cwd()
W, H, FPS, N = 1920, 1080, 24, 480
OUT = ROOT / "output" / "final_city_arc.mp4"
FONT_SERIF = next((Path(r"C:\Windows\Fonts") / n for n in ("STZHONGS.TTF", "simsun.ttc", "simfang.ttf", "STSONG.TTF") if (Path(r"C:\Windows\Fonts") / n).exists()), None)
FONT_SANS = next((Path(r"C:\Windows\Fonts") / n for n in ("msyh.ttc", "simhei.ttf") if (Path(r"C:\Windows\Fonts") / n).exists()), FONT_SERIF)
if not FONT_SERIF or not FONT_SANS:
    raise RuntimeError("Required Chinese fonts were not found in C:\\Windows\\Fonts")

def font(path, size):
    return ImageFont.truetype(str(path), size=size, index=0)

def text_width(draw, text, f, spacing=0):
    return sum(draw.textlength(ch, font=f) for ch in text) + max(0, len(text)-1)*spacing

def draw_spaced(draw, text, center_x, top, f, fill, spacing=0, shadow=None):
    x = center_x - text_width(draw, text, f, spacing) / 2
    for ch in text:
        if shadow:
            draw.text((round(x)+1, top+1), ch, font=f, fill=shadow)
        draw.text((round(x), top), ch, font=f, fill=fill)
        x += draw.textlength(ch, font=f) + spacing

def ease(x):
    x = min(1.0, max(0.0, x))
    return x*x*(3-2*x)

def grade(bgr, top_black):
    f = bgr.astype(np.float32) / 255.0
    # Restrained S-curve with warm highlights and cool shadows.
    f = np.clip(f + 0.055*(f-0.5)*(1.0-np.abs(2*f-1.0)), 0, 1)
    b, g, r = cv2.split(f)
    luma = 0.114*b + 0.587*g + 0.299*r
    shadow = np.clip((0.55-luma)/0.55, 0, 1)*0.012
    high = np.clip((luma-0.48)/0.52, 0, 1)*0.012
    b = np.clip(b + shadow - high*0.55, 0, 1)
    r = np.clip(r - shadow*0.25 + high, 0, 1)
    f = cv2.merge([b,g,r])
    yy, xx = np.mgrid[0:H,0:W].astype(np.float32)
    # Soft restrained vignette, biased away from the top edge.
    nx=(xx-W/2)/(W/2); ny=(yy-H*0.43)/(H*0.70)
    vign=np.clip(1.0-0.065*(nx*nx+ny*ny),0.88,1.0)
    vign=np.where(yy < 110, 1.0, vign)
    f *= vign[...,None]
    noise=np.random.default_rng().normal(0,1.8,(H,W,1)).astype(np.float32)
    if top_black:
        original_luma=0.114*bgr[:,:,0]+0.587*bgr[:,:,1]+0.299*bgr[:,:,2]
        keep=(yy < 0.14*H) & (original_luma < 8)
        noise[keep]=0
    f=np.clip(f*255.0+noise,0,255).astype(np.uint8)
    if top_black:
        f[keep]=0
    return f

def main():
    global ROOT, OUT
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--project-dir',type=Path,default=Path.cwd())
    ap.add_argument('--output',type=Path,default=Path('output/final_city_arc.mp4'))
    ap.add_argument('--motion-fx',action='store_true',help='Enable subtle locked-apex motion on stills')
    ap.add_argument('--platform-lite',action='store_true',help='Also write a CRF 21 platform upload copy')
    ap.add_argument('--bilingual-mode',choices=('plan-a','off'),default='plan-a',help='Scheme A labels on shots 01-16, or disable them')
    args=ap.parse_args(); ROOT=args.project_dir.resolve(); OUT=args.output if args.output.is_absolute() else ROOT/args.output
    ROOT.joinpath("output").mkdir(exist_ok=True)
    tl=json.loads((ROOT/"timeline.json").read_text(encoding="utf-8"))
    assert (tl["width"],tl["height"],tl["fps"],tl["total_frames"])==(W,H,FPS,N)
    shots=tl["shots"]
    assert len(shots)==33 and shots[-1]["end_frame"]==N
    assets=ROOT/"locked_assets"
    video_captures={}
    for s in shots:
        sid=s['shot_id']
        if not (assets/f'{sid}.mp4').exists(): continue
        cap=cv2.VideoCapture(str(assets/f"{sid}.mp4"))
        if not cap.isOpened(): raise RuntimeError(f"Cannot open dynamic asset {sid}.mp4")
        if (int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)),int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT)))!=(W,H):
            raise RuntimeError(f"Dynamic asset {sid}.mp4 has unexpected dimensions")
        video_captures[sid]=cap
    ff=["ffmpeg","-y","-hide_banner","-loglevel","error","-f","rawvideo","-pix_fmt","rgb24","-s",f"{W}x{H}","-r",str(FPS),"-i","-","-an","-c:v","libx264","-preset","slow","-crf","17","-pix_fmt","yuv420p","-r",str(FPS),"-frames:v",str(N),"-movflags","+faststart",str(OUT)]
    proc=subprocess.Popen(ff,stdin=subprocess.PIPE)
    label_specs={}
    for s in shots[:3]:
        label_specs[s['start_frame']]=(s.get('corner_label') or f"{tl.get('city','')} · {s.get('title') or s.get('subject','')}",s['end_frame'])
    loop_target=None
    for frame_no in range(N):
        shot=next(s for s in shots if s["start_frame"]<=frame_no<s["end_frame"])
        sid=shot["shot_id"]
        if sid in video_captures:
            cap=video_captures[sid]
            local=frame_no-shot["start_frame"]
            cap.set(cv2.CAP_PROP_POS_FRAMES,local)
            ok,base=cap.read()
            if not ok: raise RuntimeError(f"Failed decoding {sid}.mp4 at local frame {local}")
        else:
            image_path=next((assets/f'{sid}{ext}' for ext in ('.png','.jpg','.jpeg','.webp') if (assets/f'{sid}{ext}').exists()),None)
            if image_path is None and (ROOT/'locked_assets'/f'{sid}.png').exists(): image_path=ROOT/'locked_assets'/f'{sid}.png'
            base=cv2.imread(str(image_path),cv2.IMREAD_COLOR) if image_path else None
            if base is None: raise RuntimeError(f"Missing locked asset for shot {sid}; run lock_arcs.py first")
        if base.shape[:2]!=(H,W): raise RuntimeError(f"Bad dimensions in shot {sid}")
        count=shot["duration_frames"]
        t=(frame_no-shot["start_frame"])/max(1,count-1)
        push=(0.04 if count>=20 else (0.025 if count>=9 else 0.015)) if args.motion_fx else 0.0
        scale=1+push*t
        mat=np.array([[scale,0,960.0*(1-scale)],[0,scale,545.4*(1-scale)]],dtype=np.float32)
        base=cv2.warpAffine(base,mat,(W,H),flags=cv2.INTER_LINEAR,borderMode=cv2.BORDER_REFLECT_101)
        if args.motion_fx and sid not in video_captures:
            # Restrained breathing highlight follows a parabola whose apex is exactly Y=50.5%.
            glow=np.zeros((H,W,3),dtype=np.uint8)
            xs=np.arange(180,1741,4,dtype=np.float32)
            ys=545.4+0.00019*(xs-960.0)**2
            pts=np.stack([xs,ys],axis=1).astype(np.int32).reshape((-1,1,2))
            cv2.polylines(glow,[pts],False,(210,205,165),5,cv2.LINE_AA)
            glow=cv2.GaussianBlur(glow,(0,0),18)
            strength=0.07*(0.5+0.5*math.sin(2*math.pi*(frame_no-shot['start_frame'])/max(count,1)))
            base=cv2.addWeighted(base,1.0,glow,strength,0)
        frame=grade(base,bool(shot.get("needs_top_black_rolloff",False)))
        if frame_no==0:
            loop_target=cv2.cvtColor(frame,cv2.COLOR_BGR2RGB)
        img=Image.fromarray(cv2.cvtColor(frame,cv2.COLOR_BGR2RGB)).convert("RGBA")
        d=ImageDraw.Draw(img)
        # Scheme A: restrained bilingual place labels, only on shots 01-16.
        if args.bilingual_mode=='plan-a' and int(sid)<=16 and frame_no < shot['end_frame']-8:
            zh=(shot.get('label_zh') or '').strip(); en=(shot.get('label_en') or '').strip().upper()
            if zh and not zh.startswith('{{'):
                fade_frames=4 if count>=24 else 2
                alpha=ease(min(1.0,(frame_no-shot['start_frame'])/fade_frames,(shot['end_frame']-1-frame_no)/fade_frames))
                pix=np.asarray(img.convert('RGB'))
                roi=pix[round(.285*H):round(.375*H),520:1400]
                luma=float(np.mean(.299*roi[:,:,0]+.587*roi[:,:,1]+.114*roi[:,:,2]))
                color=(24,28,36,round(255*alpha)) if luma>145 else (246,248,252,round(255*alpha))
                # One-pixel offset stroke only; no blurred shadow or backdrop.
                draw_spaced(d,zh,960,round(.305*H),font(FONT_SERIF,40),color,spacing=4,shadow=(0,0,0,round(24*alpha)))
                if en and not en.startswith('{{'):
                    draw_spaced(d,en,960,round(.352*H),font(FONT_SANS,16),(color[0],color[1],color[2],round(209*alpha)),spacing=4,shadow=(0,0,0,round(20*alpha)))
        # Scheme A: only c3 is shown over the fast section.
        for cap in (c for c in tl['captions'] if c.get('id')=='c3'):
            st,en=cap['start_frame'],cap['end_frame']
            if st<=frame_no<en:
                fade=min(1.0,(frame_no-st+1)/5.0,(en-frame_no)/5.0)
                f=font(FONT_SERIF,66); y=round(float(cap.get('y_ratio',.40))*H)
                roi=np.asarray(img.convert('RGB'))[y-12:y+92,500:1420]
                luma=float(np.mean(.299*roi[:,:,0]+.587*roi[:,:,1]+.114*roi[:,:,2]))
                dark=luma>145
                fg=(24,28,36,round(255*fade)) if dark else (246,248,252,round(255*fade))
                sh=None if dark else (0,0,0,round(110*fade))
                draw_spaced(d,cap['text'],960,y,f,fg,spacing=12,shadow=sh)
                break
        # Title card and subtitle in shot 33; title out by frame 472.
        title=next((c for c in tl['captions'] if c.get('id')=='title'),None)
        if title and title['start_frame']<=frame_no<title['end_frame']:
            alpha=min(1.0,(frame_no-title['start_frame']+1)/12.0,(title['end_frame']-frame_no)/10.0)
            f=font(FONT_SERIF,92)
            draw_spaced(d,title.get('text',tl.get('city','')),960,round(float(title.get('y_ratio',.28))*H),f,(246,248,252,round(255*alpha)),spacing=12,shadow=(0,0,0,round(110*alpha)))
            sf=font(FONT_SERIF,30)
            draw_spaced(d,title.get('subtitle',''),960,round((float(title.get('y_ratio',.28))+.095)*H),sf,(226,231,240,round(224*alpha)),spacing=5,shadow=(0,0,0,round(75*alpha)))
        rgb=np.asarray(img.convert("RGB"),dtype=np.uint8)
        # Tail 8 frames ease into the clean, unlettered first frame.
        if frame_no>=472:
            mix=ease((frame_no-471)/8.0)
            rgb=np.clip(rgb.astype(np.float32)*(1-mix)+loop_target.astype(np.float32)*mix,0,255).astype(np.uint8)
        proc.stdin.write(rgb.tobytes())
        if frame_no%48==0: print(f"Rendered frame {frame_no}/{N}",flush=True)
    proc.stdin.close()
    rc=proc.wait()
    for cap in video_captures.values(): cap.release()
    if rc: raise RuntimeError(f"FFmpeg video encoding failed: {rc}")
    print(f"Wrote {OUT} ({OUT.stat().st_size} bytes)")
    audio=ROOT/'output'/'master_audio.wav'
    if audio.exists():
        silent=OUT.with_name('.cityarc_silent.mp4'); OUT.replace(silent)
        subprocess.run(['ffmpeg','-y','-hide_banner','-loglevel','error','-i',str(silent),'-i',str(audio),'-map','0:v:0','-map','1:a:0','-c:v','copy','-c:a','aac','-b:a','192k','-t','20.000','-movflags','+faststart',str(OUT)],check=True)
        silent.unlink(missing_ok=True)
    if args.platform_lite:
        lite=OUT.with_name(OUT.stem+'_lite.mp4')
        subprocess.run(['ffmpeg','-y','-hide_banner','-loglevel','error','-i',str(OUT),'-c:v','libx264','-preset','slow','-crf','21','-c:a','aac','-b:a','96k','-movflags','+faststart',str(lite)],check=True)
        print(f'Platform copy: {lite} ({lite.stat().st_size} bytes; target 12-15 MB)')
    delivery_qa(OUT)

def delivery_qa(video):
    qa=ROOT/'qa'; qa.mkdir(exist_ok=True)
    probe=subprocess.run(['ffprobe','-v','error','-show_streams','-show_format','-of','json',str(video)],capture_output=True,text=True,encoding='utf-8',check=True)
    info=json.loads(probe.stdout); streams=info.get('streams',[]); v=next((s for s in streams if s.get('codec_type')=='video'),None); a=next((s for s in streams if s.get('codec_type')=='audio'),None)
    decode=subprocess.run(['ffmpeg','-v','error','-i',str(video),'-f','null','NUL'],capture_output=True,text=True,encoding='utf-8')
    frames=[12,50,95,160,225,270,315,360,381,396,430,478]; cap=cv2.VideoCapture(str(video)); sheet=Image.new('RGB',(2880,1620),(18,19,25))
    for i,fno in enumerate(frames):
        cap.set(cv2.CAP_PROP_POS_FRAMES,fno); ok,bgr=cap.read()
        if not ok: continue
        tile=Image.fromarray(cv2.cvtColor(cv2.resize(bgr,(720,405)),cv2.COLOR_BGR2RGB)); sheet.paste(tile,((i%4)*720,(i//4)*540+75))
        ImageDraw.Draw(sheet).text(((i%4)*720+18,(i//4)*540+20),f'FRAME {fno:03d} · {fno/FPS:.3f}s',fill='white')
    cap.release(); sheet.save(qa/'final_qa_sheet.jpg',quality=93,subsampling=0)
    audio_metrics={}; audio_ok=bool(a and decode.returncode==0)
    if a:
        p=subprocess.run(['ffmpeg','-hide_banner','-nostats','-i',str(video),'-map','0:a:0','-af','loudnorm=I=-15:TP=-1:LRA=11:print_format=json','-f','null','NUL'],capture_output=True,text=True,encoding='utf-8')
        found=list(re.finditer(r'\{\s*"input_i".*?\}',p.stderr,re.S)); loud=json.loads(found[-1].group(0)) if found else {}
        raw=subprocess.run(['ffmpeg','-v','error','-i',str(video),'-map','0:a:0','-f','s16le','-acodec','pcm_s16le','-ar','48000','-ac','2','pipe:1'],capture_output=True,check=True).stdout
        samples=np.frombuffer(raw,dtype='<i2').astype(np.float64)/32768.0; mono=samples.reshape(-1,2).mean(axis=1)
        def db(x): return float(20*np.log10(max(float(np.sqrt(np.mean(x*x))),1e-15)))
        pre=db(mono[round(15.4*48000):round(15.9*48000)]); post=db(mono[round(16.05*48000):round(16.6*48000)]); early=db(mono[:3*48000]); pulse=db(mono[round(292/24*48000):round(383/24*48000)])
        lufs=float(loud.get('input_i',-99)); tp=float(loud.get('input_tp',99)); audio_metrics={'integrated_lufs':lufs,'true_peak_dbtp':tp,'pre_drop_to_post_drop_db':pre-post,'first_3s_vs_pulse_db':early-pulse,'decoded_audio_samples':len(mono),'hard_metrics':{'loudness_pass':-16<=lufs<=-14,'true_peak_pass':tp<=-1,'cliff_drop_pass':pre-post>=15,'dynamic_rise_pass':early-pulse<=-15}}
        audio_metrics['all_metrics_pass']=all(audio_metrics['hard_metrics'].values()) and audio_ok
    qc={'ffprobe':info,'full_decode_pass':decode.returncode==0,'decode_stderr':decode.stderr[-1000:],'audio':audio_metrics,'video_contract_pass':bool(v and int(v.get('width',0))==W and int(v.get('height',0))==H and v.get('r_frame_rate')=='24/1' and int(v.get('nb_frames',0))==N),'audio_stream_present':bool(a)}
    qc['all_metrics_pass']=qc['full_decode_pass'] and qc['video_contract_pass'] and bool(audio_metrics.get('all_metrics_pass'))
    (qa/'final_audio_qc.json').write_text(json.dumps(qc,ensure_ascii=False,indent=2),encoding='utf-8')
    if not qc['all_metrics_pass']: raise RuntimeError(f'Final delivery QA failed; see {qa/"final_audio_qc.json"}')

if __name__=="__main__": main()
