#!/usr/bin/env python3
"""
Lightweight VTU packing-fraction analyzer for BlazeDEM (pure Python + NumPy).
Parses VTK XML UnstructuredGrid with base64 zlib-compressed AppendedData.
"""

from __future__ import annotations

import argparse
import base64
import csv
import json
import math
import struct
import sys
import xml.etree.ElementTree as ET
import zlib
from pathlib import Path

import numpy as np


DTYPE_MAP = {
    "Float32": np.float32,
    "Float64": np.float64,
    "Int32": np.int32,
    "Int64": np.int64,
    "UInt8": np.uint8,
    "UInt32": np.uint32,
}


def read_vtu_arrays(vtu_path: Path, needed: set[str]) -> dict[str, np.ndarray]:
    raw = vtu_path.read_bytes()
    idx = raw.find(b"<AppendedData")
    if idx < 0:
        raise RuntimeError(f"No <AppendedData> in {vtu_path}")
    gt = raw.find(b">", idx)
    us = raw.find(b"_", gt)
    if us < 0:
        raise RuntimeError(f"Invalid <AppendedData> in {vtu_path}")
    us += 1
    end = raw.find(b"</AppendedData>", us)
    appended = raw[us:end].strip()

    root = ET.fromstring(raw[:idx] + b"</VTKFile>")
    da_map = {
        da.attrib["Name"]: da
        for da in root.findall(".//DataArray")
        if da.attrib.get("Name") in needed
    }

    missing = needed - set(da_map.keys())
    if missing:
        raise RuntimeError(f"Missing DataArrays {sorted(missing)} in {vtu_path}")

    out: dict[str, np.ndarray] = {}
    for name, da in da_map.items():
        off = int(da.attrib["offset"])
        dt = DTYPE_MAP[da.attrib["type"]]
        ncomp = int(da.attrib.get("NumberOfComponents", 1))

        h_bytes = base64.b64decode(appended[off : off + 24])
        n_blocks = struct.unpack("<I", h_bytes[:4])[0]
        hdr_len = 12 + 4 * n_blocks
        hdr_b64_len = ((hdr_len + 2) // 3) * 4
        hdr = struct.unpack(
            f"<{3 + n_blocks}I", base64.b64decode(appended[off : off + hdr_b64_len])
        )
        comp_sizes = hdr[3:]
        total_comp = sum(comp_sizes)
        data_b64_len = ((total_comp + 2) // 3) * 4
        comp_bytes = base64.b64decode(
            appended[off + hdr_b64_len : off + hdr_b64_len + data_b64_len]
        )

        chunks = []
        pos = 0
        for sz in comp_sizes:
            chunks.append(zlib.decompress(comp_bytes[pos : pos + sz]))
            pos += sz

        arr = np.frombuffer(b"".join(chunks), dtype=dt)
        if ncomp > 1:
            arr = arr.reshape(-1, ncomp)
        out[name] = arr

    return out


def compute_centers(pts: np.ndarray, conn: np.ndarray, offs: np.ndarray) -> np.ndarray:
    starts = np.empty(len(offs), dtype=np.int64)
    starts[0] = 0
    starts[1:] = offs[:-1]
    counts = offs - starts
    return np.add.reduceat(pts[conn], starts, axis=0) / counts[:, None]


def analyze_vtu(
    vtu_path: Path,
    x_min: float = -0.5,
    x_max: float = 0.5,
    y_bottom: float = 0.0,
    z_min: float = -0.1,
    z_max: float = 0.1,
    layers_to_skip: int = 3,
    packing_2d: float = 0.85,
    stop_drop_ratio: float = 0.95,
    stop_consecutive: int = 200,
) -> tuple[dict, np.ndarray, np.ndarray]:
    arrays = read_vtu_arrays(
        vtu_path,
        {"Volume(m3)", "SArea(m2)", "VelMag(m/s)", "Points", "connectivity", "offsets"},
    )
    vols = arrays["Volume(m3)"].astype(np.float64, copy=False)
    areas = arrays["SArea(m2)"].astype(np.float64, copy=False)
    vels = arrays["VelMag(m/s)"].astype(np.float64, copy=False)
    centers = compute_centers(arrays["Points"], arrays["connectivity"], arrays["offsets"])

    area_xz = (x_max - x_min) * (z_max - z_min)
    eps = 1e-12
    mask = (
        (centers[:, 0] >= x_min)
        & (centers[:, 0] <= x_max)
        & (centers[:, 2] >= z_min)
        & (centers[:, 2] <= z_max)
        & (centers[:, 1] > y_bottom + eps)
    )
    if not np.any(mask):
        raise RuntimeError(f"No particles inside cup in {vtu_path}")

    y_in = centers[mask, 1]
    v_in = vols[mask]
    s_in = areas[mask]
    vel_in = vels[mask]

    order = np.argsort(y_in)
    y_s = y_in[order]
    v_cum = np.cumsum(v_in[order])

    vp_mean = float(v_in.mean())
    sp_mean = float(s_in.mean())
    d_eq = (6.0 * vp_mean / math.pi) ** (1.0 / 3.0)
    footprint = math.pi * (0.5 * d_eq) ** 2
    n_layer = max(1, int(packing_2d * area_xz / footprint))
    start_idx = min(len(y_s) - 1, layers_to_skip * n_layer)

    h_arr = np.maximum(y_s - y_bottom, eps)
    phi_all = v_cum / (area_xz * h_arr)

    y_vals = y_s[start_idx:]
    phi_vals = phi_all[start_idx:]

    # Trim trailing top-surface drop-off identically to vtu_density_profile.py
    phi_max_run = -1.0
    below = 0
    cut_len = len(phi_vals)
    for idx, val in enumerate(phi_vals):
        if val > phi_max_run:
            phi_max_run = float(val)
            below = 0
        elif val < stop_drop_ratio * phi_max_run:
            below += 1
            if below >= stop_consecutive:
                cut_len = idx + 1 - stop_consecutive
                break
        else:
            below = 0

    y_trim = y_vals[:cut_len]
    phi_trim = phi_vals[:cut_len]

    imax = int(np.argmax(phi_trim))
    phi_max = float(phi_trim[imax])
    y_at_max = float(y_trim[imax])

    # Plateau metric: median phi in the upper half of the trimmed curve (most stabilized)
    half = max(1, len(phi_trim) // 2)
    phi_plateau = float(np.median(phi_trim[half:]))
    phi_final = float(phi_trim[-1])

    summary = {
        "vtu_file": vtu_path.name,
        "n_particles_total": int(len(vols)),
        "n_particles_in_cup": int(len(y_s)),
        "n_layers_est": float((y_s[-1] - y_bottom) / d_eq),
        "y_min_m": float(y_s[0]),
        "y_max_m": float(y_s[-1]),
        "y_95pct_m": float(np.percentile(y_s, 95)),
        "particle_volume_mean_m3": vp_mean,
        "particle_surface_mean_m2": sp_mean,
        "surface_to_volume_m_inv": float(sp_mean / vp_mean) if vp_mean > 0 else None,
        "d_eq_m": float(d_eq),
        "phi_max": phi_max,
        "y_at_max_m": y_at_max,
        "phi_plateau": phi_plateau,
        "phi_final": phi_final,
        "vel_mean_mps": float(vel_in.mean()),
        "vel_max_mps": float(vel_in.max()),
    }
    return summary, y_trim, phi_trim


def write_profile_csv(csv_path: Path, y_arr: np.ndarray, phi_arr: np.ndarray, max_points: int = 250) -> None:
    if len(y_arr) > max_points:
        idxs = np.linspace(0, len(y_arr) - 1, max_points, dtype=int)
        y_arr = y_arr[idxs]
        phi_arr = phi_arr[idxs]
    with csv_path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["y_m", "phi"])
        for yv, pv in zip(y_arr, phi_arr):
            w.writerow([f"{yv:.6f}", f"{pv:.6f}"])


def main() -> int:
    ap = argparse.ArgumentParser(description="Compute packing fraction from BlazeDEM VTU.")
    ap.add_argument("vtu", type=Path, help="Path to .vtu file")
    ap.add_argument("--summary-json", type=Path, default=None, help="Output summary JSON path")
    ap.add_argument("--profile-csv", type=Path, default=None, help="Output profile CSV path")
    ap.add_argument("--case-id", type=str, default=None, help="Optional case identifier")
    args = ap.parse_args()

    summary, y_trim, phi_trim = analyze_vtu(args.vtu)
    if args.case_id:
        summary["case_id"] = args.case_id

    if args.summary_json:
        args.summary_json.parent.mkdir(parents=True, exist_ok=True)
        args.summary_json.write_text(json.dumps(summary, indent=2), encoding="utf-8")

    if args.profile_csv:
        args.profile_csv.parent.mkdir(parents=True, exist_ok=True)
        write_profile_csv(args.profile_csv, y_trim, phi_trim)

    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
