#!/usr/bin/env python3
"""
Generate watertight convex STL candidates normalized to target surface area
and package them as ready-to-run BlazeDEM case folders.
"""

from __future__ import annotations

import argparse
import csv
import math
import shutil
import struct
from pathlib import Path

import numpy as np


# ---------------------------------------------------------------------------
# Mesh helpers (pure NumPy, no external CAD/VTK dependencies)
# ---------------------------------------------------------------------------

def mesh_area_and_signed_volume(verts: np.ndarray, faces: np.ndarray) -> tuple[float, float]:
    v0 = verts[faces[:, 0]]
    v1 = verts[faces[:, 1]]
    v2 = verts[faces[:, 2]]
    cross = np.cross(v1 - v0, v2 - v0)
    area = 0.5 * float(np.linalg.norm(cross, axis=1).sum())
    vol = float((np.sum(v0 * cross, axis=1)).sum() / 6.0)
    return area, vol


def fix_orientation_and_normalize(
    verts: np.ndarray, faces: np.ndarray, target_surface: float
) -> tuple[np.ndarray, np.ndarray, float, float]:
    # Center at vertex mean (or centroid)
    verts = verts.astype(np.float64) - verts.mean(axis=0)
    area, vol = mesh_area_and_signed_volume(verts, faces)
    if vol < 0:
        faces = faces[:, [0, 2, 1]]
        area, vol = mesh_area_and_signed_volume(verts, faces)
    if area <= 0 or vol <= 0:
        raise ValueError(f"Degenerate mesh: area={area}, vol={vol}")

    scale = math.sqrt(target_surface / area)
    verts = verts * scale
    area2, vol2 = mesh_area_and_signed_volume(verts, faces)
    return verts, faces, area2, vol2


def write_binary_stl(path: Path, verts: np.ndarray, faces: np.ndarray) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    header = b"BlazeDEM candidate STL".ljust(80, b"\x00")
    v0 = verts[faces[:, 0]]
    v1 = verts[faces[:, 1]]
    v2 = verts[faces[:, 2]]
    normals = np.cross(v1 - v0, v2 - v0)
    norms = np.linalg.norm(normals, axis=1, keepdims=True)
    norms[norms == 0] = 1.0
    normals = normals / norms

    with path.open("wb") as f:
        f.write(header)
        f.write(struct.pack("<I", len(faces)))
        for n, a, b, c in zip(normals, v0, v1, v2):
            f.write(
                struct.pack(
                    "<12fH",
                    float(n[0]), float(n[1]), float(n[2]),
                    float(a[0]), float(a[1]), float(a[2]),
                    float(b[0]), float(b[1]), float(b[2]),
                    float(c[0]), float(c[1]), float(c[2]),
                    0,
                )
            )


# ---------------------------------------------------------------------------
# Candidate geometry generators
# ---------------------------------------------------------------------------

def make_tetrahedron() -> tuple[np.ndarray, np.ndarray]:
    verts = np.array(
        [
            [1.0, 1.0, 1.0],
            [1.0, -1.0, -1.0],
            [-1.0, 1.0, -1.0],
            [-1.0, -1.0, 1.0],
        ],
        dtype=np.float64,
    )
    faces = np.array([[0, 2, 1], [0, 1, 3], [0, 3, 2], [1, 2, 3]], dtype=np.int64)
    return verts, faces


def make_cube() -> tuple[np.ndarray, np.ndarray]:
    verts = np.array(
        [
            [-1, -1, -1], [1, -1, -1], [1, 1, -1], [-1, 1, -1],
            [-1, -1, 1],  [1, -1, 1],  [1, 1, 1],  [-1, 1, 1],
        ],
        dtype=np.float64,
    )
    faces = np.array(
        [
            [0, 2, 1], [0, 3, 2],
            [4, 5, 6], [4, 6, 7],
            [0, 1, 5], [0, 5, 4],
            [2, 3, 7], [2, 7, 6],
            [0, 4, 7], [0, 7, 3],
            [1, 2, 6], [1, 6, 5],
        ],
        dtype=np.int64,
    )
    return verts, faces


def make_octahedron() -> tuple[np.ndarray, np.ndarray]:
    verts = np.array(
        [
            [1, 0, 0], [-1, 0, 0],
            [0, 1, 0], [0, -1, 0],
            [0, 0, 1], [0, 0, -1],
        ],
        dtype=np.float64,
    )
    faces = np.array(
        [
            [0, 2, 4], [2, 1, 4], [1, 3, 4], [3, 0, 4],
            [2, 0, 5], [1, 2, 5], [3, 1, 5], [0, 3, 5],
        ],
        dtype=np.int64,
    )
    return verts, faces


def make_icosahedron() -> tuple[np.ndarray, np.ndarray]:
    t = (1.0 + math.sqrt(5.0)) / 2.0
    verts = np.array(
        [
            [-1, t, 0], [1, t, 0], [-1, -t, 0], [1, -t, 0],
            [0, -1, t], [0, 1, t], [0, -1, -t], [0, 1, -t],
            [t, 0, -1], [t, 0, 1], [-t, 0, -1], [-t, 0, 1],
        ],
        dtype=np.float64,
    )
    verts /= np.linalg.norm(verts, axis=1, keepdims=True)
    faces = np.array(
        [
            [0, 11, 5], [0, 5, 1], [0, 1, 7], [0, 7, 10], [0, 10, 11],
            [1, 5, 9], [5, 11, 4], [11, 10, 2], [10, 7, 6], [7, 1, 8],
            [3, 9, 4], [3, 4, 2], [3, 2, 6], [3, 6, 8], [3, 8, 9],
            [4, 9, 5], [2, 4, 11], [6, 2, 10], [8, 6, 7], [9, 8, 1],
        ],
        dtype=np.int64,
    )
    return verts, faces


def make_dodecahedron() -> tuple[np.ndarray, np.ndarray]:
    # Dual of icosahedron: face centers of icosahedron form a regular dodecahedron
    ico_v, ico_f = make_icosahedron()
    verts = ico_v[ico_f].mean(axis=1)
    verts /= np.linalg.norm(verts, axis=1, keepdims=True)
    # Each icosahedron vertex is surrounded by 5 faces -> 1 pentagon of dodecahedron
    faces = []
    for vid in range(len(ico_v)):
        adj = [fi for fi, tri in enumerate(ico_f) if vid in tri]
        # Order the 5 vertices around the normal ico_v[vid]
        n = ico_v[vid]
        ref = verts[adj[0]] - np.dot(verts[adj[0]], n) * n
        ref /= np.linalg.norm(ref)
        tan = np.cross(n, ref)
        adj.sort(key=lambda fi: math.atan2(np.dot(verts[fi], tan), np.dot(verts[fi], ref)))
        for k in range(1, len(adj) - 1):
            faces.append([adj[0], adj[k], adj[k + 1]])
    return verts, np.array(faces, dtype=np.int64)


def subdivide_icosahedron(subdivisions: int = 2) -> tuple[np.ndarray, np.ndarray]:
    verts, faces = make_icosahedron()
    verts_list = verts.tolist()
    for _ in range(subdivisions):
        mid_cache: dict[tuple[int, int], int] = {}
        new_faces = []

        def midpoint(i1: int, i2: int) -> int:
            key = (min(i1, i2), max(i1, i2))
            if key in mid_cache:
                return mid_cache[key]
            p = 0.5 * (np.array(verts_list[i1]) + np.array(verts_list[i2]))
            p /= np.linalg.norm(p)
            idx = len(verts_list)
            verts_list.append(p.tolist())
            mid_cache[key] = idx
            return idx

        for a, b, c in faces:
            ab = midpoint(a, b)
            bc = midpoint(b, c)
            ca = midpoint(c, a)
            new_faces.extend([[a, ab, ca], [b, bc, ab], [c, ca, bc], [ab, bc, ca]])
        faces = np.array(new_faces, dtype=np.int64)
    return np.array(verts_list, dtype=np.float64), faces


def make_uv_superellipsoid(rx: float, ry: float, rz: float, p: float = 2.0, nu: int = 8, nv: int = 4) -> tuple[np.ndarray, np.ndarray]:
    """
    Generate a watertight superellipsoid with (nu=8, nv=4) -> 48 triangles,
    matching the exact triangle count of working superellipsoid_p2.stl.
    """
    verts = [[0.0, 0.0, rz], [0.0, 0.0, -rz]]  # 0: north pole, 1: south pole
    for j in range(1, nv):
        phi = math.pi * j / nv  # 0 .. pi
        sp, cp = math.sin(phi), math.cos(phi)
        for i in range(nu):
            theta = 2.0 * math.pi * i / nu
            ct, st = math.cos(theta), math.sin(theta)
            ux, uy, uz = sp * ct, sp * st, cp
            if p == 2.0:
                x, y, z = rx * ux, ry * uy, rz * uz
            else:
                denom = (abs(ux) ** p + abs(uy) ** p + abs(uz) ** p) ** (1.0 / p)
                x, y, z = rx * ux / denom, ry * uy / denom, rz * uz / denom
            verts.append([x, y, z])

    faces = []
    # Top cap (pole 0 to ring 1)
    for i in range(nu):
        i_next = (i + 1) % nu
        faces.append([0, 2 + i, 2 + i_next])
    # Middle rings
    for j in range(nv - 2):
        r0 = 2 + j * nu
        r1 = 2 + (j + 1) * nu
        for i in range(nu):
            i_next = (i + 1) % nu
            faces.append([r0 + i, r1 + i, r1 + i_next])
            faces.append([r0 + i, r1 + i_next, r0 + i_next])
    # Bottom cap (last ring to pole 1)
    r_last = 2 + (nv - 2) * nu
    for i in range(nu):
        i_next = (i + 1) % nu
        faces.append([r_last + i, 1, r_last + i_next])

    return np.array(verts, dtype=np.float64), np.array(faces, dtype=np.int64)


CANDIDATES = {
    "cand_sphere": lambda: make_uv_superellipsoid(1.0, 1.0, 1.0, p=2.0, nu=8, nv=4),
    "cand_tetrahedron": make_tetrahedron,
    "cand_cube": make_cube,
    "cand_octahedron": make_octahedron,
    "cand_dodecahedron": make_dodecahedron,
    "cand_icosahedron": make_icosahedron,
    "cand_oblate_05": lambda: make_uv_superellipsoid(1.0, 1.0, 0.5, p=2.0, nu=8, nv=4),
    "cand_oblate_055": lambda: make_uv_superellipsoid(1.0, 1.0, 0.55, p=2.0, nu=8, nv=4),
    "cand_oblate_060": lambda: make_uv_superellipsoid(1.0, 1.0, 0.60, p=2.0, nu=8, nv=4),
    "cand_oblate_065": lambda: make_uv_superellipsoid(1.0, 1.0, 0.65, p=2.0, nu=8, nv=4),
    "cand_oblate_070": lambda: make_uv_superellipsoid(1.0, 1.0, 0.70, p=2.0, nu=8, nv=4),
    "cand_oblate_075": lambda: make_uv_superellipsoid(1.0, 1.0, 0.75, p=2.0, nu=8, nv=4),
    "cand_triaxial": lambda: make_uv_superellipsoid(1.0, 0.85, 0.60, p=2.0, nu=8, nv=4),
    "cand_oblate_065_p3": lambda: make_uv_superellipsoid(1.0, 1.0, 0.65, p=3.0, nu=8, nv=4),
    "cand_prolate_15": lambda: make_uv_superellipsoid(1.0, 1.0, 1.5, p=2.0, nu=8, nv=4),
    "cand_prolate_20": lambda: make_uv_superellipsoid(1.0, 1.0, 2.0, p=2.0, nu=8, nv=4),
    "cand_super_p3": lambda: make_uv_superellipsoid(1.0, 1.0, 1.0, p=3.0, nu=8, nv=4),
    "cand_super_p4": lambda: make_uv_superellipsoid(1.0, 1.0, 1.0, p=4.0, nu=8, nv=4),
    "cand_super_p10": lambda: make_uv_superellipsoid(1.0, 1.0, 1.0, p=10.0, nu=8, nv=4),
}


def update_world_file(world_path: Path, min_diam: float, max_diam: float, num_particles: int, total_time: float) -> None:
    lines = world_path.read_text(encoding="utf-8", errors="ignore").splitlines()
    new_lines = []
    for line in lines:
        if line.startswith("Index:\t0\tName:\tSimStep.stl") or line.startswith("Index:\t0\tName:\t"):
            # Replace MinDiameter, MaxDiameter, Number
            parts = line.split("\t")
            out_parts = []
            i = 0
            while i < len(parts):
                tok = parts[i]
                out_parts.append(tok)
                if tok.strip() == "MinDiameter:" and i + 1 < len(parts):
                    out_parts.append(f"{min_diam:.8g}")
                    i += 2
                    continue
                if tok.strip() == "MaxDiameter:" and i + 1 < len(parts):
                    out_parts.append(f"{max_diam:.8g}")
                    i += 2
                    continue
                if tok.strip() == "Number:" and i + 1 < len(parts):
                    out_parts.append(str(num_particles))
                    i += 2
                    continue
                i += 1
            line = "\t".join(out_parts)
        elif line.startswith("TotalTime:"):
            line = f"TotalTime:\t{total_time:.4g}"
        new_lines.append(line)
    world_path.write_text("\n".join(new_lines) + "\n", encoding="utf-8", newline="\n")


def main() -> int:
    ap = argparse.ArgumentParser(description="Generate normalized STL candidates and BlazeDEM case folders.")
    ap.add_argument("--template-dir", type=Path, default=Path(r"D:\InsulationGranules\DEM_SIM\SimStep_P2"))
    ap.add_argument("--out-dir", type=Path, default=Path(r"D:\InsulationGranules\DEM_SIM_CANDIDATES"))
    ap.add_argument("--target-surface", type=float, default=0.002, help="STL surface area (m^2)")
    ap.add_argument("--world-scale-factor", type=float, default=0.46845, help="BlazeDEM MaxDiameter / STL_D_max (0.46845 matches SimStep_P2)")
    ap.add_argument("--poly-spread", type=float, default=0.75, help="MinDiameter / MaxDiameter (0.75 matches SimStep_P2, 0.999 for monodisperse)")
    ap.add_argument("--num-particles", type=int, default=15000)
    ap.add_argument("--total-time", type=float, default=2.50)
    ap.add_argument("--only", nargs="*", default=None, help="Optional list of candidate names to generate")
    ap.add_argument("--suffix", type=str, default="", help="Optional suffix for case folder names")
    args = ap.parse_args()

    args.out_dir.mkdir(parents=True, exist_ok=True)
    manifest_rows = []

    selected = set(args.only) if args.only else set(CANDIDATES.keys())
    for base_name, fn in CANDIDATES.items():
        if base_name not in selected:
            continue
        name = f"{base_name}{args.suffix}"
        verts, faces = fn()
        verts, faces, area, vol = fix_orientation_and_normalize(verts, faces, args.target_surface)

        # Circumsphere diameter of STL (2 * max radius from centroid)
        d_stl = float(2.0 * np.linalg.norm(verts, axis=1).max())
        max_diam = d_stl * args.world_scale_factor
        min_diam = max_diam * args.poly_spread

        case_dir = args.out_dir / name
        if case_dir.exists():
            shutil.rmtree(case_dir)
        shutil.copytree(args.template_dir / "Projects", case_dir / "Projects")
        shutil.copy2(args.template_dir / "Simulation.KSim", case_dir / "Simulation.KSim")
        (case_dir / "Results").mkdir(exist_ok=True)

        stl_path = case_dir / "Projects" / "Box" / "ParticleObjects" / "Geometry" / "SimStep.stl"
        write_binary_stl(stl_path, verts, faces)

        world_path = case_dir / "Projects" / "Box" / "World" / "SimStep.World"
        update_world_file(world_path, min_diam, max_diam, args.num_particles, args.total_time)

        manifest_rows.append(
            {
                "case_id": name,
                "n_triangles": len(faces),
                "stl_surface_m2": f"{area:.8g}",
                "stl_volume_m3": f"{vol:.8g}",
                "stl_s_over_v": f"{area / vol:.6g}",
                "stl_d_circ_m": f"{d_stl:.6g}",
                "world_min_diam_m": f"{min_diam:.8g}",
                "world_max_diam_m": f"{max_diam:.8g}",
                "num_particles": args.num_particles,
            }
        )
        print(f"[OK] {name:20s} tris={len(faces):4d} S={area:.6g} V={vol:.6g} S/V={area/vol:.1f} MaxD={max_diam:.5f}")

    manifest_path = args.out_dir / "candidates_manifest.csv"
    with manifest_path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(manifest_rows[0].keys()))
        w.writeheader()
        w.writerows(manifest_rows)
    print(f"\nManifest saved to: {manifest_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
