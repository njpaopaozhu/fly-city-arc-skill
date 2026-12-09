#!/usr/bin/env python3
"""Create an isolated generic CityArc project from the bundled template."""
import argparse
import json
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]

def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--city', required=True, help='City or region name')
    ap.add_argument('--subtitle', default='{{SUBTITLE}}', help='Optional end-card subtitle')
    ap.add_argument('--project-dir', required=True, type=Path, help='New/existing project directory')
    args = ap.parse_args()
    root = args.project_dir.expanduser().resolve()
    for rel in ('assets', 'audio/foley', 'blender', 'locked_assets', 'qa', 'output'):
        (root / rel).mkdir(parents=True, exist_ok=True)
    template = json.loads((HERE / 'templates' / 'timeline.template.json').read_text(encoding='utf-8'))
    template['city'] = args.city
    template['project'] = f'{args.city} City Arc'
    next(c for c in template['captions'] if c['id'] == 'c3')['text'] = '{{CAPTION_3}}'
    title = next(c for c in template['captions'] if c['id'] == 'title')
    title['text'] = args.city
    title['subtitle'] = args.subtitle
    for shot in template['shots']:
        shot['subject'] = f'{args.city} · 镜头 {shot["shot_id"]}（待填写）'
        if int(shot['shot_id']) <= 16:
            shot['label_zh'] = f'{{{{LABEL_{shot["shot_id"]}_ZH}}}}'
            shot['label_en'] = f'{{{{LABEL_{shot["shot_id"]}_EN}}}}'
    (root / 'timeline.json').write_text(json.dumps(template, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    (root / 'assets' / 'README.md').write_text(
        '# 镜头素材\n\n按两位镜号放入 `01.png`–`33.png`，或视频 `01.mp4`–`33.mp4`。视频优先。建议首帧 1920×1080；记录来源、生成方式和授权。缺素材请保留镜号，不用无关镜头替换。\n', encoding='utf-8')
    (root / 'audio' / 'foley' / 'README.md').write_text(
        '# 拟音素材\n\n按镜号或事件命名拟音文件，并记录来源与授权。BGM 放在 `audio/bgm.wav`（优先）或 `audio/bgm.mp3`。混音输出至 `output/master_audio.wav`。\n', encoding='utf-8')
    print(f'Initialized {args.city} project: {root}')
    print('Created timeline.json and assets/audio/blender/locked_assets/qa/output folders.')

if __name__ == '__main__':
    main()
