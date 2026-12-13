---
name: arc-match-cut-film
description: >-
  End-to-end 38-shot convex-arc Match-Cut promo video workflow (20s beat-synced, 1080p)
  using native Agent image generation + local Python/FFmpeg assembly. Zero external video
  model API required; optional per-shot video clips can be dropped into clips_override/.
  Trigger when asked to create a Claude-style arc match-cut promo video for any city,
  industry cluster, factory, brand, or product.
---

# arc-match-cut-film

Produce a 20-second, 38-shot convex-arc Match-Cut promo video in a single working directory with zero external video-generation API dependencies.

## Inputs & Prerequisites
- Required tools: native image generation (`image_gen` / `image-generator`), image inspection (`view_image` / `read_file`), `python` (`Pillow`, `numpy`), and `ffmpeg` / `ffprobe`.
- Audio & beat source (choose one):
  - **Bring your own reference video**: run `scripts/extract_ref.py --video <ref.mp4> --out <work>/ref_kit` to extract `bgm.aac`, `timeline.json`, and `ref_contact_sheet.jpg`.
  - **Use bundled beat timing**: use `assets/timeline.json` (38 shots, `20.096s`, `25fps`) and supply your own `--audio <track.aac|mp3|wav>` (or omit `--audio` for a silent master).

## Hard Visual & Editorial Constraints
1. **Single Convex-Arc Anchor (Every Shot)**:
   - Aspect ratio `16:9` (`1920x1080`).
   - Lower half (`Y = 50%..100%`) shows a macro/close-up subject whose top boundary forms a symmetrical, gently curving convex horizon arc peaking at `X = 50%, Y = 50.5%` and sloping to `Y = 62%..65%` at both edges.
   - Upper half (`Y = 0%..49%`) is a completely uncluttered solid or softly lit single-tone background with zero distracting objects.
   - **Never render text inside generated images**: enforce `no text, no typography, no watermark, no border` in every image prompt. All titles are composited deterministically during assembly.
2. **Narrative & Color Rhythm**:
   - Group the 38 shots into 5–6 coherent chapters with clear progression; shot `#38` (`16.000s..20.096s`, `4.096s`) must act as the thematic closing anchor.
   - Alternate upper-half background tones (deep crimson, forest green, navy, obsidian, sky blue, warm sand, mist grey) across consecutive shots; avoid 5+ identical background hues in a row.
3. **Hard Cuts & Hero Motion**:
   - Shots `#01..#37` use crisp hard cuts synced to `timeline.json` (no cross-fades).
   - Opening long shots (`>= 0.9s`) receive subtle push-in; shot `#38` receives push-in, subtle light/ripple animation, and title fade-in at `+0.28s`.
   - **Optional fluid video override (BYO video model)**: if the user generates real video clips externally (e.g. Kling / Wan / Veo / Sora) for hero shots, place them in `<work>/clips_override/shot_01.mp4` or `shot_38.mp4`. `assemble.py` automatically splices them in frame-accurately without changing anything else.

## Deterministic Workflow

### Step 1: Storyboard (`<work>/storyboard.json`)
Create `<work>/storyboard.json` containing exactly 38 entries (`shots` array):
```json
{
  "theme": "Topic Name",
  "shots": [
    {
      "index": 1,
      "chapter": "Chapter 1",
      "title": "2-5 char title",
      "bg_color_desc": "warm apricot sand",
      "text_color": "auto",
      "finale_fx": "ripple",
      "prompt": "Macro close-up, 16:9 widescreen. The lower half of the frame is filled by [SUBJECT], whose top edge forms a smooth symmetrical gently curving convex horizon arc peaking at exact center (50% height) and sloping gently to ~63% height at left and right edges. The upper half (top 49%) is a completely clean, uncluttered minimalist [BACKGROUND] with zero objects. Ultra-detailed photographic texture, cinematic lighting, no text, no typography, no watermark, no border."
    }
  ]
}
```

### Step 2: Generate 38 Clean Stills (`<work>/frames_raw/shot_01.png` .. `shot_38.png`)
Generate all 38 widescreen `16:9` text-free frames in parallel batches and save them as `shot_01.png` through `shot_38.png` under `<work>/frames_raw/`.

### Step 3: Auto-Align & Assemble
Run the deterministic assembler relative to this skill directory:
```bash
python scripts/assemble.py \
  --dir "<work>" \
  --timeline "assets/timeline.json" \
  --audio "<path/to/bgm.aac>"
```
Outputs inside `<work>`:
- `frames_aligned/shot_01.png..shot_38.png` (arc apex vertically aligned to `Y ≈ 545px`, serif title overlaid with automatic light/dark contrast)
- `align_report.json` (per-shot detected apex `Y` and applied shift)
- `contact_sheet.jpg` (6×7 visual audit grid)
- `final.mp4` (`1920x1080`, `25fps`, H.264 `yuv420p`, AAC audio)

### Step 4: Mandatory Visual Self-Audit & Repair Loop
1. Inspect `<work>/contact_sheet.jpg` directly using your image viewing tool.
2. Check every tile for: broken arc continuity, vertical drift (`> 5px`), cluttered upper background, accidental gibberish text, or anatomical/material artifacts.
3. For any defective shot:
   - If only vertical alignment is off, set `"auto_align": false` and `"y_shift_px": <delta>` on that shot in `storyboard.json`.
   - If the geometry or visual quality fails, regenerate `frames_raw/shot_XX.png`.
4. Re-run `scripts/assemble.py` and re-inspect `contact_sheet.jpg` until zero defective tiles remain.
5. Verify `<work>/final.mp4` with `ffprobe` (confirm `1920x1080`, expected duration, video + audio streams).

## Exit Criteria
Done only when `<work>/final.mp4`, `<work>/contact_sheet.jpg`, `<work>/storyboard.json`, and all 38 `frames_raw/` exist, `contact_sheet.jpg` passes visual inspection, and `ffprobe` confirms valid output.
