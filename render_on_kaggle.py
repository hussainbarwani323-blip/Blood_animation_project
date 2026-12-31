#!/usr/bin/env python3
"""Headless Kaggle GPU render launcher for Bloodshot .blood scenes.

Updates kaggle_runner/runner.ipynb and kaggle_runner/kernel-metadata.json with
the chosen scene and frame range, pushes the kernel with `kaggle kernels push`,
polls `kaggle kernels status`, and downloads the rendered .mp4 into output/.
"""

import argparse
import base64
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent
SCENES_DIR = ROOT_DIR / "scenes"
OUTPUT_DIR = ROOT_DIR / "output"
RUNNER_DIR = ROOT_DIR / "kaggle_runner"
NOTEBOOK_PATH = RUNNER_DIR / "runner.ipynb"
METADATA_PATH = RUNNER_DIR / "kernel-metadata.json"

CONFIG_START = "# === RENDER_CONFIG_START ==="
CONFIG_END = "# === RENDER_CONFIG_END ==="


def resolve_kaggle_username(cli_username: str | None) -> str | None:
    if cli_username:
        return cli_username.strip()
    env_user = os.environ.get("KAGGLE_USERNAME", "").strip()
    if env_user:
        return env_user
    kaggle_json = Path.home() / ".kaggle" / "kaggle.json"
    if kaggle_json.exists():
        try:
            data = json.loads(kaggle_json.read_text(encoding="utf-8"))
            user = str(data.get("username", "")).strip()
            if user:
                return user
        except (OSError, json.JSONDecodeError):
            pass
    return None


def resolve_scene(scene_arg: str) -> tuple[str, Path]:
    candidate = Path(scene_arg)
    if candidate.is_file():
        return candidate.stem, candidate.resolve()
    by_name = SCENES_DIR / (scene_arg if scene_arg.endswith(".blood") else f"{scene_arg}.blood")
    if by_name.is_file():
        return by_name.stem, by_name.resolve()
    raise FileNotFoundError(
        f"Scene '{scene_arg}' not found (checked '{candidate}' and '{by_name}')."
    )


def update_metadata(username: str, slug: str, title: str | None = None) -> str:
    meta = json.loads(METADATA_PATH.read_text(encoding="utf-8"))
    kernel_id = f"{username}/{slug}"
    meta["id"] = kernel_id
    if title:
        meta["title"] = title
    meta["enable_gpu"] = True
    meta["enable_internet"] = True
    meta["code_file"] = "runner.ipynb"
    METADATA_PATH.write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    return kernel_id


def update_notebook(
    scene_name: str,
    scene_path: Path,
    start_frame: int,
    end_frame: int,
    fps: int,
    output_filename: str,
    trace: str,
    use_nvenc: bool,
    extra_args: list[str],
    clone_blood_repo: bool,
) -> None:
    nb = json.loads(NOTEBOOK_PATH.read_text(encoding="utf-8"))
    scene_b64 = base64.b64encode(scene_path.read_bytes()).decode("ascii")

    config_lines = [
        f"{CONFIG_START}\n",
        f"SCENE_NAME = {json.dumps(scene_name)}\n",
        f"SCENE_SOURCE_B64 = {json.dumps(scene_b64)}\n",
        f"START_FRAME = {start_frame}\n",
        f"END_FRAME = {end_frame}\n",
        f"FPS = {fps}\n",
        f"OUTPUT_FILENAME = {json.dumps(output_filename)}\n",
        f"BLOODSHOT_TRACE = {json.dumps(trace)}\n",
        f"USE_NVENC = {use_nvenc!r}\n",
        f"EXTRA_RENDER_ARGS = {json.dumps(extra_args)}\n",
        f"CLONE_BLOOD_REPO = {clone_blood_repo!r}\n",
        f"{CONFIG_END}\n",
    ]

    updated = False
    for cell in nb.get("cells", []):
        if cell.get("cell_type") != "code":
            continue
        source = cell.get("source", [])
        text = "".join(source)
        if CONFIG_START in text and CONFIG_END in text:
            start_idx = next(i for i, line in enumerate(source) if CONFIG_START in line)
            end_idx = next(i for i, line in enumerate(source) if CONFIG_END in line)
            cell["source"] = source[:start_idx] + config_lines + source[end_idx + 1 :]
            updated = True
            break

    if not updated:
        raise RuntimeError(
            f"Could not find {CONFIG_START} .. {CONFIG_END} markers in {NOTEBOOK_PATH}"
        )

    NOTEBOOK_PATH.write_text(json.dumps(nb, indent=1) + "\n", encoding="utf-8")


def run_kaggle(args: list[str], capture: bool = False) -> subprocess.CompletedProcess[str]:
    kaggle_bin = shutil.which("kaggle")
    if not kaggle_bin:
        local_kaggle = Path.home() / ".local" / "bin" / "kaggle"
        kaggle_bin = str(local_kaggle) if local_kaggle.is_file() else "kaggle"
    cmd = [kaggle_bin, *args]
    print("$ " + " ".join(cmd), flush=True)
    return subprocess.run(cmd, check=True, text=True, capture_output=capture)


def parse_status(status_output: str) -> str:
    lowered = status_output.lower()
    if "complete" in lowered:
        return "complete"
    if "error" in lowered or "failed" in lowered:
        return "error"
    if "cancel" in lowered:
        return "cancelled"
    if "running" in lowered:
        return "running"
    if "queued" in lowered:
        return "queued"
    return "unknown"


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Push a .blood scene to Kaggle's free GPU and download the rendered .mp4."
    )
    parser.add_argument(
        "--scene", "-s", required=True, help="Scene name in scenes/ (e.g. starter_scene) or .blood path"
    )
    parser.add_argument("--from-frame", type=int, default=0, help="Start frame (inclusive, default: 0)")
    parser.add_argument("--to-frame", type=int, default=None, help="End frame (exclusive)")
    parser.add_argument(
        "--duration", type=float, default=20.0,
        help="Chunk duration in seconds if --to-frame is omitted (default: 20.0)"
    )
    parser.add_argument("--fps", type=int, default=60, help="Frames per second (default: 60)")
    parser.add_argument("--out-name", default=None, help="Output filename saved in /kaggle/working/")
    parser.add_argument(
        "--trace", choices=("auto", "vulkan", "wgpu", "cpu"), default="auto",
        help="Bloodshot path tracer backend (default: auto)"
    )
    parser.add_argument("--nvenc", action="store_true", help="Pass --backend nvenc to bloodshot render")
    parser.add_argument("--skip-blood-clone", action="store_true", help="Skip cloning anomalyco/blood repo")
    parser.add_argument("--username", default=None, help="Kaggle username (defaults to KAGGLE_USERNAME)")
    parser.add_argument("--slug", default="bloodshot-gpu-runner", help="Kaggle kernel slug")
    parser.add_argument("--poll-interval", type=int, default=20, help="Seconds between status checks")
    parser.add_argument("--no-wait", action="store_true", help="Push kernel and exit without polling")
    parser.add_argument("--dry-run", action="store_true", help="Update runner.ipynb & metadata only")
    parser.add_argument("--extra-arg", action="append", default=[], help="Extra flag for bloodshot render")
    args = parser.parse_args()

    scene_name, scene_path = resolve_scene(args.scene)
    if not re.match(r"^[a-zA-Z0-9_]+$", scene_name):
        print(f"error: scene name '{scene_name}' should only contain letters, digits, or _", file=sys.stderr)
        return 1

    start_frame = args.from_frame
    end_frame = args.to_frame if args.to_frame is not None else start_frame + int(round(args.duration * args.fps))
    if end_frame <= start_frame:
        print(f"error: end frame ({end_frame}) must be greater than start frame ({start_frame})", file=sys.stderr)
        return 1

    output_filename = args.out_name or f"{scene_name}_f{start_frame}_f{end_frame}.mp4"
    username = resolve_kaggle_username(args.username)

    update_notebook(
        scene_name=scene_name,
        scene_path=scene_path,
        start_frame=start_frame,
        end_frame=end_frame,
        fps=args.fps,
        output_filename=output_filename,
        trace=args.trace,
        use_nvenc=args.nvenc,
        extra_args=args.extra_arg,
        clone_blood_repo=not args.skip_blood_clone,
    )
    print(f"Updated {NOTEBOOK_PATH} for {scene_name} (f{start_frame}..f{end_frame} -> {output_filename})")

    if username:
        kernel_id = update_metadata(username, args.slug)
        print(f"Updated {METADATA_PATH} with kernel id: {kernel_id}")
    elif args.dry_run:
        kernel_id = json.loads(METADATA_PATH.read_text(encoding="utf-8")).get("id", "")
        print(f"Dry run complete (no KAGGLE_USERNAME set; keeping id '{kernel_id}').")
        return 0
    else:
        print(
            "error: Kaggle username not found. Set KAGGLE_USERNAME or ~/.kaggle/kaggle.json.",
            file=sys.stderr,
        )
        return 1

    if args.dry_run:
        print("Dry run complete; skipping kaggle kernels push.")
        return 0

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    run_kaggle(["kernels", "push", "-p", str(RUNNER_DIR)])

    if args.no_wait:
        print(f"Kernel pushed. Check status with: kaggle kernels status {kernel_id}")
        return 0

    print(f"Polling status for {kernel_id} every {args.poll_interval}s...", flush=True)
    while True:
        res = run_kaggle(["kernels", "status", kernel_id], capture=True)
        out = (res.stdout + "\n" + res.stderr).strip()
        print(out, flush=True)
        state = parse_status(out)
        if state == "complete":
            break
        if state in ("error", "cancelled"):
            print(f"error: Kaggle kernel ended with state '{state}'.", file=sys.stderr)
            try:
                run_kaggle(["kernels", "output", kernel_id, "-p", str(OUTPUT_DIR)])
                for log_file in sorted(OUTPUT_DIR.glob("*.log")):
                    print(f"=== {log_file.name} (tail) ===", flush=True)
                    lines = log_file.read_text(encoding="utf-8", errors="replace").splitlines()
                    print("\n".join(lines[-220:]), flush=True)
            except Exception as exc:
                print(f"warning: could not fetch kernel log: {exc}", file=sys.stderr)
            return 1
        time.sleep(args.poll_interval)

    run_kaggle(["kernels", "output", kernel_id, "-p", str(OUTPUT_DIR)])
    downloaded = OUTPUT_DIR / output_filename
    if downloaded.exists():
        size_mb = downloaded.stat().st_size / (1024 * 1024)
        print(f"SUCCESS: Downloaded {downloaded} ({size_mb:.2f} MiB)")
    else:
        print(f"Downloaded outputs into {OUTPUT_DIR} (expected {output_filename}).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
