#!/usr/bin/env python3
"""Build Stage 4 mux/QA artifacts and Stage 5 covers, board and copy."""
import argparse, json, math, subprocess
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

PACKAGE=Path(__file__).resolve().parents[1]
ROOT=Path.cwd(); OUT=ROOT/"output"; QA=ROOT/"qa"; W,H,FPS,N=1920,1080,24,480
CITY='{{CITY_NAME}}'; SUBTITLE='20秒 · 33镜城市弧线'
FONT_DIR=Path(r"C:\Windows\Fonts")
SERIF=next(FONT_DIR/n for n in ("STZHONGS.TTF","simsun.ttc","simfang.ttf","STSONG.TTF") if (FONT_DIR/n).exists())
SANS=next(FONT_DIR/n for n in ("msyh.ttc","simhei.ttf") if (FONT_DIR/n).exists())

def ffprobe(path):
    p=subprocess.run(["ffprobe","-v","error","-show_streams","-show_format","-of","json",str(path)],capture_output=True,text=True,encoding="utf-8")
    if p.returncode: raise RuntimeError(p.stderr)
    return json.loads(p.stdout)

def spaced(draw,text,cx,y,f,fill,spacing=0,shadow=True):
    width=sum(draw.textlength(c,font=f) for c in text)+max(0,len(text)-1)*spacing
    x=cx-width/2
    for c in text:
        if shadow: draw.text((round(x)+1,y+1),c,font=f,fill=(0,0,0,110))
        draw.text((round(x),y),c,font=f,fill=fill)
        x+=draw.textlength(c,font=f)+spacing

def draw_title(im, center, top, main_size, sub_size, spacing=10):
    d=ImageDraw.Draw(im)
    mf=ImageFont.truetype(str(SERIF),main_size)
    sf=ImageFont.truetype(str(SERIF),sub_size)
    spaced(d,CITY,center,top,mf,(248,249,252,255),spacing,True)
    spaced(d,SUBTITLE,center,top+main_size+26,sf,(242,244,249,245),3,True)

def cover_16x9(src):
    im=src.convert("RGB").resize((1920,1080),Image.Resampling.LANCZOS).convert("RGBA")
    draw_title(im,960,175,92,34,11)
    path=OUT/"cover_16x9.png"; im.convert("RGB").save(path,optimize=True); return path

def cover_3x4(src):
    # Keep the source plate centered and unwarped; extend the lower edge by style.
    from PIL import ImageFilter
    original=src.convert("RGB").resize((1200,675),Image.Resampling.LANCZOS)
    pixels=np.asarray(original,dtype=np.float32)
    top_row=pixels[0]; bottom_row=pixels[-1]
    bg=np.zeros((1600,1200,3),dtype=np.uint8)
    sky=np.array([37,35,91.]); deep=np.array([23,24,58.])
    warm=np.array([22,18,17.])
    for y in range(1600):
        if y<465:
            u=y/465; row=sky[None,:]*(1-u)+top_row*u
        elif y<1140:
            row=bottom_row
        else:
            u=(y-1140)/460
            target=deep if BOTTOM_STYLE=='water' else warm
            row=bottom_row*(1-u)+target[None,:]*u
        bg[y,:,:]=np.clip(row,0,255).astype(np.uint8)
    canvas=Image.fromarray(bg,"RGB").convert("RGBA")
    canvas.paste(original.convert("RGBA"),(0,465))
    if BOTTOM_STYLE=='water':
        # Water: a soft, vertically reflected strip with a fading alpha mask.
        strip=original.crop((0,520,1200,675)).transpose(Image.Transpose.FLIP_TOP_BOTTOM).resize((1200,460),Image.Resampling.BICUBIC).filter(ImageFilter.GaussianBlur(14))
        alpha=Image.fromarray(np.tile(np.linspace(150,0,460,dtype=np.uint8)[:,None],(1,1200)))
        canvas.paste(strip,(0,1140),alpha)
    else:
        # Architecture: warm shadow fade only. Never mirror rooflines or brackets.
        shade=Image.new('RGB',(1200,460),(22,18,17)).filter(ImageFilter.GaussianBlur(18))
        mask=Image.fromarray(np.tile(np.linspace(24,220,460,dtype=np.uint8)[:,None],(1,1200)))
        canvas.paste(shade,(0,1140),mask)
    draw_title(canvas,600,160,76,30,8)
    path=OUT/"cover_3x4.png"; canvas.convert("RGB").save(path,optimize=True); return path

def build_board():
    left=Image.open(OUT/"cover_16x9.png").convert("RGB").resize((960,540),Image.Resampling.LANCZOS)
    right=Image.open(OUT/"cover_3x4.png").convert("RGB").resize((405,540),Image.Resampling.LANCZOS)
    board=Image.new("RGB",(1510,660),(245,244,248)); d=ImageDraw.Draw(board)
    d.text((35,18),"16:9 封面｜居中 3:4 安全区",font=ImageFont.truetype(str(SANS),25),fill=(38,40,50))
    d.text((1050,18),"3:4 封面｜居中 6:7 安全区",font=ImageFont.truetype(str(SANS),25),fill=(38,40,50))
    board.paste(left,(35,80)); board.paste(right,(1050,80))
    # 16:9 cover's central 3:4 safe zone: 810x1080, displayed at 405x540.
    dash=(255,242,70); x0=35+(960-405)//2; x1=x0+405; y0=80; y1=620
    dashed_rect(d,x0,y0,x1,y1,dash)
    # Central 6:7 safe area on the 3:4 art (safe y = 114..1486).
    dashed_rect(d,1054,80+round(114*540/1600),1050+405-4,80+round(1486*540/1600),dash)
    board.save(OUT/"00_多平台安全区验图总览板.png",optimize=True)

def dashed_rect(draw,x0,y0,x1,y1,color):
    step=14; dash=8
    for x in range(x0,x1,step):
        draw.line((x,y0,min(x+dash,x1),y0),fill=color,width=3)
        draw.line((x,y1,min(x+dash,x1),y1),fill=color,width=3)
    for y in range(y0,y1,step):
        draw.line((x0,y,x0,min(y+dash,y1)),fill=color,width=3)
        draw.line((x1,y,x1,min(y+dash,y1)),fill=color,width=3)

def make_qa_sheet(video):
    frames=[12,50,95,160,225,270,315,360,381,396,430,478]
    tiles=[]
    cap=cv2.VideoCapture(str(video))
    for f in frames:
        cap.set(cv2.CAP_PROP_POS_FRAMES,f); ok,bgr=cap.read()
        if not ok: raise RuntimeError(f"Could not read QA frame {f}")
        rgb=cv2.cvtColor(cv2.resize(bgr,(720,405),interpolation=cv2.INTER_AREA),cv2.COLOR_BGR2RGB)
        tile=Image.new("RGB",(720,540),(17,18,25)); tile.paste(Image.fromarray(rgb),(0,75))
        d=ImageDraw.Draw(tile); d.text((22,18),f"FRAME {f:03d}  |  {f/FPS:.3f}s",font=ImageFont.truetype(str(SANS),24),fill=(248,248,250))
        tiles.append(tile)
    cap.release()
    sheet=Image.new("RGB",(2880,1620),(18,19,25))
    for i,tile in enumerate(tiles): sheet.paste(tile,((i%4)*720,(i//4)*540))
    path=QA/"final_qa_sheet.jpg"; sheet.save(path,quality=93,subsampling=0); return path

def publish_copy(timeline):
    shots=timeline["shots"]
    city=timeline.get('city',CITY)
    platforms=f"""# {city}城市弧线｜发布文案与33镜打卡清单

## 抖音

**标题：** 20秒，穿过{city}的千年与此刻

**正文：** 从历史与风景到今天的生活。33镜，看看你认出了几处？

## 小红书

**标题：** 在{city}，把故事拍成20秒

**正文：** 风景、文化与日常，也有正在生长的新城市。你最熟悉哪一处？评论区见。

## 微信视频号

**标题：** {city}｜城市弧线一瞬

**正文：** 以20秒、33个镜头，遇见{city}的历史、风景与今日生活。

> **合规发布提醒：上传至抖音、小红书、微信视频号时，请勾选平台自带的「AI生成」声明。**

## 置顶评论｜33镜打卡清单

你认出几处？按镜号报地标、文化内容或城市日常，也欢迎补充你的城市记忆：

"""
    for s in shots:
        platforms+=f"- **{s['shot_id']}**｜{s['subject']}\n"
    platforms+="\n欢迎用“镜号 + 名称”接龙：你最想带朋友去看哪一处？请按项目核实镜头涉及的地点与事实。\n"
    path=OUT/"发布文案与33镜打卡清单.md"; path.write_text(platforms,encoding="utf-8"); return path

def mux_and_verify():
    silent=OUT/".silent_stage4.mp4"; audio=OUT/"master_audio.wav"
    final=Path(VIDEO_PATH) if VIDEO_PATH else next((p for p in sorted(OUT.glob("final_*.mp4")) if not p.stem.endswith("_lite")), OUT/"final_city_arc.mp4")
    if VIDEO_PATH:
        if not final.exists(): raise FileNotFoundError(f'--video does not exist: {final}')
    elif silent.exists() and audio.exists():
        tmp=OUT/".final_mux.mp4"
        cmd=["ffmpeg","-y","-hide_banner","-loglevel","error","-i",str(silent),"-i",str(audio),"-map","0:v:0","-map","1:a:0","-c:v","copy","-c:a","aac","-b:a","192k","-t","20.000","-movflags","+faststart",str(tmp)]
        subprocess.run(cmd,check=True)
        tmp.replace(final)
    elif not final.exists():
        raise RuntimeError("Run render_final.py and mix_audio.py first")
    probe=ffprobe(final)
    v=next(s for s in probe["streams"] if s["codec_type"]=="video")
    if (v["width"],v["height"],v["r_frame_rate"],int(v["nb_frames"]))!=(W,H,"24/1",N):
        raise RuntimeError(f"Final video spec mismatch: {v}")
    if abs(float(probe["format"]["duration"])-20.0)>0.01: raise RuntimeError("Final duration is not 20.00s")
    subprocess.run(["ffmpeg","-v","error","-i",str(final),"-f","null","NUL"],check=True)
    # Measure the actual AAC stream, not only the PCM master.
    p=subprocess.run(["ffmpeg","-v","error","-i",str(final),"-map","0:a:0","-f","s16le","-acodec","pcm_s16le","-ar","48000","-ac","2","pipe:1"],capture_output=True,check=True)
    a=np.frombuffer(p.stdout,dtype="<i2").astype(np.float64).reshape(-1,2)/32768.0
    n=min(len(a),20*48000); a=a[:n]; mono=a.mean(axis=1)
    def db(x): return 20*math.log10(max(float(np.sqrt(np.mean(x*x))),1e-15))
    # loudnorm JSON for integrated loudness and true peak from the AAC delivery file.
    lp=subprocess.run(["ffmpeg","-hide_banner","-nostats","-i",str(final),"-map","0:a:0","-af","loudnorm=I=-15:TP=-1:LRA=11:print_format=json","-f","null","NUL"],capture_output=True,text=True,encoding="utf-8",errors="replace",check=True)
    import re
    m=list(re.finditer(r"\{\s*\"input_i\".*?\}",lp.stderr,re.S))
    if not m: raise RuntimeError("No AAC loudness result from FFmpeg")
    loud=json.loads(m[-1].group(0)); lufs=float(loud["input_i"]); tp=float(loud["input_tp"])
    pre=db(mono[round(15.4*48000):round(15.9*48000)]); post=db(mono[round(16.05*48000):round(16.6*48000)])
    early=db(mono[:3*48000]); pulse=db(mono[round(292/24*48000):round(383/24*48000)])
    qc={"integrated_lufs":lufs,"true_peak_dbtp":tp,"pre_drop_rms_dbfs_15_40_15_90":pre,"post_drop_rms_dbfs_16_05_16_60":post,
        "pre_drop_to_post_drop_db":pre-post,"first_3s_rms_dbfs":early,"high_frequency_pulse_rms_dbfs":pulse,"first_3s_vs_pulse_db":early-pulse,
        "decoded_sample_count":int(n),"audio_duration_sec":n/48000,
        "hard_metrics":{"integrated_lufs_pass":-16<=lufs<=-14,"true_peak_pass":tp<=-1.0,"cliff_drop_pass":pre-post>=15.0,"first_3s_dynamic_pass":early-pulse<=-15.0,"full_decode_pass":True},
        "all_metrics_pass":False,"ffprobe_video":{"width":W,"height":H,"fps":24,"frames":N,"duration_sec":float(probe["format"]["duration"]),"codec":v["codec_name"]}}
    qc["all_metrics_pass"]=all(qc["hard_metrics"].values())
    (QA/"final_audio_qc.json").write_text(json.dumps(qc,ensure_ascii=False,indent=2),encoding="utf-8")
    print(json.dumps(qc,ensure_ascii=False,indent=2))
    if not qc["all_metrics_pass"]: raise RuntimeError("Final MP4 hard metrics did not all pass")
    return final

def main():
    global ROOT,OUT,QA,CITY,SUBTITLE,VIDEO_PATH,BOTTOM_STYLE
    ap=argparse.ArgumentParser(description=__doc__); ap.add_argument('--project-dir',type=Path,default=Path.cwd()); ap.add_argument('--cover-shot',type=int,default=33); ap.add_argument('--subtitle')
    ap.add_argument('--video',type=Path,help='Final video to validate; default finds output/final_*.mp4')
    ap.add_argument('--bottom-style',choices=('auto','water','architecture'),default='auto',help='3:4 cover lower extension style')
    args=ap.parse_args()
    ROOT=args.project_dir.resolve(); OUT=ROOT/'output'; QA=ROOT/'qa'; OUT.mkdir(exist_ok=True); QA.mkdir(exist_ok=True)
    VIDEO_PATH=(args.video.resolve() if args.video and args.video.is_absolute() else (ROOT/args.video).resolve() if args.video else None)
    timeline=json.loads((ROOT/"timeline.json").read_text(encoding="utf-8"))
    CITY=timeline.get('city','{{CITY_NAME}}'); title=next((c for c in timeline.get('captions',[]) if c.get('id')=='title'),{})
    if args.bottom_style=='auto':
        clues=' '.join(str(s.get('subject',''))+' '+str(s.get('visual','')) for s in timeline.get('shots',[])).lower()
        BOTTOM_STYLE='water' if any(k in clues for k in ('\u6e56','\u6c34','\u6865','\u6cb3','wetland','lake','water')) else 'architecture'
    else: BOTTOM_STYLE=args.bottom_style
    SUBTITLE=args.subtitle or title.get('subtitle') or '20秒 · 33镜城市弧线'
    sid=f'{args.cover_shot:02d}'; cover_path=ROOT/'locked_assets'/f'{sid}.png'
    if not cover_path.exists(): cover_path=ROOT/'assets'/f'{sid}.png'
    cover=Image.open(cover_path)
    cover_16x9(cover); cover_3x4(cover); build_board(); publish_copy(timeline)
    video=mux_and_verify(); make_qa_sheet(video)
    # Only the temporary silent render is removed after successful QA.
    (OUT/".silent_stage4.mp4").unlink(missing_ok=True)
    print("Stage 4/5 deliverables generated and verified.")

if __name__=="__main__": main()
