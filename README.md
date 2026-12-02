# InsulationGranules — GPU DEM Shape & Size Optimization

**Portfolio & Research Project** | **DOI:** [10.5281/zenodo.24744272](https://doi.org/10.5281/zenodo.24744272) | **Preprint:** [preprint.pdf](preprint.pdf) | **3D Model:** [optimal_oblate_060_19mm.stl](models/optimal_oblate_060_19mm.stl) | **Agent Guide:** [AGENTS.md](AGENTS.md)

This project investigates the optimal geometry and size of **hollow plastic granules made from recycled plastic**, poured into a `200 mm` building wall cavity (`1.0 × 1.0125 × 0.2 m`) to maximize loose-fill packing density ($\phi$) while minimizing polymer shell consumption ($S/V$) and pore-scale air convection.

Simulations were performed using the GPU-accelerated Discrete Element Method solver **BlazeDEM** (developed by **Dr. Nicolin Govender**, [blazecomputing.co.uk](https://blazecomputing.co.uk/)).

---

## Key Results

1. **Why Oblate Ellipsoids Beat Tetrahedra & Spheres:**
   - Under realistic gravitational pouring with plastic friction ($\mu = 0.5$, $\text{COR} = 0.5$), sharp-edged **regular tetrahedra** jammed upon contact and formed loose arches ($\phi_{\text{plateau}} = 0.5479$).
   - **Oblate ellipsoids (`1 : 1 : 0.60`)** achieved the highest random-pour packing density (**$\phi_{\text{plateau}} = 0.6327$**, **$\phi_{\text{max}} = 0.6389$** at 45,000 particles), outperforming the 56,389-sphere benchmark ($\phi_{\text{plateau}} = 0.6283$) while also lowering surface-to-volume ratio ($653.6\text{ m}^{-1}$ vs. $776.4\text{ m}^{-1}$).
2. **Optimal Size for a 200 mm Wall Cavity:**
   - A size sweep ($d_{\text{eq}} \approx 12.9\text{–}69.4\text{ mm}$) shows that wall effects sharply degrade packing below $5\text{–}6$ granules across the $200\text{ mm}$ cavity ($\phi_{\text{plateau}} = 0.5102$ at $69.4\text{ mm}$).
   - **Selected Final Candidate:** **`Oblate 1 : 1 : 0.60`** at **$d_{\text{eq}} = 19.00\text{ mm}$** ($D_{xy} = 22.58\text{ mm}$, $H_z = 13.55\text{ mm}$, $S/V = 332.0\text{ m}^{-1}$, $W/d_{\text{eq}} = 10.5$), cutting polymer usage by ~49% compared to $12.9\text{ mm}$ granules while keeping interstitial pores small enough to suppress natural convection.

---

## Cloud & Post-Processing Pipeline

- **Containerized GPU Execution (`dockerfile`, `bin/cloud_run_one.sh`):** Automated RunPod execution with CRLF normalization, a live settling watchdog (`EARLY_STOP=1` when `AvgVel <= 0.001 m/s`) that cuts GPU runtime by ~60%, and crash-resilient result recovery.
- **In-Container VTU Analysis (`bin/compute_packing.py`):** Pure Python + NumPy parser for compressed VTK `.vtu` outputs (`< 0.5 s` per 45k-particle snapshot, zero ParaView/VTK dependency), uploading compact `summary.json` and `profile.csv` files to Cloudflare R2 instead of multi-gigabyte raw dumps.
- **Automation & Geometry (`scripts/`):** Watertight STL candidate and size-sweep generators (`generate_candidates.py`, `generate_size_sweep.py`) plus Cloudflare R2 and RunPod GraphQL orchestration (`r2_tool.py`, `runpod_tool.py`).

> **Note:** Proprietary `BlazeDEM` solver binaries and cloud credentials (`*.env`) are excluded from this public repository.
