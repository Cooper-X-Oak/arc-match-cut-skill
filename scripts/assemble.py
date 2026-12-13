#!/usr/bin/env python3
"""Deterministic assembler for 38-shot Arc Match-Cut promo videos.

Zero external video-model API required: aligns still frames to a pixel-locked convex horizon arc,
overlays adaptive serif typography, adds gentle push & finale ripple/glow motion, and optionally
splices user-supplied fluid video clips from `clips_override/shot_XX.mp4` for any shot.

Usage:
  python scripts/assemble.py --dir ./my-project --audio ./ref_kit/bgm.aac
  python scripts/assemble.py --dir ./my-project --timeline ./assets/timeline.json --audio ./bgm.aac
"""
from __future__ import annotations

import argparse
import json
import math
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

SKILL_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_TIMELINE = SKILL_ROOT / "assets" / "timeline.json"

W, H = 1920, 1080
TARGET_ARC_Y = int(H * 0.505)  # ~545px at 1080p

FONT_CANDIDATES = [
    # Windows
    Path("C:/Windows/Fonts/STZHONGS.TTF"),
    Path("C:/Windows/Fonts/NotoSerifSC-VF.ttf"),
    Path("C:/Windows/Fonts/STSONG.TTF"),
    Path("C:/Windows/Fonts/simsun.ttc"),
    # macOS
    Path("/System/Library/Fonts/STHeiti Medium.ttc"),
    Path("/System/Library/Fonts/Songti.ttc"),
    Path("/Library/Fonts/Songti.ttc"),
    # Linux
    Path("/usr/share/fonts/opentype/noto/NotoSerifCJK-Regular.ttc"),
    Path("/usr/share/fonts/truetype/noto/NotoSerifSC-Regular.ttf"),
]


def load_font(size: int, explicit_font: str | None = None) -> ImageFont.FreeTypeFont:
    if explicit_font:
        p = Path(explicit_font)
        if p.is_file():
            return ImageFont.truetype(str(p), size=size)
    for p in FONT_CANDIDATES:
        if p.exists():
            return ImageFont.truetype(str(p), size=size)
    raise FileNotFoundError("No serif font found; pass --font /path/to/serif.ttf")


def find_raw_frame(raw_dir: Path, idx: int) -> Path:
    for ext in (".png", ".jpg", ".jpeg", ".webp"):
        cand = raw_dir / f"shot_{idx:02d}{ext}"
        if cand.exists():
            return cand
    matches = sorted(raw_dir.glob(f"*{idx:02d}*.*"))
    if matches:
        return matches[0]
    raise FileNotFoundError(f"Missing raw frame for shot #{idx:02d} in {raw_dir}")


def find_override_clip(clips_dir: Path, idx: int) -> Path | None:
    if not clips_dir.is_dir():
        return None
    for ext in (".mp4", ".mov", ".webm"):
        cand = clips_dir / f"shot_{idx:02d}{ext}"
        if cand.exists():
            return cand
    return None


def decode_clip_frames(clip_path: Path, count: int, fps: int) -> list[Image.Image]:
    """Decode `count` 1920x1080 RGB frames from an optional user-supplied video clip."""
    cmd = [
        "ffmpeg",
        "-i",
        str(clip_path),
        "-vf",
        f"fps={fps},scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H}",
        "-frames:v",
        str(count),
        "-f",
        "rawvideo",
        "-pix_fmt",
        "rgb24",
        "-",
    ]
    proc = subprocess.run(cmd, capture_output=True, check=True)
    frame_bytes = W * H * 3
    raw = proc.stdout
    n = len(raw) // frame_bytes
    if n == 0:
        raise RuntimeError(f"Failed to decode frames from override clip: {clip_path}")
    frames = [
        Image.frombytes("RGB", (W, H), raw[i * frame_bytes:(i + 1) * frame_bytes])
        for i in range(n)
    ]
    while len(frames) < count:
        frames.append(frames[-1])
    return frames[:count]


def cover_resize(img: Image.Image, tw: int, th: int) -> Image.Image:
    img = img.convert("RGB")
    iw, ih = img.size
    scale = max(tw / iw, th / ih)
    nw, nh = int(round(iw * scale)), int(round(ih * scale))
    resized = img.resize((nw, nh), Image.Resampling.LANCZOS)
    left = (nw - tw) // 2
    top = (nh - th) // 2
    return resized.crop((left, top, left + tw, top + th))


def detect_arc_apex_y(arr: np.ndarray) -> int:
    """Detect the Y coordinate of the convex arc apex along the central band."""
    h, w, _ = arr.shape
    cx0, cx1 = int(w * 0.44), int(w * 0.56)
    band = arr[:, cx0:cx1, :].astype(np.float32)
    bg_ref = np.median(band[int(h * 0.02):int(h * 0.18)], axis=(0, 1))
    row_mean = band.mean(axis=1)
    dist = np.linalg.norm(row_mean - bg_ref[None, :], axis=1)
    sky_noise = float(np.percentile(dist[int(h * 0.03):int(h * 0.25)], 95))
    thresh = max(18.0, sky_noise * 2.2 + 8.0)

    for y in range(int(h * 0.30), int(h * 0.72)):
        if np.all(dist[y:y + 6] > thresh):
            return y
    return TARGET_ARC_Y


def shift_and_fill_vertical(img: Image.Image, shift_y: int) -> Image.Image:
    """Shift image vertically (+ down, - up) while extending top/bottom strips seamlessly."""
    if abs(shift_y) < 2:
        return img
    shift_y = max(-int(H * 0.14), min(int(H * 0.14), shift_y))
    arr = np.array(img)
    out = np.empty_like(arr)
    if shift_y > 0:
        top_strip = arr[:12, :, :].mean(axis=0, keepdims=True)
        out[:shift_y] = np.clip(top_strip, 0, 255).astype(np.uint8)
        out[shift_y:] = arr[:H - shift_y]
    else:
        s = -shift_y
        out[:H - s] = arr[s:]
        bot_strip = arr[H - 12:, :, :].mean(axis=0, keepdims=True)
        out[H - s:] = np.clip(bot_strip, 0, 255).astype(np.uint8)
    return Image.fromarray(out, mode="RGB")


def choose_text_color(arr: np.ndarray, y_center: int, mode: str = "auto") -> tuple[int, int, int]:
    if mode == "light":
        return (245, 241, 233)
    if mode == "dark":
        return (26, 24, 21)
    y0, y1 = max(0, y_center - 45), min(H, y_center + 45)
    x0, x1 = int(W * 0.32), int(W * 0.68)
    patch = arr[y0:y1, x0:x1, :].astype(np.float32)
    luma = float((0.299 * patch[:, :, 0] + 0.587 * patch[:, :, 1] + 0.114 * patch[:, :, 2]).mean())
    return (26, 24, 21) if luma > 138.0 else (245, 241, 233)


def draw_title(
    img: Image.Image,
    title: str,
    font_path: str | None,
    is_finale: bool = False,
    text_color_mode: str = "auto",
    alpha: float = 1.0,
) -> Image.Image:
    if not title or alpha <= 0.01:
        return img
    arr = np.array(img)
    font_size = 56 if is_finale else 38
    y_pos = int(H * (0.39 if is_finale else 0.422))
    font = load_font(font_size, font_path)
    rgb = choose_text_color(arr, y_pos, text_color_mode)

    overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)

    chars = list(title)
    tracking = 6 if is_finale else 3
    widths = [draw.textbbox((0, 0), ch, font=font)[2] - draw.textbbox((0, 0), ch, font=font)[0] for ch in chars]
    total_w = sum(widths) + tracking * max(0, len(chars) - 1)
    bbox = draw.textbbox((0, 0), title, font=font)
    text_h = bbox[3] - bbox[1]
    x = (W - total_w) / 2.0
    y = y_pos - text_h / 2.0

    a_int = int(round(255 * max(0.0, min(1.0, alpha))))
    is_light = rgb[0] > 180
    cur_x = x
    for ch, cw in zip(chars, widths):
        if is_light:
            draw.text((cur_x, y + 1), ch, font=font, fill=(0, 0, 0, int(a_int * 0.28)))
        draw.text((cur_x, y), ch, font=font, fill=(rgb[0], rgb[1], rgb[2], a_int))
        cur_x += cw + tracking

    return Image.alpha_composite(img.convert("RGBA"), overlay).convert("RGB")


def apply_subtle_zoom(img: Image.Image, zoom: float) -> Image.Image:
    if abs(zoom - 1.0) < 1e-4:
        return img
    nw, nh = int(round(W * zoom)), int(round(H * zoom))
    scaled = img.resize((nw, nh), Image.Resampling.BILINEAR)
    left = (nw - W) // 2
    top = (nh - H) // 2
    return scaled.crop((left, top, left + W, top + H))


def render_finale_frame(
    base_img: Image.Image,
    t_local: float,
    duration: float,
    title: str,
    font_path: str | None,
    text_color_mode: str,
    fx: str = "ripple",
    from_video_clip: bool = False,
) -> Image.Image:
    p = max(0.0, min(1.0, t_local / max(duration, 0.01)))
    frame = base_img if from_video_clip else apply_subtle_zoom(base_img, 1.0 + 0.032 * (1.0 - (1.0 - p) ** 2))
    arr = np.array(frame, dtype=np.float32)

    if not from_video_clip and fx in ("ripple", "glow"):
        yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
        cx, cy = W * 0.5, H * 0.67
        rx = (xx - cx) / (W * 0.32)
        ry = (yy - cy) / (H * 0.11)
        r = np.sqrt(rx * rx + ry * ry)
        mask_lower = np.clip((yy - H * 0.515) / (H * 0.05), 0.0, 1.0)

        if fx == "ripple":
            t_rip = max(0.0, t_local - 0.25)
            wave = t_rip * 0.42
            ring = np.exp(-((r - wave) / 0.11) ** 2) * math.exp(-t_rip * 0.65)
            ring2 = np.exp(-((r - max(0.0, wave - 0.22)) / 0.14) ** 2) * math.exp(-t_rip * 0.75) * 0.6
            shimmer = (ring + ring2) * mask_lower * np.exp(-r * 0.7)
            arr[:, :, 0] += shimmer * 32.0
            arr[:, :, 1] += shimmer * 26.0
            arr[:, :, 2] += shimmer * 19.0
        else:
            breath = 0.5 + 0.5 * math.sin(t_local * 1.4)
            rim = np.exp(-((yy - H * 0.52) / (H * 0.06)) ** 2) * np.exp(-((xx - W * 0.5) / (W * 0.42)) ** 2)
            arr += rim[:, :, None] * (11.0 + 13.0 * breath)

    if t_local > duration - 0.35:
        fade = max(0.0, (duration - t_local) / 0.35)
        arr *= (0.15 + 0.85 * fade)

    out_img = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), mode="RGB")
    title_alpha = max(0.0, min(1.0, (t_local - 0.28) / 0.65))
    return draw_title(out_img, title, font_path, is_finale=True, text_color_mode=text_color_mode, alpha=title_alpha)


def main() -> int:
    ap = argparse.ArgumentParser(description="Assemble 38-shot Arc Match-Cut video with pixel-locked arc alignment.")
    ap.add_argument("--dir", required=True, help="Project working directory containing storyboard.json & frames_raw/")
    ap.add_argument("--timeline", default=str(DEFAULT_TIMELINE), help="Path to timeline.json")
    ap.add_argument("--audio", default=None, help="Optional audio file (e.g. bgm.aac / bgm.wav)")
    ap.add_argument("--font", default=None, help="Optional serif font path (.ttf / .ttc)")
    ap.add_argument("--no-auto-align", action="store_true", help="Disable automatic arc apex detection")
    args = ap.parse_args()

    work = Path(args.dir).resolve()
    sb_path = work / "storyboard.json"
    raw_dir = work / "frames_raw"
    clips_dir = work / "clips_override"
    aligned_dir = work / "frames_aligned"
    aligned_dir.mkdir(parents=True, exist_ok=True)

    timeline = json.loads(Path(args.timeline).read_text(encoding="utf-8"))
    sb_raw = json.loads(sb_path.read_text(encoding="utf-8"))
    sb_shots = sb_raw["shots"] if isinstance(sb_raw, dict) and "shots" in sb_raw else sb_raw
    t_shots = timeline["shots"]
    if len(sb_shots) != len(t_shots):
        raise ValueError(f"Expected {len(t_shots)} shots in storyboard.json, got {len(sb_shots)}")

    fps = int(timeline.get("fps", 25))
    total_dur = float(timeline["total_duration"])
    total_frames = int(round(total_dur * fps))

    # Pre-assign frame indices to shots so optional video overrides know exact frame count
    shot_frame_ranges: list[list[int]] = [[] for _ in range(len(t_shots))]
    cur = 0
    for f in range(total_frames):
        t = f / fps
        while cur + 1 < len(t_shots) and t >= float(t_shots[cur + 1]["start"]) - 1e-6:
            cur += 1
        shot_frame_ranges[cur].append(f)

    aligned_bases: list[Image.Image] = []
    titled_previews: list[Image.Image] = []
    override_frames: dict[int, list[Image.Image]] = {}
    align_report = []

    for idx0, (ts, sb) in enumerate(zip(t_shots, sb_shots)):
        i = idx0 + 1
        title = str(sb.get("title", "")).strip()
        color_mode = str(sb.get("text_color", "auto"))
        is_finale = bool(ts.get("is_finale"))

        clip_path = find_override_clip(clips_dir, i)
        if clip_path is not None:
            needed = max(1, len(shot_frame_ranges[idx0]))
            decoded = decode_clip_frames(clip_path, needed, fps)
            override_frames[idx0] = decoded
            base = decoded[len(decoded) // 2]
            detected_y, shift = TARGET_ARC_Y, 0
            src_name = f"clips_override/{clip_path.name}"
        else:
            raw_path = find_raw_frame(raw_dir, i)
            img = cover_resize(Image.open(raw_path), W, H)
            manual_shift = int(sb.get("y_shift_px", 0) or 0)
            do_auto = (not args.no_auto_align) and sb.get("auto_align", True)
            detected_y = detect_arc_apex_y(np.array(img))
            shift = manual_shift + ((TARGET_ARC_Y - detected_y) if do_auto else 0)
            base = shift_and_fill_vertical(img, shift)
            src_name = raw_path.name

        aligned_bases.append(base)
        titled = draw_title(base, title, args.font, is_finale=is_finale, text_color_mode=color_mode, alpha=1.0)
        titled.save(aligned_dir / f"shot_{i:02d}.png", optimize=True)
        titled_previews.append(titled)
        align_report.append(
            {"index": i, "title": title, "detected_y": detected_y, "applied_shift": shift, "src": src_name}
        )

    (work / "align_report.json").write_text(json.dumps(align_report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # Build 6xN contact sheet
    cols = 6
    rows = math.ceil(len(titled_previews) / cols)
    tw, th = 384, 216
    sheet = Image.new("RGB", (cols * tw, rows * th), (12, 12, 14))
    for idx0, im in enumerate(titled_previews):
        r, c = divmod(idx0, cols)
        sheet.paste(im.resize((tw, th), Image.Resampling.LANCZOS), (c * tw, r * th))
    sheet_path = work / "contact_sheet.jpg"
    sheet.save(sheet_path, quality=92)

    # Mux video (+ optional audio)
    out_mp4 = work / "final.mp4"
    ffmpeg_cmd = [
        "ffmpeg",
        "-y",
        "-f",
        "rawvideo",
        "-vcodec",
        "rawvideo",
        "-pix_fmt",
        "rgb24",
        "-s",
        f"{W}x{H}",
        "-r",
        str(fps),
        "-i",
        "-",
    ]
    if args.audio and Path(args.audio).is_file():
        ffmpeg_cmd += [
            "-i",
            str(Path(args.audio).resolve()),
            "-map",
            "0:v:0",
            "-map",
            "1:a:0",
            "-c:a",
            "aac",
            "-b:a",
            "192k",
            "-shortest",
        ]
    ffmpeg_cmd += [
        "-c:v",
        "libx264",
        "-preset",
        "medium",
        "-crf",
        "17",
        "-pix_fmt",
        "yuv420p",
        "-movflags",
        "+faststart",
        str(out_mp4),
    ]

    proc = subprocess.Popen(ffmpeg_cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    assert proc.stdin is not None

    shot_idx = 0
    local_frame_idx = 0
    for f in range(total_frames):
        t = f / fps
        while shot_idx + 1 < len(t_shots) and t >= float(t_shots[shot_idx + 1]["start"]) - 1e-6:
            shot_idx += 1
            local_frame_idx = 0

        ts = t_shots[shot_idx]
        sb = sb_shots[shot_idx]
        t_local = max(0.0, t - float(ts["start"]))
        dur = float(ts["duration"])
        is_finale = bool(ts.get("is_finale"))
        title = str(sb.get("title", "")).strip()
        color_mode = str(sb.get("text_color", "auto"))

        if shot_idx in override_frames:
            clip_seq = override_frames[shot_idx]
            clip_frame = clip_seq[min(local_frame_idx, len(clip_seq) - 1)]
            if is_finale:
                frame_img = render_finale_frame(
                    clip_frame, t_local, dur, title, args.font, color_mode, from_video_clip=True
                )
            else:
                frame_img = draw_title(clip_frame, title, args.font, is_finale=False, text_color_mode=color_mode, alpha=1.0)
        elif is_finale:
            fx = str(sb.get("finale_fx", "ripple"))
            frame_img = render_finale_frame(
                aligned_bases[shot_idx], t_local, dur, title, args.font, color_mode, fx=fx, from_video_clip=False
            )
        elif dur >= 0.90:
            p = min(1.0, t_local / max(dur, 0.01))
            pushed = apply_subtle_zoom(aligned_bases[shot_idx], 1.0 + 0.018 * p)
            frame_img = draw_title(pushed, title, args.font, is_finale=False, text_color_mode=color_mode, alpha=1.0)
        else:
            frame_img = titled_previews[shot_idx]

        proc.stdin.write(frame_img.tobytes())
        local_frame_idx += 1

    proc.stdin.close()
    err = proc.stderr.read().decode("utf-8", errors="replace") if proc.stderr else ""
    ret = proc.wait()
    if ret != 0:
        print(err, file=sys.stderr)
        return ret

    print(
        json.dumps(
            {
                "ok": True,
                "mp4": str(out_mp4),
                "contact_sheet": str(sheet_path),
                "frames": total_frames,
                "override_shots": sorted(i + 1 for i in override_frames.keys()),
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
