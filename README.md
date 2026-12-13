# arc-match-cut-skill

> **Zero external video-model API. Pure native Agent (`Codex` / `Claude Code` / `Antigravity`) + local Python & FFmpeg.**  
> Turn any city, industrial cluster, factory, or brand into a 20-second, 38-shot pixel-locked **Convex-Arc Match-Cut** promo film (inspired by the Claude promo format & `@xin_pai88825`'s Chaoshan viral remake).

**零外部视频模型 API 依赖**，不需要折腾付费视频生成接口：只要你的 Agent 支持原生生图（如 Codex `gpt-6.2-astra`）+ 本机装了 Python 与 FFmpeg，就能端到端全自动跑完 **38 镜分镜策划 → 批量无字出图 → 像素级弧顶自动对齐 → 自动反色宋体排版 → 视觉自检返修 → 1080p 成片合成**。

*(如果你想要极致流体动效，脚本已自带 `clips_override/shot_01.mp4`、`shot_38.mp4` 无损替换槽——自己用可灵/即梦/HappyWan/Veo 跑两条丢进去重跑一行命令就行，本项目不绑死任何付费视频 API。)*

---

## Showcase · 4 路并行实测样片（24 分钟产出 4 部 × 38 镜 = 152 镜）

| 01 苏州 · 《一盏姑苏》 | 02 温州龙湾阀门产业 · 《龙湾一阀》 |
| :---: | :---: |
| ![Suzhou 38-shot contact sheet](examples/sheet-01-suzhou.jpg) | ![Longwan Valve 38-shot contact sheet](examples/sheet-02-longwan-valve.jpg) |
| **03 伊犁 · 《一眼伊犁》** | **04 苏州中亿丰建设 · 《筑见未来》** |
| ![Yili 38-shot contact sheet](examples/sheet-03-yili.jpg) | ![Zhongyifeng 38-shot contact sheet](examples/sheet-04-zhongyifeng.jpg) |

---

## Quick Start（3 步开跑）

### 1. 环境依赖
- Python 3.10+ (`pip install pillow numpy`)
- `ffmpeg` & `ffprobe` 在系统 `PATH` 中
- 支持原生生图与看图的 Coding Agent（实测 **OpenAI Codex CLI `gpt-6.2-astra`** 完美闭环）

### 2. 安装 Skill
将本仓库放到你的 Agent Skills 目录（或直接在仓库目录下打开 Codex / Claude Code）：
- **Codex**：复制到 `~/.codex/skills/arc-match-cut-film/`
- **Claude Code**：复制到 `~/.claude/skills/arc-match-cut-film/`
- **Antigravity**：复制到 `~/.gemini/config/skills/arc-match-cut-film/`

### 3. 准备音轨 & 一句话开工
> 注：为避免音频版权问题，本仓库仅内置纯时间戳节拍表 [`assets/timeline.json`](assets/timeline.json)（38 镜，20.096s），**不含**原宣传片音频。

如果你手头有参考原片，一行命令自动提取音轨与切点：
```bash
python scripts/extract_ref.py --video path/to/reference.mp4 --out ./ref_kit
```

然后直接对你的 Agent 说：
> 使用 `arc-match-cut-film` 技能，在 `./my-film` 目录下为「【你的城市 / 产业带 / 品牌名】」制作一条 38 镜弧线 Match-Cut 20 秒宣传片，音频使用 `./ref_kit/bgm.aac`，合成后必须查看 `contact_sheet.jpg` 自检弧线对齐并修复瑕疵镜。

---

## Optional: 自己接入流体视频（BYO Video Clips）

如果想把开场（`#01`）或结尾定格（`#38`）升级成真实流体/水波/热气视频，无需改代码：
1. 取 `<work>/frames_raw/shot_01.png` 或 `shot_38.png` 丢给你喜欢的图生视频工具（可灵 / 即梦 / HappyWan / Veo 等）。
2. 把生成的视频命名为 `shot_01.mp4` / `shot_38.mp4` 放进 `<work>/clips_override/`。
3. 重新跑一行合成即可无损无缝替换进精确卡点：
```bash
python scripts/assemble.py --dir ./my-film --audio ./ref_kit/bgm.aac
```

## Bonus: 4 部片拼成 2×2 四格同步卡点大片
```bash
python scripts/make_quad.py \
  --inputs ./01-suzhou/final.mp4 ./02-longwan-valve/final.mp4 ./03-yili/final.mp4 ./04-zhongyifeng/final.mp4 \
  --out ./quad_showcase.mp4
```

## License
MIT
