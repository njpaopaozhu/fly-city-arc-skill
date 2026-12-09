# fly-city-arc

面向城市短片的可复现生产技能：以 20 秒、33 镜时间线为单一真相源，锁定弧顶、递进节奏、声画急停和可验证交付。v2.1 加入方案 A 双语地名、AI 图片零文字门禁、软限幅校准及双场景封面延展。

## 核心特性

- 1920×1080、24fps、480 帧；弧顶锚点 x=50%、y=50.5%；第 383 帧声画骤停。
- 时间线初始化、连续帧校验、弧线检查、音频分析/混音、最终渲染、封面与发布文案生成。
- 方案 A：01–16 镜精致中英地名，17–32 镜仅在指定窗口显示 c3，33 镜片名落版并在片尾 8 帧回到干净首帧。
- 渲染输出含 12 帧 QA 拼图和最终音频/视频指标 JSON；所有素材来源、事实与授权由项目记录。

## 目录结构

```text
README.md  SKILL.md  .gitignore
references/  templates/  scripts/  blender/
```

## 环境依赖

Python 3.10+；NumPy、OpenCV、Pillow、SciPy；FFmpeg/ffprobe。Blender 5.x 仅用于 Blender 模板。渲染文字需系统可用的中英文字体。Windows 示例中的 `NUL` 会由 FFmpeg 用作空输出。

## 五阶段命令速查

从仓库根目录运行；每个项目独立保存自己的 `timeline.json`、素材与输出。

```powershell
# 1. 规格与骨架
python scripts/init_project.py --city "苏州" --subtitle "江南园林 · 姑苏新韵" --project-dir ./suzhou
python scripts/validate_timeline.py --project-dir ./suzhou

# 2. 首帧与弧线：先准备 assets/01.png…33.png，再锁定/检查弧线
python scripts/lock_arcs.py --project-dir ./suzhou --calibration ./suzhou/arc_calibration.json

# 3. 动态与节奏：生成/审核 locked_assets/ 镜头，预览轻动效
python scripts/render_final.py --project-dir ./suzhou --motion-fx --bilingual-mode plan-a

# 4. 声音、字幕与合成
python scripts/analyze_audio.py --project-dir ./suzhou --audio ./suzhou/audio/bgm.wav
python scripts/mix_audio.py --project-dir ./suzhou --target-lufs -15 --drop-db 22

# 5. QA、封面与发布副本
python scripts/render_final.py --project-dir ./suzhou --motion-fx --platform-lite
python scripts/build_covers_and_copy.py --project-dir ./suzhou --bottom-style auto
```

完整参数与门禁见 [SKILL.md](SKILL.md)；生成提示词和审片方法见 [开源手册](references/FLY_城市弧线宣传片_AI自动流开源手册.md)。

## 致谢与合规

感谢 zahT3/china 对可复用图像与工程方法的开源贡献，以及 Blender 社区的 3D 工具。具体素材、模型、音乐和软件均须遵循各自许可；城市事实需核实，合成内容按平台要求标注。本项目不代表城市官方宣传或任何厂商背书。
