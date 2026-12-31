#!/usr/bin/env python3
"""Merge rendered .mp4 chunks in output/ with an audio track via FFmpeg.

Designed for stitching 20-second Kaggle GPU clips into a final long-form video
(for example, a 10-minute / 600s animation).
"""

import argparse
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent
OUTPUT_DIR = ROOT_DIR / "output"


def natural_key(path: Path) -> list[int | str]:
    return [int(part) if part.isdigit() else part.lower() for part in re.split(r"(\d+)", path.name)]


def collect_clips(input_dir: Path, explicit_clips: list[str] | None, exclude: Path) -> list[Path]:
    if explicit_clips:
        clips = [Path(c).resolve() for c in explicit_clips]
    else:
        clips = sorted(
            (p.resolve() for p in input_dir.glob("*.mp4") if p.resolve() != exclude.resolve()),
            key=natural_key,
        )
    missing = [str(c) for c in clips if not c.is_file()]
    if missing:
        raise FileNotFoundError(f"Missing clip(s): {', '.join(missing)}")
    if not clips:
        raise FileNotFoundError(f"No .mp4 clips found in {input_dir}")
    return clips


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Concatenate .mp4 clips in output/ and optionally mux an audio track."
    )
    parser.add_argument(
        "--input-dir", default=str(OUTPUT_DIR), help="Directory containing .mp4 chunks (default: output/)"
    )
    parser.add_argument(
        "--clips", nargs="*", default=None, help="Optional explicit ordered list of .mp4 files"
    )
    parser.add_argument(
        "--audio", default=None, help="Optional audio file (WAV/MP3/AAC/FLAC) to mux with the video"
    )
    parser.add_argument(
        "--out", default=str(ROOT_DIR / "final_video.mp4"), help="Output .mp4 path (default: final_video.mp4)"
    )
    parser.add_argument(
        "--duration", type=float, default=None,
        help="Optional output duration cap in seconds (e.g. 600 for 10 minutes)"
    )
    parser.add_argument(
        "--reencode", action="store_true",
        help="Re-encode video to H.264 (use if clips have mismatched codecs, fps, or resolutions)"
    )
    parser.add_argument(
        "--crf", type=int, default=18, help="H.264 CRF when using --reencode (default: 18)"
    )
    parser.add_argument(
        "--audio-bitrate", default="192k", help="AAC bitrate when muxing audio (default: 192k)"
    )
    parser.add_argument(
        "--shortest", action="store_true",
        help="Stop output when the shorter of video or audio ends"
    )
    parser.add_argument(
        "--dry-run", action="store_true", help="Print the FFmpeg command without running it"
    )
    args = parser.parse_args()

    out_path = Path(args.out).resolve()
    clips = collect_clips(Path(args.input_dir), args.clips, out_path)

    print(f"Found {len(clips)} clip(s) to stitch:")
    for clip in clips:
        print(f"  - {clip.name}")

    audio_path: Path | None = None
    if args.audio:
        audio_path = Path(args.audio).resolve()
        if not audio_path.is_file():
            print(f"error: audio file not found: {audio_path}", file=sys.stderr)
            return 1

    with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False, encoding="utf-8") as tmp:
        list_path = Path(tmp.name)
        for clip in clips:
            escaped = str(clip).replace("'", "'\\''")
            tmp.write(f"file '{escaped}'\n")

    try:
        cmd = ["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(list_path)]
        if audio_path:
            cmd.extend(["-i", str(audio_path), "-map", "0:v:0", "-map", "1:a:0"])
        else:
            cmd.extend(["-map", "0:v:0", "-map", "0:a?"])

        if args.reencode:
            cmd.extend(["-c:v", "libx264", "-preset", "medium", "-crf", str(args.crf), "-pix_fmt", "yuv420p"])
        else:
            cmd.extend(["-c:v", "copy"])

        if audio_path:
            cmd.extend(["-c:a", "aac", "-b:a", args.audio_bitrate])
        else:
            cmd.extend(["-c:a", "copy"])

        if args.shortest:
            cmd.append("-shortest")
        if args.duration is not None:
            cmd.extend(["-t", str(args.duration)])

        cmd.extend(["-movflags", "+faststart", str(out_path)])

        print("$ " + " ".join(cmd), flush=True)
        if args.dry_run:
            return 0

        out_path.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(cmd, check=True)
    finally:
        list_path.unlink(missing_ok=True)

    size_mb = out_path.stat().st_size / (1024 * 1024)
    print(f"SUCCESS: Wrote {out_path} ({size_mb:.2f} MiB)")
    subprocess.run(
        [
            "ffprobe", "-v", "error",
            "-show_entries", "format=duration:stream=codec_name,width,height,r_frame_rate",
            "-of", "default=noprint_wrappers=1", str(out_path),
        ],
        check=False,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
