# Blood_animation_project — Agent Guide

This repository hosts `.blood` animation scenes built on [Blood](external/blood/) and [Bloodshot](external/bloodshot/).

## Required Reading First

Before writing or modifying `.blood` scenes, consult the upstream agent docs:

- Bloodshot skill: [external/bloodshot/skills/bloodshot/SKILL.md](external/bloodshot/skills/bloodshot/SKILL.md)
- Bloodshot repo rules: [external/bloodshot/AGENTS.md](external/bloodshot/AGENTS.md)
- Bloodshot setup guide: [external/bloodshot/docs/setup.md](external/bloodshot/docs/setup.md)
- Blood language skill: [external/blood/skills/blood/SKILL.md](external/blood/skills/blood/SKILL.md)
- Blood repo rules: [external/blood/AGENTS.md](external/blood/AGENTS.md)

## Important Version Note

- `external/bloodshot` pins **Blood `0.0.23`** in `external/bloodshot/scripts/BLOOD_SHA`.
- `external/blood` at `dev` HEAD is newer (**`v0.0.28`** snapshot in its `SKILL.md`).
- When writing scenes for Bloodshot `0.1.x`, use Blood `0.0.23` conventions and run `./external/bloodshot/scripts/bloodshot setup` (it downloads the pinned `0.0.23` compiler and matching `pkg/` snapshot into `external/bloodshot/.toolchain/` and `external/bloodshot/pkg/`).

## Scene Workflow

1. Author scenes under `scenes/<name>.blood` (or `scenes/<name>/main.blood` with sibling `*.blood` helpers), using `namespace bloodshot.<name>`.
2. Keep every frame pure (`t_ns -> Frame`): no wall clock, no unseeded randomness, no cross-frame state inside `draw`.
3. Put picture and sound cues on one `BeatGrid`; declare hard cuts in `Scene.cuts`. Never use `Smoothstep`/`smoother` on position, scale, or camera glides.
4. Keep silence silent by default (no unrequested room-tone/hiss). Master once.
5. Verify before rendering:
   - `./scripts/scene.sh verify <name>` (CPU verifier — aim for `CLEAN`)
   - `./scripts/scene.sh stills <name> --at f0,f30,f60` (inspect stills before a 60 fps cut)
   - `./scripts/scene.sh render <name> renders/<name>.mp4`
   - `./scripts/scene.sh qa renders/<name>.mp4`
6. Check `external/bloodshot/scripts/bloodshot catalog "<query>" --json` before hand-rolling helpers.
7. Keep all project tooling in Blood or minimal POSIX/bash glue — no Python scripts.
