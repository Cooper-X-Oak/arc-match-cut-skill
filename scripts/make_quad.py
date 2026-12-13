#!/usr/bin/env python3
"""Combine 4 beat-synced Arc Match-Cut videos into one synchronized 2x2 quad showcase (1920x1080)."""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path


def main() -> int:
    ap = argparse.ArgumentParser(description="Render a 2x2 synchronized quad showcase from 4 MP4 videos.")
    ap.add_argument("--inputs", nargs=4, required=True, help="Exactly 4 input MP4 paths (TL, TR, BL, BR)")
    ap.add_argument("--out", required=True, help="Output MP4 path")
    ap.add_argument("--audio-index", type=int, default=0, choices=[0, 1, 2, 3], help="Which input provides audio (default: 0)")
    args = ap.parse_args()

    ins = [Path(p).resolve() for p in args.inputs]
    for p in ins:
        if not p.is_file():
            print(f"ERROR: input not found: {p}", file=sys.stderr)
            return 1

    out = Path(args.out).resolve()
    out.parent.mkdir(parents=True, exist_ok=True)

    fc = (
        "[0:v]scale=958:538,pad=960:540:0:0:color=0x111216[v0];"
        "[1:v]scale=958:538,pad=960:540:2:0:color=0x111216[v1];"
        "[2:v]scale=958:538,pad=960:540:0:2:color=0x111216[v2];"
        "[3:v]scale=958:538,pad=960:540:2:2:color=0x111216[v3];"
        "[v0][v1]hstack=inputs=2[top];"
        "[v2][v3]hstack=inputs=2[bot];"
        "[top][bot]vstack=inputs=2[v]"
    )

    cmd = ["ffmpeg", "-y"]
    for p in ins:
        cmd += ["-i", str(p)]
    cmd += [
        "-filter_complex",
        fc,
        "-map",
        "[v]",
        "-map",
        f"{args.audio_index}:a:0",
        "-c:v",
        "libx264",
        "-preset",
        "medium",
        "-crf",
        "18",
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "copy",
        "-movflags",
        "+faststart",
        str(out),
    ]

    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    print(json.dumps({"ok": True, "out": str(out), "bytes": out.stat().st_size}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
