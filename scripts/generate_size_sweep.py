#!/usr/bin/env python3
"""
Generate size-sweep cases for Oblate 0.60 (1 : 1 : 0.60) in the 1 x 1 x 0.2 m cavity.
"""

from __future__ import annotations

import shutil
from pathlib import Path

import generate_candidates as gc


TEMPLATE_DIR = Path(r"D:\InsulationGranules\DEM_SIM\SimStep_P2")
OUT_DIR = Path(r"D:\InsulationGranules\DEM_SIM_CANDIDATES")

# Reference: cand_oblate_060_45k had world_scale_factor=0.46845, N=45000 -> d_eq=12.90 mm
BASE_SCALE = 0.46845
BASE_N = 45000

SWEEP = [
    ("size_060_s075", 0.75, 60000),  # ~9.7 mm eqD
    ("size_060_s140", 1.40, 16400),  # ~18.1 mm eqD
    ("size_060_s200", 2.00, 5625),   # ~25.8 mm eqD
    ("size_060_s280", 2.80, 2050),   # ~36.1 mm eqD
    ("size_060_s400", 4.00, 900),    # ~51.6 mm eqD
    ("size_060_s550", 5.50, 500),    # ~71.0 mm eqD
]


def main() -> int:
    verts, faces = gc.make_uv_superellipsoid(1.0, 1.0, 0.60, p=2.0, nu=8, nv=4)
    verts, faces, area, vol = gc.fix_orientation_and_normalize(verts, faces, 0.002)
    d_stl = float(2.0 * (verts ** 2).sum(axis=1) ** 0.5).max() if False else float(2.0 * (__import__("numpy").linalg.norm(verts, axis=1).max()))

    for name, mult, n_part in SWEEP:
        max_diam = d_stl * BASE_SCALE * mult
        min_diam = max_diam * 0.75

        case_dir = OUT_DIR / name
        if case_dir.exists():
            shutil.rmtree(case_dir)
        shutil.copytree(TEMPLATE_DIR / "Projects", case_dir / "Projects")
        shutil.copy2(TEMPLATE_DIR / "Simulation.KSim", case_dir / "Simulation.KSim")
        (case_dir / "Results").mkdir(exist_ok=True)

        stl_path = case_dir / "Projects" / "Box" / "ParticleObjects" / "Geometry" / "SimStep.stl"
        gc.write_binary_stl(stl_path, verts, faces)

        world_path = case_dir / "Projects" / "Box" / "World" / "SimStep.World"
        gc.update_world_file(world_path, min_diam, max_diam, n_part, 2.50)

        print(f"[OK] {name:16s} mult={mult:.2f} N={n_part:5d} MinD={min_diam*1000:.2f}mm MaxD={max_diam*1000:.2f}mm")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
