#!/bin/sh
set -eu

# Helper to sync scenes/<name>.blood (or scenes/<name>/main.blood) into
# external/bloodshot/src/examples/flagship/ and invoke Bloodshot's CLI.
# In Bloodshot 0.1.x, films must live inside the Bloodshot checkout so
# workspace.blood's local pkg/* dependencies resolve cleanly.

ROOT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
BLOODSHOT_DIR="$ROOT_DIR/external/bloodshot"
BLOODSHOT_CLI="$BLOODSHOT_DIR/scripts/bloodshot"
SCENES_DIR="$ROOT_DIR/scenes"
DEST_DIR="$BLOODSHOT_DIR/src/examples/flagship"

# Bloodshot's Linux C host uses C23 #embed, which requires Clang 19+.
if [ -z "${BLOOD_CC:-}" ]; then
    if command -v clang-19 >/dev/null 2>&1; then
        BLOOD_CC=clang-19
        export BLOOD_CC
    elif command -v clang-20 >/dev/null 2>&1; then
        BLOOD_CC=clang-20
        export BLOOD_CC
    fi
fi

usage() {
    cat <<'EOF'
Usage:
  ./scripts/scene.sh setup
  ./scripts/scene.sh sync <scene_name>
  ./scripts/scene.sh verify <scene_name> [args...]
  ./scripts/scene.sh stills <scene_name> --at f0,f30,... [args...]
  ./scripts/scene.sh beats <scene_name> [args...]
  ./scripts/scene.sh strip <scene_name> [args...]
  ./scripts/scene.sh render <scene_name> [output.mp4] [args...]
  ./scripts/scene.sh qa [args...]
  ./scripts/scene.sh bloodshot <command> [args...]
EOF
}

sync_scene() {
    name=$1
    if [ -f "$SCENES_DIR/$name.blood" ]; then
        mkdir -p "$DEST_DIR"
        cp -f "$SCENES_DIR/$name.blood" "$DEST_DIR/$name.blood"
    elif [ -d "$SCENES_DIR/$name" ] && [ -f "$SCENES_DIR/$name/main.blood" ]; then
        mkdir -p "$DEST_DIR/$name"
        rm -rf "$DEST_DIR/$name"
        cp -R "$SCENES_DIR/$name" "$DEST_DIR/$name"
    else
        echo "error: scene '$name' not found in $SCENES_DIR" >&2
        exit 1
    fi
}

if [ $# -lt 1 ]; then
    usage
    exit 1
fi

cmd=$1
shift

case "$cmd" in
    setup)
        exec "$BLOODSHOT_CLI" setup "$@"
        ;;
    sync)
        [ $# -ge 1 ] || { usage; exit 1; }
        sync_scene "$1"
        echo "synced '$1' -> external/bloodshot/src/examples/flagship/"
        ;;
    verify|beats|strip)
        [ $# -ge 1 ] || { usage; exit 1; }
        name=$1
        shift
        sync_scene "$name"
        exec "$BLOODSHOT_CLI" "$cmd" "$name" "$@"
        ;;
    stills)
        [ $# -ge 1 ] || { usage; exit 1; }
        name=$1
        shift
        sync_scene "$name"
        mkdir -p "$ROOT_DIR/renders/$name"
        "$BLOODSHOT_CLI" build "$name"
        exec "$BLOODSHOT_DIR/target/$name" --stills "$ROOT_DIR/renders/$name" "$@"
        ;;
    render)
        [ $# -ge 1 ] || { usage; exit 1; }
        name=$1
        shift
        sync_scene "$name"
        if [ $# -ge 1 ]; then
            out=$1
            shift
        else
            mkdir -p "$ROOT_DIR/renders"
            out="$ROOT_DIR/renders/$name.mp4"
        fi
        case "$out" in
            /*) ;;
            *) out="$ROOT_DIR/$out" ;;
        esac
        exec "$BLOODSHOT_CLI" render "$name" "$out" "$@"
        ;;
    qa)
        exec "$BLOODSHOT_CLI" qa "$@"
        ;;
    bloodshot)
        exec "$BLOODSHOT_CLI" "$@"
        ;;
    -h|--help|help)
        usage
        ;;
    *)
        echo "error: unknown command '$cmd'" >&2
        usage
        exit 1
        ;;
esac
