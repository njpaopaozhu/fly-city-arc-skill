#!/usr/bin/env python3
"""Quantitative 24 fps energy, low-frequency and loudness report for bgm.wav."""
import argparse, json, re, subprocess
from pathlib import Path
import numpy as np
from scipy.signal import butter, sosfilt
from scipy.io import wavfile

PACKAGE=Path(__file__).resolve().parents[1]
FPS=24

def main():
    ap=argparse.ArgumentParser(description=__doc__); ap.add_argument('--project-dir',type=Path,default=Path.cwd()); ap.add_argument('--audio',type=Path,help='Audio path; default prefers audio/bgm.wav then audio/bgm.mp3'); args=ap.parse_args()
    ROOT=args.project_dir.resolve(); qa=ROOT/"qa"; qa.mkdir(exist_ok=True)
    audio=args.audio.resolve() if args.audio and args.audio.is_absolute() else (ROOT/args.audio if args.audio else (ROOT/'audio'/'bgm.wav' if (ROOT/'audio'/'bgm.wav').exists() else ROOT/'audio'/'bgm.mp3'))
    if not audio.exists(): raise FileNotFoundError(f'No audio file found: {audio}')
    readpath=audio
    if audio.suffix.lower()!='.wav':
        readpath=qa/'.audio_analysis_tmp.wav'
        subprocess.run(['ffmpeg','-y','-v','error','-i',str(audio),'-ac','2','-ar','48000',str(readpath)],check=True)
    sr,data=wavfile.read(readpath)
    if data.ndim==2: data=data.astype(np.float64).mean(axis=1)
    else: data=data.astype(np.float64)
    peak=max(1.0,float(np.iinfo(data.dtype).max)) if np.issubdtype(data.dtype,np.integer) else 1.0
    samples=data/peak
    duration=len(samples)/sr
    sos=butter(4,120,fs=sr,btype="lowpass",output="sos")
    low=sosfilt(sos,samples)
    frame_n=round(sr/FPS)
    rms_db=[]; low_db=[]
    for i in range(480):
        seg=samples[i*frame_n:min((i+1)*frame_n,len(samples))]
        lseg=low[i*frame_n:min((i+1)*frame_n,len(low))]
        if len(seg)==0: rms_db.append(None); low_db.append(None); continue
        rms=max(float(np.sqrt(np.mean(seg*seg))),1e-12)
        lrms=max(float(np.sqrt(np.mean(lseg*lseg))),1e-12)
        rms_db.append(20*np.log10(rms)); low_db.append(20*np.log10(lrms))
    # FFmpeg's EBU R128 analysis emits machine-readable input_i/input_tp fields.
    cmd=["ffmpeg","-hide_banner","-nostats","-i",str(audio),"-af","loudnorm=I=-16:TP=-1.5:LRA=11:print_format=json","-f","null","NUL"]
    proc=subprocess.run(cmd,capture_output=True,text=True,encoding="utf-8",errors="replace")
    loud={}
    matches=list(re.finditer(r"\{\s*\"input_i\".*?\}",proc.stderr,re.S))
    if proc.returncode==0 and matches:
        try: loud=json.loads(matches[-1].group(0))
        except json.JSONDecodeError: loud={}
    values=np.asarray([x for x in rms_db if x is not None])
    # Maximum adjacent-frame energy drop in the requested 15.0–16.5 s interval.
    lo,hi=360,396
    candidates=[]
    for i in range(lo+1,min(hi+1,len(values))):
        candidates.append({"frame":i,"time_sec":i/FPS,"drop_db":float(values[i-1]-values[i]),"from_dbfs":float(values[i-1]),"to_dbfs":float(values[i])})
    cliff=max(candidates,key=lambda x:x["drop_db"]) if candidates else None
    early=float(np.mean(values[:72])); pulse=float(np.mean(values[292:384]))
    early_power=float(10*np.log10(max(float(np.mean(samples[:72*frame_n]**2)),1e-24)))
    pulse_power=float(10*np.log10(max(float(np.mean(samples[292*frame_n:min(384*frame_n,len(samples))]**2)),1e-24)))
    report={"source":str(audio),"sample_rate_hz":int(sr),"channels":int(data.ndim if data.ndim==2 else 1),"sample_count":len(samples),"duration_sec":duration,"expected_duration_sec":20.0,"analysis_fps":FPS,"frame_count":480,"frame_window_samples":frame_n,
            "rms_dbfs_per_frame":rms_db,"low_frequency_lt_120hz_rms_dbfs_per_frame":low_db,
            "integrated_loudness_lufs":loud.get("input_i"),"true_peak_dbtp":loud.get("input_tp"),"loudnorm_raw":loud,
            "cliff_search":{"start_frame":360,"end_frame_exclusive":396,"start_sec":15.0,"end_sec":16.5,"largest_adjacent_frame_drop":cliff,"meets_15_db_threshold":bool(cliff and cliff["drop_db"]>=15)},
            "energy_comparison":{"early_frames":[0,72],"early_0_3s_mean_frame_dbfs":early,"early_0_3s_mean_power_dbfs":early_power,"pulse_frames":[292,384],"pulse_292_383_mean_frame_dbfs":pulse,"pulse_292_383_mean_power_dbfs":pulse_power,"pulse_minus_early_db":pulse_power-early_power,"front_low_no_inversion":bool(pulse_power>=early_power)}}
    (qa/"audio_analysis.json").write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
    if readpath!=audio: readpath.unlink(missing_ok=True)
    print(f"Audio: {duration:.4f}s, {sr} Hz, 480 analyzed frames")
    print(f"Integrated loudness: {report['integrated_loudness_lufs']} LUFS; true peak: {report['true_peak_dbtp']} dBTP")
    if cliff: print(f"Largest drop in 15.0–16.5s: frame {cliff['frame']} ({cliff['time_sec']:.3f}s), {cliff['drop_db']:.2f} dB; >=15 dB: {report['cliff_search']['meets_15_db_threshold']}")
    print(f"Mean power: early {early_power:.2f} dBFS vs pulse {pulse_power:.2f} dBFS; difference {pulse_power-early_power:+.2f} dB; no inversion: {report['energy_comparison']['front_low_no_inversion']}")
    print(f"Wrote {qa/'audio_analysis.json'}")
    if not loud: print("WARNING: FFmpeg loudnorm JSON was unavailable; loudness fields are null.")

if __name__=="__main__": main()
