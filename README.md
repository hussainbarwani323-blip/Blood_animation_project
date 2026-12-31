# Blood_animation_project

Code-first 2D/3D animation scenes written in **Blood** and rendered with **Bloodshot**.

## Layout

- `external/blood/` — git submodule of [`anomalyco/blood`](https://github.com/anomalyco/blood) (default branch `dev`)
- `external/bloodshot/` — git submodule of [`anomalyco/bloodshot`](https://github.com/anomalyco/bloodshot) (default branch `dev`, pins Blood `0.0.23` in `scripts/BLOOD_SHA`)
- `scenes/` — `.blood` scene/film source files (starts with [scenes/starter_scene.blood](scenes/starter_scene.blood))
- `assets/` — fonts, HDRIs, textures, audio stems, and glTF/GLB models
- `renders/` — gitignored output directory for stills, strips, and `.mp4` renders
- `scripts/scene.sh` — helper that links a scene from `scenes/` into `external/bloodshot/src/examples/flagship/` and delegates to Bloodshot's CLI

> **Version note:** `external/bloodshot` pins Blood `0.0.23` (`scripts/BLOOD_SHA`), while `external/blood` `dev` HEAD is at the `v0.0.28` snapshot. Use `./scripts/scene.sh setup` so Bloodshot installs its matching pinned `0.0.23` toolchain and read-only `pkg/` snapshot.

## Cloning with Submodules

```sh
git clone --recurse-submodules https://github.com/hussainbarwani323-blip/Blood_animation_project.git
# Or inside an existing clone:
git submodule update --init --recursive --depth 1
```

## Prerequisites (Linux Headless)

See [external/bloodshot/docs/setup.md](external/bloodshot/docs/setup.md#linux-headless) for full details. On Ubuntu/Debian you will need:

- Clang 19+ (with C23 `#embed`), `glslc`, `util-linux`
- FFmpeg (6.1.1+ verified on Ubuntu 24.04; 8.1+ for ProRes/transparent WebM alpha metadata) + matching dev headers
- `libwayland-dev`, `libxcb1-dev`, `libxkbcommon-dev` (required even for headless CPU renders)
- Fontconfig, HarfBuzz, FreeType, FriBidi, ICU headers, GLU, cairo, `libpng`, `libexif`, `zlib`
- Fonts: Noto Sans, DejaVu Sans, Liberation Sans
- `wgpu-native` v29.0.1.1 unpacked to `~/.local/opt/wgpu-29` (or set `WGPU_HOME`)

## Quick Start

```sh
# 1. Install pinned Blood 0.0.23 toolchain and Bloodshot pkg/ snapshot
./scripts/scene.sh setup

# 2. Verify a scene on CPU (aim for CLEAN)
./scripts/scene.sh verify starter_scene

# 3. Render stills or a full cut
./scripts/scene.sh stills starter_scene --at f0,f30,f60
./scripts/scene.sh render starter_scene renders/starter_scene.mp4

# 4. Run QA checks on the rendered video
./scripts/scene.sh qa renders/starter_scene.mp4
```

You can also run any Bloodshot command directly from `external/bloodshot/`:

```sh
./external/bloodshot/scripts/bloodshot list --names
./external/bloodshot/scripts/bloodshot catalog "Scene3D" --limit 5 --json
```