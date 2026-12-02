# AGENTS.md — Instructions for AI Agents

This repository contains the open-source orchestration, geometry generation, VTU post-processing, and experimental results for **GPU-accelerated DEM packing optimization of hollow plastic insulation granules**.

## 1. Project Context & Key Results
- **Domain:** Loose-fill hollow plastic insulation granules poured under gravity into a `1.0 × 1.0125 × 0.2 m` building wall cavity (`Plastic.MAT`: `Density=1500`, `YoungModulus=1E8`, `COR=0.5`, `Fric=0.5`, `RRes=0.005`).
- **Solver:** BlazeDEM GPU (`ConvexPoly` mode, developed by Dr. Nicolin Govender, https://blazecomputing.co.uk/).
- **Winning Geometry:** Oblate ellipsoid (`1 : 1 : 0.60`), achieving `phi_plateau = 0.6327` (`phi_max = 0.6389`) at 45,000 particles (`S/V = 653.6 m⁻¹`), outperforming spheres (`0.6283`) and Platonic solids (regular tetrahedron: `0.5479` due to edge/vertex jamming under `Fric=0.5`).
- **Recommended Practical Size (200 mm cavity):** `d_eq = 19.00 mm` (`D_xy = 22.58 mm`, `H_z = 13.55 mm`, `S/V = 332.0 m⁻¹`, `W/d_eq = 10.5`), balancing high packing density (`~0.62`), ~49% lower polymer usage vs. `12.9 mm` granules, and small interstitial pores to suppress natural convection.
- **Full Report & Data:** See [preprint.pdf](preprint.pdf), [preprint.md](preprint.md), [results/packing_results.csv](results/packing_results.csv), and [models/optimal_oblate_060_19mm.stl](models/optimal_oblate_060_19mm.stl).

## 2. Repository Structure
- `dockerfile` — CUDA 12.1 runtime + `awscli` + `python3-numpy` container image.
- `bin/cloud_run_many.sh` — Sequential multi-case RunPod entrypoint (`SIM_STEP_CLOUD_PROJECT_FOLDERS` comma-separated).
- `bin/cloud_run_one.sh` — Single-case runner with CRLF->LF normalization, background settling watchdog (`EARLY_STOP=1`, `MIN_SIM_TIME=0.60`, `VEL_STOP_THRESHOLD=0.001`), in-container packing calculation, and lightweight R2 upload (`_summaries/<case>.json` + last `.vtu`).
- `bin/compute_packing.py` — Pure Python + NumPy parser for BlazeDEM zlib-compressed base64 `.vtu` files; computes `phi_plateau`, `phi_max`, `phi_final`, `S/V`, `d_eq`, and `profile.csv` in `< 0.5 s` without VTK/ParaView.
- `scripts/generate_candidates.py` — Generates watertight binary STL meshes normalized to target surface area and creates BlazeDEM case folders.
- `scripts/generate_size_sweep.py` — Generates particle-size sweep cases for `Oblate 1:1:0.60`.
- `scripts/r2_tool.py` & `scripts/runpod_tool.py` — CLI helpers for Cloudflare R2 and RunPod GraphQL API.

## 3. Critical Constraints & Gotchas for Agents
1. **Never commit proprietary solver binaries or secrets:** `BlazeDEM` / `GenGUI` binaries (`bin/Solver/`) and credential files (`*.env`, `make_docker.sh`) must remain excluded (`.gitignore`).
2. **BlazeDEM STL face-count limit:** Smooth UV meshes with `48` triangles (`nu=8, nv=4`) run reliably. High-triangle meshes (e.g., `320` triangles) cause a segmentation fault on load, and UV-projected superellipsoids with `p > 2` fail in the `ConvexPoly` reader.
3. **BlazeDEM diameter scaling:** BlazeDEM scales `SimStep.stl` to `[MinDiameter, MaxDiameter]` from `SimStep.World` (polydisperse `75%–100%` in this setup). Always verify actual simulated `Volume(m3)` and `SArea(m2)` from the output `.vtu` via `compute_packing.py` rather than assuming raw STL scale.
4. **Budget & Pod cleanup:** Always verify `Active Pods: 0` via `runpod_tool.py status` after cloud runs and terminate stalled pods promptly.
