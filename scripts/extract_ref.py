#!/usr/bin/env python3
"""Extract exact shot timeline, audio track, and reference contact sheet from any reference video.

Usage:
  python scripts/extract_ref.py --video reference.mp4 --out ./ref_kit
"""
from __future__ import annotations

import argparse
import json
import math
import re
import subprocess
import sys
from pathlib import Path


def run_cmd(cmd: list[str], capture: bool = False) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        cmd,
        capture_output=capture,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=True,
    )


def main() -> int:
    ap = argparse.ArgumentParser(description="Extract timeline, audio, and reference contact sheet from a video.")
    ap.add_argument("--video", required=True, help="Path to reference video (.mp4)")
    ap.add_argument("--out", required=True, help="Output directory for reference kit")
    ap.add_argument("--scene-threshold", type=float, default=0.16, help="FFmpeg scene change threshold (default: 0.16)")
    ap.add_argument("--min-shot-sec", type=float, default=0.18, help="Minimum shot duration in seconds (default: 0.18)")
    args = ap.parse_args()

    vid = Path(args.video).resolve()
    if not vid.is_file():
        print(f"ERROR: reference video not found: {vid}", file=sys.stderr)
        return 1

    out_dir = Path(args.out).resolve()
    frames_dir = out_dir / "ref_frames"
    frames_dir.mkdir(parents=True, exist_ok=True)

    # 1. Extract audio (AAC copy; fallback to re-encode AAC)
    bgm_aac = out_dir / "bgm.aac"
    try:
        run_cmd(["ffmpeg", "-y", "-i", str(vid), "-vn", "-c:a", "copy", str(bgm_aac)], capture=True)
    except subprocess.CalledProcessError:
        run_cmd(["ffmpeg", "-y", "-i", str(vid), "-vn", "-c:a", "aac", "-b:a", "192k", str(bgm_aac)], capture=True)

    # 2. Probe duration & fps
    dur_out = run_cmd(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(vid),
        ],
        capture=True,
    ).stdout.strip()
    total_dur = round(float(dur_out), 3)

    fps_out = run_cmd(
        [
            "ffprobe",
            "-v",
            "error",
            "-select_streams",
            "v:0",
            "-show_entries",
            "stream=r_frame_rate",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(vid),
        ],
        capture=True,
    ).stdout.strip()
    num, _, den = fps_out.partition("/")
    fps = int(round(float(num) / float(den))) if den else int(round(float(num)))

    # 3. Detect scene cuts
    proc = subprocess.run(
        [
            "ffmpeg",
            "-i",
            str(vid),
            "-vf",
            f"select='gt(scene,{args.scene_threshold})',showinfo",
            "-f",
            "null",
            "-",
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )

    cuts = [0.0]
    for line in proc.stderr.splitlines():
        if "pts_time:" in line:
            m = re.search(r"pts_time:([0-9.]+)", line)
            if m:
                t = round(float(m.group(1)), 3)
                if t - cuts[-1] >= args.min_shot_sec and t < total_dur - 0.5:
                    cuts.append(t)

    # 4. Sample midpoint frame for every shot
    shots = []
    for idx, start in enumerate(cuts):
        end = cuts[idx + 1] if idx + 1 < len(cuts) else total_dur
        is_finale = idx == len(cuts) - 1
        sample_t = round(start + (end - start) * (0.55 if is_finale else 0.50), 3)
        frame_path = frames_dir / f"shot_{idx + 1:02d}.jpg"
        run_cmd(
            [
                "ffmpeg",
                "-y",
                "-ss",
                f"{sample_t:.3f}",
                "-i",
                str(vid),
                "-frames:v",
                "1",
                "-q:v",
                "3",
                str(frame_path),
            ],
            capture=True,
        )
        shots.append(
            {
                "index": idx + 1,
                "start": start,
                "end": end,
                "duration": round(end - start, 3),
                "is_long_hero": (end - start) >= 0.95,
                "is_finale": is_finale,
            }
        )

    timeline = {
        "fps": fps,
        "width": 1920,
        "height": 1080,
        "total_duration": total_dur,
        "shot_count": len(shots),
        "shots": shots,
    }
    timeline_path = out_dir / "timeline.json"
    timeline_path.write_text(json.dumps(timeline, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # 5. Build 6-column reference contact sheet
    cols = 6
    rows = math.ceil(len(shots) / cols)
    contact_path = out_dir / "ref_contact_sheet.jpg"
    run_cmd(
        [
            "ffmpeg",
            "-y",
            "-pattern_type",
            "sequence",
            "-i",
            str(frames_dir / "shot_%02d.jpg"),
            "-vf",
            f"scale=320:180,tile={cols}x{rows}",
            "-frames:v",
            "1",
            "-q:v",
            "3",
            str(contact_path),
        ],
        capture=True,
    )

    print(
        json.dumps(
            {
                "ok": True,
                "shots": len(shots),
                "duration": total_dur,
                "fps": fps,
                "timeline": str(timeline_path),
                "audio": str(bgm_aac),
                "contact_sheet": str(contact_path),
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
