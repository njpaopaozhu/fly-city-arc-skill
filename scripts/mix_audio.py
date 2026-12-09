#!/usr/bin/env python3
"""Build the 48 kHz stereo master with a frame-383 cliff drop."""
import argparse, json, math, re, subprocess
from pathlib import Path

import numpy as np
from scipy.io import wavfile
from scipy.signal import butter, sosfilt, resample_poly

PACKAGE=Path(__file__).resolve().parents[1]
SR=48000; N=SR*20

def loudnorm(path):
    cmd=["ffmpeg","-hide_banner","-nostats","-i",str(path),"-af","loudnorm=I=-15:TP=-1.0:LRA=11:print_format=json","-f","null","NUL"]
    p=subprocess.run(cmd,capture_output=True,text=True,encoding="utf-8",errors="replace")
    ms=list(re.finditer(r"\{\s*\"input_i\".*?\}",p.stderr,re.S))
    if p.returncode or not ms: raise RuntimeError("FFmpeg loudnorm analysis failed: "+p.stderr[-1500:])
    return json.loads(ms[-1].group(0))

def rms_db(x): return 20*math.log10(max(float(np.sqrt(np.mean(np.square(x,dtype=np.float64)))),1e-15))

def add_tone(x, time, freq, amp, decay, phase=0, stereo=0.15):
    start=round(time*SR); length=min(round(decay*SR),N-start)
    t=np.arange(length,dtype=np.float64)/SR
    wave=amp*np.exp(-t/decay)*np.sin(2*np.pi*freq*t+phase)
    x[start:start+length,0]+=wave*(1-stereo)
    x[start:start+length,1]+=wave*(1+stereo)

def main():
    ap=argparse.ArgumentParser(description=__doc__); ap.add_argument('--project-dir',type=Path,default=Path.cwd()); ap.add_argument('--audio',type=Path); ap.add_argument('--target-lufs',type=float,default=-15.0); ap.add_argument('--drop-db',type=float,default=22.0); args=ap.parse_args()
    root=args.project_dir.resolve()
    out=root/"output"; out.mkdir(exist_ok=True)
    audio=args.audio.resolve() if args.audio and args.audio.is_absolute() else (root/args.audio if args.audio else (root/'audio'/'bgm.wav' if (root/'audio'/'bgm.wav').exists() else root/'audio'/'bgm.mp3'))
    if not audio.exists(): raise FileNotFoundError(f'No audio file found: {audio}')
    converted=out/'.mix_input.wav'
    readpath=audio
    if audio.suffix.lower()!='.wav':
        subprocess.run(['ffmpeg','-y','-v','error','-i',str(audio),'-ac','2','-ar',str(SR),str(converted)],check=True); readpath=converted
    sr,data=wavfile.read(readpath)
    if sr!=SR or data.ndim!=2 or data.shape[1]!=2:
        subprocess.run(['ffmpeg','-y','-v','error','-i',str(audio),'-ac','2','-ar',str(SR),str(converted)],check=True); readpath=converted
        sr,data=wavfile.read(readpath)
    if sr!=SR or data.ndim!=2 or data.shape[1]!=2: raise RuntimeError("Could not convert source to stereo 48 kHz PCM")
    src=data.astype(np.float64)/(32768.0 if np.issubdtype(data.dtype,np.integer) else 1.0)
    src=src[:N]
    if len(src)<N: src=np.pad(src,((0,N-len(src)),(0,0)))
    # 60 ms smooth cliff to -22 dB, then distant filtered decay and final 400 ms fade.
    env=np.ones(N,dtype=np.float64)
    a=round(15.91*SR); b=round(15.97*SR)
    env[a:b]=10**(np.linspace(0,-args.drop_db,b-a)/20)
    env[b:]=10**(-args.drop_db/20)
    tail_start=round(19.6*SR)
    env[tail_start:]*=np.linspace(1,0,N-tail_start)
    sos=butter(4,1000,fs=SR,btype="lowpass",output="sos")
    filtered=sosfilt(sos,src,axis=0)
    src[a:]=filtered[a:]
    mix=src*env[:,None]
    # Bell: fundamental 220 Hz plus slightly inharmonic partials, 3.8 s decay.
    bell=np.zeros_like(mix)
    # Normalize the sum of partial amplitudes so the complete bell bed stays at
    # the requested -25 dBFS peak, rather than letting four partials stack up.
    bell_amp=10**(-25/20)/1.70
    for freq,ratio,phase in ((220,1.0,0),(607,0.37,0.6),(883,0.21,1.1),(1328,0.12,0.2)):
        add_tone(bell,15.96,freq,bell_amp*ratio,3.8,phase,0.08)
    mix+=bell
    # Lake breeze, band-limited and deliberately very quiet.
    rng=np.random.default_rng(383)
    white=rng.normal(0,1,N)
    breeze=sosfilt(butter(3,[180,2200],fs=SR,btype="bandpass",output="sos"),white)
    breeze/=max(float(np.max(np.abs(breeze))),1e-12)
    breeze*=10**(-34/20)
    fade=np.ones(N); fade[tail_start:]=np.linspace(1,0,N-tail_start)
    mix+=breeze[:,None]*fade[:,None]
    # Restrained phase cues at locked section boundaries, each peak below -26 dBFS.
    add_tone(mix,0.0,920,10**(-34/20),0.55,0.1,0.22)
    add_tone(mix,3.33,146,10**(-30/20),1.05,0.0,0.08)
    add_tone(mix,8.75,1240,10**(-32/20),0.12,0.0,0.0)
    add_tone(mix,254/24,740,10**(-33/20),0.16,0.2,0.12)
    add_tone(mix,12.17,78,10**(-31/20),0.24,0.0,0.0)
    add_tone(mix,383/24,392,10**(-29/20),1.8,0.0,0.08)
    # Linear static gain is calibrated against the delivered, soft-limited PCM.
    # The smooth knee only acts on peaks; it avoids the global attenuation that
    # a hard peak guard can impose on an otherwise compliant mix.
    target=float(args.target_lufs)
    if not -16.0 <= target <= -14.0:
        raise ValueError('--target-lufs must be between -16 and -14 LUFS')
    ceiling=10**(-1.2/20)
    program=mix.copy()
    gain=1.0
    measured=None
    for iteration in range(1,4):
        gained=program*gain
        magnitude=np.abs(gained)
        knee=ceiling*0.78
        limited=np.where(magnitude<=knee,magnitude,knee+(ceiling-knee)*np.tanh((magnitude-knee)/(ceiling-knee)))
        candidate=np.sign(gained)*limited
        pre=out/'.mix_pre_gain.wav'
        wavfile.write(pre,SR,np.round(np.clip(candidate,-1,1)*32767).astype(np.int16))
        measured=loudnorm(pre)
        lufs=float(measured['input_i']); tp=float(measured['input_tp'])
        print(f'Calibration {iteration}/3: {lufs:.2f} LUFS, {tp:.2f} dBTP',flush=True)
        if -16.0 <= lufs <= -14.0 and tp <= -1.0:
            mix=candidate
            break
        # Correct loudness with a whole-program scalar; if TP is still high,
        # prioritize the -1.2 dBTP soft-limiter ceiling on the next pass.
        delta=target-lufs
        if tp > -1.2:
            delta=min(delta,-1.2-tp)
        gain*=10**(delta/20)
    else:
        raise RuntimeError(f'Could not meet loudness/true-peak targets in 3 passes: {measured}')
    final=out/"master_audio.wav"
    wavfile.write(final,SR,np.round(np.clip(mix,-1,1)*32767).astype(np.int16))
    pre.unlink(missing_ok=True)
    check=loudnorm(final)
    mono=mix.mean(axis=1)
    pre_seg=mono[round(15.4*SR):round(15.9*SR)]
    post_seg=mono[round(16.05*SR):round(16.6*SR)]
    early=mono[:3*SR]; pulse=mono[round(292/24*SR):round(383/24*SR)]
    qc={"sample_rate_hz":SR,"channels":2,"sample_count":N,"duration_sec":20.0,
        "input_integrated_lufs":float(measured["input_i"]),"static_gain_db":20*math.log10(max(gain,1e-12)),"calibration_iterations":iteration,"limiter":"soft knee with -1.2 dBTP target",
        "integrated_lufs":float(check["input_i"]),"true_peak_dbtp":float(check["input_tp"]),
        "pre_drop_rms_dbfs_15_40_15_90":rms_db(pre_seg),"post_drop_rms_dbfs_16_05_16_60":rms_db(post_seg),
        "pre_drop_to_post_drop_db":rms_db(pre_seg)-rms_db(post_seg),
        "first_3s_rms_dbfs":rms_db(early),"high_frequency_pulse_rms_dbfs":rms_db(pulse),
        "first_3s_vs_pulse_db":rms_db(early)-rms_db(pulse),
        "hard_metrics":{"integrated_lufs_pass":-16<=float(check["input_i"])<=-14,
                         "true_peak_pass":float(check["input_tp"])<=-1.0,
                         "cliff_drop_pass":rms_db(pre_seg)-rms_db(post_seg)>=15,
                         "first_3s_dynamic_pass":rms_db(early)-rms_db(pulse)<=-15}}
    qc["all_metrics_pass"]=all(qc["hard_metrics"].values())
    (root/"qa").mkdir(exist_ok=True)
    (root/"qa"/"final_audio_qc.json").write_text(json.dumps(qc,ensure_ascii=False,indent=2),encoding="utf-8")
    print(json.dumps(qc,ensure_ascii=False,indent=2))
    if readpath==converted: converted.unlink(missing_ok=True)
    if not qc["all_metrics_pass"]: raise RuntimeError("One or more audio hard metrics failed")

if __name__=="__main__": main()
