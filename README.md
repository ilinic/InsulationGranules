# InsulationGranules — Cloud DEM Packing Pipeline

Open-source orchestration, geometry generation, and VTU packing-fraction analysis scripts for GPU Discrete Element Method (BlazeDEM) simulations of hollow plastic insulation granules in a `1.0 × 1.0 × 0.2 m` wall cavity.

> **Note:** Proprietary solver binaries (`BlazeDEM`, `GenGUI`) and cloud credentials (`*.env`, `make_docker.sh`) are intentionally excluded from this public repository.

## Key Findings (See [preprint.md](preprint.md))

- **Winning granule shape:** Oblate ellipsoid (`1 : 1 : 0.60`) achieved $\phi_{\text{plateau}} = 0.6327$ ($\phi_{\text{max}} = 0.6389$) at 45,000 particles, outperforming spheres ($0.6283$) and sharp-edged Platonic solids (tetrahedron: $0.5479$ under $\mu = 0.5$ gravitational pouring).
- **Optimal size range for 200 mm wall cavity:** $d_{\text{eq}} \approx 20\text{–}26\text{ mm}$ ($\sim 8\text{–}10$ granules across the $200\text{ mm}$ thickness) keeps packing density at $\sim 0.61$ while halving polymer shell usage compared to $12.9\text{ mm}$ granules.

## Repository Contents

- `dockerfile` — CUDA 12.1 + `faketime` + `awscli` + `python3-numpy` container definition
- `bin/cloud_run_many.sh`, `bin/cloud_run_one.sh` — RunPod multi-case runner with early-stop settling watchdog and lightweight R2 upload
- `bin/compute_packing.py` — Pure Python + NumPy VTU parser and cumulative $\phi(Y)$ analyzer
- `scripts/generate_candidates.py`, `scripts/generate_size_sweep.py` — Watertight convex STL candidate & size-sweep generators
- `scripts/r2_tool.py`, `scripts/runpod_tool.py` — Cloudflare R2 and RunPod GraphQL CLI helpers (read credentials from external `.env` files)
- `models/optimal_oblate_060_smooth.stl` — Smooth 3D STL of the winning `1:1:0.60` oblate ellipsoid
- `results/packing_results.csv` — Summary metrics for all completed simulations
