---
name: fly-city-arc
description: >-
  Reproducible 20-second, 33-shot city-arc production workflow with locked
  geometry, scheme A bilingual labels, frame-383 audio cliff, Blender plates,
  cover generation, delivery QA, and platform copy.
---

# FLY CityArc

**Version: 2.1**

Reusable, project-independent production workflow. The project's `timeline.json` is the timing source of truth. Verify city facts, media provenance, rights and brand assets in the project itself.

## Production contract

- Master: 1920×1080, 24 fps, 480 frames, 20 seconds; arc apex x=50%, y=50.5%; frame 383 is the synchronized picture/sound cliff.
- Build, check and deliver in five gated stages. A failed gate returns only affected shots to review.
- Keep the first frame of every shot stable. AI imagery is illustrative, not evidence of a factual place claim. Never replace missing shots with unrelated media.

## Scheme A bilingual place labels

- Shots 01–16 may carry `label_zh` and `label_en`. Use short, verified names. The Chinese line is centered at y=0.305H in 40 px serif type; English is uppercase at y=0.352H in 16 px type with expanded tracking. Slow shots use 4-frame easing; medium/fast shots use 2 frames.
- Sample the actual text-area background each frame: luma >145 uses ink `(24,28,36)`, otherwise clean white `(246,248,252)`. Use only a subtle 1 px offset stroke; never add a Gaussian dark patch or label panel. The previous lower-right landmark label is removed.
- Shots 17–32 show no bilingual names. They may show only `c3`, within its timeline window and ending no later than frame 340.
- Shot 33 carries the large main title and subtitle from the `title` caption. The final 8 frames blend to the clean, unlettered first image. Do not place title text inside generated imagery.
- `--bilingual-mode off` disables bilingual labels for comparison; the default is `plan-a`.

## Stage 1 — Lock specification and project skeleton

```powershell
python scripts/init_project.py --city "城市名" --subtitle "副标题" --project-dir ./city-project
python scripts/validate_timeline.py --project-dir ./city-project
```

Review all 33 shot IDs, contiguous frame intervals, captions, bilingual place names, audio stop and arc target. Record source and rights. **Gate:** timeline validation passes and all requested fact claims have evidence owners.

## Stage 2 — First frames and arc preview

Create/select clean 16:9 photographic frames. **Never paste the Chinese title line or any title/caption text into an image-generation prompt.** Append this exact negative constraint to every still-image prompt:

`STRICTLY ZERO TEXT, NO CHINESE CHARACTERS, NO LETTERS, PURE PHOTOGRAPH ONLY`

Keep logos, signs and incidental writing out of frame where practical. Render typography in post. Inspect the actual first frames and arc projection before extending the style. **Gate:** representative first frames pass visual, factual and geometry review.

## Stage 3 — Motion and editing rhythm

Use first-frame-guided image-to-video with fixed horizon and stable geometry, or run:

```powershell
python scripts/render_final.py --project-dir ./city-project --motion-fx --bilingual-mode plan-a
```

Review shot boundaries and acceleration around frames 210, 254, 292 and 383. Check that c3 exits by 340 and that 17–32 have no place labels. `--platform-lite` additionally writes a CRF 21 upload copy, targeting roughly 12–16 MB; verify its actual size and playback.

## Stage 4 — Sound, captions and composite

```powershell
python scripts/analyze_audio.py --project-dir ./city-project --audio ./city-project/audio/bgm.wav
python scripts/mix_audio.py --project-dir ./city-project --target-lufs -15 --drop-db 22
```

`mix_audio.py` uses a transparent soft-knee limiter aimed at -1.2 dBTP, followed by up to three whole-program linear static-gain calibration passes. It does not use dynamic loudness normalization to solve peak conflicts. Acceptance: -14 to -16 LUFS, true peak ≤ -1.0 dBTP, frame-383 drop ≥15 dB, opening 3 seconds ≤-15 dB relative to the pulse section. A conflict fails visibly rather than silently lowering the whole mix.

## Stage 5 — QA, covers and delivery

```powershell
python scripts/render_final.py --project-dir ./city-project --motion-fx --platform-lite
python scripts/build_covers_and_copy.py --project-dir ./city-project --bottom-style auto
```

`render_final.py` writes `qa/final_qa_sheet.jpg` (12 sampled frames) and `qa/final_audio_qc.json`, probes and fully decodes the final output. `build_covers_and_copy.py` accepts `--video PATH`; without it, it discovers `output/final_*.mp4` (excluding `_lite`). `--bottom-style water` adds a softened vertical reflection and fading water extension for lake/bridge scenes. `architecture` uses a warm dark architectural-shadow fade; it never mirrors eaves or dougong brackets. `auto` selects from project shot descriptions. Check cover safe areas and actual delivery files before release.

## Eight hard rejection rules

1. Runtime, frame rate, dimensions, total frames or shot intervals drift from the timeline.
2. The 50.5% apex is lost or jumps without an intentional transition.
3. Horizon, architecture or principal shapes shake, warp or melt.
4. The acceleration curve or synchronized frame-383 picture/sound stop is missing.
5. Unverified place, heritage or industry claims are presented as fact.
6. Rights, privacy, watermark or original brand-asset requirements fail.
7. Text is wrong, unreadable, unsafe, baked into generated images, or c3 runs beyond frame 340.
8. Decode, frame count, audio metrics, output location or required QA artifacts fail.

Stop on failure; record shot/frame, evidence and correction. Overall impression cannot waive a failed check.

## CLI quick reference

| Script | Command |
|---|---|
| Initialize | `python scripts/init_project.py --city "苏州" --subtitle "江南园林 · 姑苏新韵" --project-dir ./suzhou` |
| Validate | `python scripts/validate_timeline.py --project-dir ./suzhou` |
| Lock arcs | `python scripts/lock_arcs.py --project-dir ./suzhou --calibration ./suzhou/arc_calibration.json` |
| Analyze audio | `python scripts/analyze_audio.py --project-dir ./suzhou --audio ./suzhou/audio/bgm.wav` |
| Mix audio | `python scripts/mix_audio.py --project-dir ./suzhou --target-lufs -15 --drop-db 22` |
| Render | `python scripts/render_final.py --project-dir ./suzhou [--motion-fx] [--platform-lite] [--bilingual-mode plan-a|off]` |
| Covers/copy | `python scripts/build_covers_and_copy.py --project-dir ./suzhou [--video PATH] [--bottom-style auto|water|architecture] [--cover-shot 33]` |
| Blender plates | `blender --background --python blender/render_arc_templates.py -- --preset brass_rim --frames 21 --output-dir ./suzhou/assets --smoke-test` |

Blender presets: `brass_rim`, `jade_bi`, `bronze_ding`, `tech_rail`, `twilight_bridge`. Blender 5.x is required only for these plates. See `references/FLY_城市弧线宣传片_AI自动流开源手册.md` for prompt patterns and review notes.
