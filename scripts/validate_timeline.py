#!/usr/bin/env python3
"""Validate the standard 20-second 33-shot CityArc timing contract."""
import argparse
import json
from pathlib import Path

def validate(path: Path):
    data = json.loads(path.read_text(encoding='utf-8'))
    checks = []
    def require(ok, msg):
        if not ok: raise ValueError(msg)
    require(data.get('total_frames') == 480, 'total_frames must equal 480')
    require(data.get('fps') == 24, 'fps must equal 24')
    require(data.get('duration_sec') == 20.0, 'duration_sec must equal 20.0')
    require(data.get('width') == 1920 and data.get('height') == 1080, 'frame size must be 1920x1080')
    shots = data.get('shots', [])
    require(len(shots) == 33, f'expected 33 shots, got {len(shots)}')
    require([s.get('shot_id') for s in shots] == [f'{i:02}' for i in range(1,34)], 'shot IDs must be 01..33')
    require(shots[0]['start_frame'] == 0, 'first shot must start at frame 0')
    for shot in shots:
        sid = shot['shot_id']
        require(shot['end_frame'] - shot['start_frame'] == shot['duration_frames'], f'duration mismatch in shot {sid}')
        require(shot.get('bg_tone') in ('dark','light'), f'invalid bg_tone in shot {sid}')
        require(isinstance(shot.get('needs_top_black_rolloff'), bool), f'invalid rolloff flag in shot {sid}')
    for left,right in zip(shots,shots[1:]):
        require(left['end_frame'] == right['start_frame'], f'gap/overlap between {left["shot_id"]} and {right["shot_id"]}')
    require(sum(s['duration_frames'] for s in shots) == 480, 'shot durations must total 480')
    require(shots[-1]['start_frame'] == 383 and shots[-1]['end_frame'] == 480, 'shot 33 must be 383..480')
    require(data.get('cliff_drop_frame') == 383, 'cliff_drop_frame must equal 383')
    captions = data.get('captions', [])
    for c in captions: require(0 <= c['start_frame'] < c['end_frame'] <= 480, f'caption out of bounds: {c.get("id")}')
    c3 = next((c for c in captions if c.get('id') == 'c3'), None)
    require(c3 is not None and c3['end_frame'] <= 350, 'c3 must end by frame 350')

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--project-dir',type=Path,default=Path.cwd(),help='Project directory (default: current directory)')
    args=ap.parse_args(); path=args.project_dir.resolve()/'timeline.json'
    validate(path)
    print('PASS timeline: 480 frames @ 24fps, 1920x1080, duration 20.0s')
    print('PASS shots: 33 contiguous IDs; shot 33 = 383..480')
    print('PASS captions: in bounds; c3 exits by frame 350')

if __name__=='__main__': main()
