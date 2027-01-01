#!/usr/bin/env bash
set -euo pipefail

# Google Colab / headless Ubuntu 24.04 render script for Bloodshot scenes.
# Default scene: last_bell_trailer (60 s, 1920x1080 @ 60 fps, f0..f3600).
#
# Usage (inside a Colab cell with `!bash scripts/render_colab.sh` or shell):
#   bash scripts/render_colab.sh                        # verify + render full 30s 1080p60 mp4
#   bash scripts/render_colab.sh --stills-only          # verify + export keyframe stills only
#   bash scripts/render_colab.sh --nvenc                # use NVIDIA NVENC encoder if GPU present
#   bash scripts/render_colab.sh --scene <name>         # render another scene under scenes/
#   bash scripts/render_colab.sh --from f0 --to f300    # render a custom frame range
#   bash scripts/render_colab.sh --out renders/out.mp4  # custom output path

ROOT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
SCENE_NAME="last_bell_trailer"
FROM_FRAME="f0"
TO_FRAME="f3600"
OUT_PATH=""
STILLS_ONLY=0
USE_NVENC=0
SKIP_DEPS=0
NO_VERIFY=0

while [ $# -gt 0 ]; do
    case "$1" in
        --scene)       SCENE_NAME="$2"; shift 2 ;;
        --from)        FROM_FRAME="$2"; shift 2 ;;
        --to)          TO_FRAME="$2"; shift 2 ;;
        --out)         OUT_PATH="$2"; shift 2 ;;
        --stills-only) STILLS_ONLY=1; shift ;;
        --nvenc)       USE_NVENC=1; shift ;;
        --skip-deps)   SKIP_DEPS=1; shift ;;
        --no-verify)   NO_VERIFY=1; shift ;;
        -h|--help)
            sed -n '3,13p' "$0"
            exit 0
            ;;
        *)
            echo "error: unknown flag '$1'" >&2
            exit 1
            ;;
    esac
done

if [ -z "$OUT_PATH" ]; then
    OUT_PATH="$ROOT_DIR/renders/${SCENE_NAME}.mp4"
fi
case "$OUT_PATH" in
    /*) ;;
    *) OUT_PATH="$ROOT_DIR/$OUT_PATH" ;;
esac

echo "=== [1/6] Checking environment ==="
if command -v nvidia-smi >/dev/null 2>&1; then
    nvidia-smi --query-gpu=name,driver_version,memory.total --format=csv,noheader || true
else
    echo "No NVIDIA GPU detected (will use CPU / Mesa llvmpipe software rendering)."
fi

if [ "$SKIP_DEPS" -eq 0 ]; then
    echo "=== [2/6] Installing Linux headless dependencies & wgpu-native v29.0.1.1 ==="
    if command -v apt-get >/dev/null 2>&1; then
        APT_PREFIX=""
        if [ "$(id -u)" -ne 0 ] && command -v sudo >/dev/null 2>&1; then
            APT_PREFIX="sudo"
        fi
        $APT_PREFIX apt-get update -qq
        $APT_PREFIX apt-get install -y -qq --no-install-recommends \
            clang-19 glslc util-linux ffmpeg unzip curl git vulkan-tools \
            libavcodec-dev libavformat-dev libavutil-dev \
            libswscale-dev libswresample-dev libavfilter-dev \
            libwayland-dev libxcb1-dev libxkbcommon-dev \
            libfontconfig1-dev libharfbuzz-dev libfreetype-dev \
            libfribidi-dev libicu-dev libglu1-mesa-dev \
            libcairo2-dev libpng-dev libexif-dev zlib1g-dev \
            fonts-noto-core fonts-dejavu-core fonts-liberation \
            libvulkan1 mesa-vulkan-drivers
    else
        echo "warning: apt-get not found; assuming system dependencies are installed." >&2
    fi

    WGPU_DIR="${WGPU_HOME:-$HOME/.local/opt/wgpu-29}"
    if [ ! -f "$WGPU_DIR/include/webgpu/webgpu.h" ]; then
        mkdir -p "$WGPU_DIR"
        ZIP_TMP="/tmp/wgpu-linux-x86_64-release.zip"
        curl -fsSL \
            "https://github.com/gfx-rs/wgpu-native/releases/download/v29.0.1.1/wgpu-linux-x86_64-release.zip" \
            -o "$ZIP_TMP"
        unzip -q -o "$ZIP_TMP" -d "$WGPU_DIR"
        rm -f "$ZIP_TMP"
    fi
    export WGPU_HOME="$WGPU_DIR"
fi

export BLOOD_CC="${BLOOD_CC:-clang-19}"
export BLOODSHOT_TRACE="${BLOODSHOT_TRACE:-auto}"
export BLOODSHOT_GPU_INFO="${BLOODSHOT_GPU_INFO:-1}"

if command -v vulkaninfo >/dev/null 2>&1; then
    echo "--- vulkaninfo --summary (first 25 lines) ---"
    vulkaninfo --summary 2>&1 | head -n 25 || true
fi

echo "=== [3/6] Initializing Bloodshot submodule & pinned Blood 0.0.23 toolchain ==="
if [ ! -f "$ROOT_DIR/external/bloodshot/scripts/bloodshot" ]; then
    git -C "$ROOT_DIR" submodule update --init --depth 1 external/bloodshot
fi
"$ROOT_DIR/scripts/scene.sh" setup

if [ "$NO_VERIFY" -eq 0 ]; then
    echo "=== [4/6] Verifying scene '$SCENE_NAME' on CPU ==="
    "$ROOT_DIR/scripts/scene.sh" verify "$SCENE_NAME" || echo "WARNING: verify reported findings; continuing to render anyway."
else
    echo "=== [4/6] Skipping CPU verify (--no-verify) ==="
fi

mkdir -p "$ROOT_DIR/renders/$SCENE_NAME"
echo "=== [5/6] Exporting keyframe stills for visual check ==="
"$ROOT_DIR/scripts/scene.sh" stills "$SCENE_NAME" --at f0,f180,f420,f720,f1000,f1500,f2000,f2400,f2800,f3100,f3400

if [ "$STILLS_ONLY" -eq 1 ]; then
    echo "DONE (stills only). Inspect PNGs under: $ROOT_DIR/renders/$SCENE_NAME/"
    exit 0
fi

echo "=== [6/6] Rendering '$SCENE_NAME' (${FROM_FRAME}..${TO_FRAME}) -> $OUT_PATH ==="
mkdir -p "$(dirname -- "$OUT_PATH")"
EXTRA_ARGS=(--from "$FROM_FRAME" --to "$TO_FRAME")
if [ "$USE_NVENC" -eq 1 ]; then
    EXTRA_ARGS+=(--backend nvenc)
fi
if [ "$NO_VERIFY" -eq 1 ]; then
    EXTRA_ARGS+=(--no-verify)
fi

"$ROOT_DIR/scripts/scene.sh" render "$SCENE_NAME" "$OUT_PATH" "${EXTRA_ARGS[@]}"

if [ ! -s "$OUT_PATH" ]; then
    echo "error: output video missing or empty at $OUT_PATH" >&2
    exit 1
fi

echo "=== Running Bloodshot QA & ffprobe ==="
"$ROOT_DIR/scripts/scene.sh" qa "$OUT_PATH" || true
ffprobe -v error \
    -show_entries format=duration,size:stream=codec_name,width,height,r_frame_rate,sample_rate \
    -of default=noprint_wrappers=1 \
    "$OUT_PATH" || true

echo "SUCCESS: Rendered $OUT_PATH"
