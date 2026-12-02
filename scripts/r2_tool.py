#!/usr/bin/env python3
"""
Helper CLI for Cloudflare R2 operations using the AWS CLI inside
the local WSL2 Docker image (artemmouraviev/insulation:cloud-v2).
Never prints credentials.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path


DEFAULT_ENV = Path(r"D:\InsulationGranules\Blaze\BlazeDEM_New\cloud_entrypoint.env")
DEFAULT_IMAGE = "artemmouraviev/insulation:cloud-v2"


def load_env(env_path: Path) -> dict[str, str]:
    env: dict[str, str] = {}
    for line in env_path.read_text(encoding="utf-8", errors="ignore").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        env[k.strip()] = v.strip()
    return env


def win_to_wsl(p: Path) -> str:
    p = p.resolve()
    drive = p.drive.rstrip(":").lower()
    rest = str(p).split(":", 1)[1].replace("\\", "/")
    return f"/mnt/{drive}{rest}"


def run_aws_in_docker(
    env: dict[str, str],
    aws_args: list[str],
    mounts: list[tuple[Path, str, bool]] | None = None,
    image: str = DEFAULT_IMAGE,
) -> int:
    cmd = [
        "wsl", "-d", "Ubuntu", "-u", "root", "--",
        "docker", "run", "--rm",
        "--entrypoint", "/usr/local/bin/aws",
        "-e", f"AWS_ACCESS_KEY_ID={env['AWS_ACCESS_KEY_ID']}",
        "-e", f"AWS_SECRET_ACCESS_KEY={env['AWS_SECRET_ACCESS_KEY']}",
        "-e", f"AWS_DEFAULT_REGION={env.get('AWS_REGION', 'auto')}",
    ]
    for host_path, cont_path, ro in (mounts or []):
        mode = "ro" if ro else "rw"
        cmd.extend(["-v", f"{win_to_wsl(host_path)}:{cont_path}:{mode}"])
    cmd.append(image)
    cmd.extend(["--endpoint-url", env["AWS_ENDPOINT_URL"]])
    cmd.extend(aws_args)
    return subprocess.run(cmd).returncode


def cmd_ls(env: dict[str, str], prefix: str, recursive: bool) -> int:
    bucket = env["AWS_BUCKET"]
    s3_url = f"s3://{bucket}/{prefix.lstrip('/')}"
    args = ["s3", "ls", s3_url]
    if recursive:
        args.append("--recursive")
    return run_aws_in_docker(env, args)


def cmd_clean_except(env: dict[str, str], keep: set[str]) -> int:
    bucket = env["AWS_BUCKET"]
    cmd = [
        "wsl", "-d", "Ubuntu", "-u", "root", "--",
        "docker", "run", "--rm",
        "--entrypoint", "/usr/local/bin/aws",
        "-e", f"AWS_ACCESS_KEY_ID={env['AWS_ACCESS_KEY_ID']}",
        "-e", f"AWS_SECRET_ACCESS_KEY={env['AWS_SECRET_ACCESS_KEY']}",
        "-e", f"AWS_DEFAULT_REGION={env.get('AWS_REGION', 'auto')}",
        DEFAULT_IMAGE,
        "--endpoint-url", env["AWS_ENDPOINT_URL"],
        "s3", "ls", f"s3://{bucket}/",
    ]
    out = subprocess.check_output(cmd, text=True)
    for line in out.splitlines():
        parts = line.split()
        if not parts:
            continue
        item = parts[-1]
        if item.rstrip("/") in keep or item in keep:
            print("KEEP:", item)
            continue
        if item.endswith("/"):
            print("DEL PREFIX:", item)
            run_aws_in_docker(env, ["s3", "rm", f"s3://{bucket}/{item}", "--recursive", "--quiet"])
        else:
            print("DEL FILE:", item)
            run_aws_in_docker(env, ["s3", "rm", f"s3://{bucket}/{item}", "--quiet"])
    return 0


def cmd_upload_case(env: dict[str, str], case_dir: Path, remote_name: str | None) -> int:
    bucket = env["AWS_BUCKET"]
    name = remote_name or case_dir.name
    projects = case_dir / "Projects"
    ksim = case_dir / "Simulation.KSim"
    if not projects.is_dir() or not ksim.is_file():
        print(f"ERROR: {case_dir} must contain Projects/ and Simulation.KSim", file=sys.stderr)
        return 2

    rc = run_aws_in_docker(
        env,
        ["s3", "sync", "/case/Projects/", f"s3://{bucket}/{name}/Projects/", "--no-progress"],
        mounts=[(case_dir, "/case", True)],
    )
    if rc != 0:
        return rc
    return run_aws_in_docker(
        env,
        ["s3", "cp", "/case/Simulation.KSim", f"s3://{bucket}/{name}/Simulation.KSim", "--no-progress"],
        mounts=[(case_dir, "/case", True)],
    )


def cmd_upload_batch(env: dict[str, str], parent_dir: Path, names: list[str]) -> int:
    bucket = env["AWS_BUCKET"]
    cmds = []
    for n in names:
        cmds.append(
            f'aws --endpoint-url "{env["AWS_ENDPOINT_URL"]}" s3 sync "/batch/{n}/Projects/" "s3://{bucket}/{n}/Projects/" --no-progress --quiet && '
            f'aws --endpoint-url "{env["AWS_ENDPOINT_URL"]}" s3 cp "/batch/{n}/Simulation.KSim" "s3://{bucket}/{n}/Simulation.KSim" --no-progress --quiet && '
            f'echo "UPLOADED {n}"'
        )
    script = "set -e\n" + "\n".join(cmds)
    cmd = [
        "wsl", "-d", "Ubuntu", "-u", "root", "--",
        "docker", "run", "--rm", "--entrypoint", "/bin/bash",
        "-e", f"AWS_ACCESS_KEY_ID={env['AWS_ACCESS_KEY_ID']}",
        "-e", f"AWS_SECRET_ACCESS_KEY={env['AWS_SECRET_ACCESS_KEY']}",
        "-e", f"AWS_DEFAULT_REGION={env.get('AWS_REGION', 'auto')}",
        "-v", f"{win_to_wsl(parent_dir)}:/batch:ro",
        DEFAULT_IMAGE,
        "-c", script,
    ]
    return subprocess.run(cmd).returncode


def cmd_pull_summaries(env: dict[str, str], out_dir: Path) -> int:
    bucket = env["AWS_BUCKET"]
    out_dir.mkdir(parents=True, exist_ok=True)
    rc = run_aws_in_docker(
        env,
        ["s3", "sync", f"s3://{bucket}/_summaries/", "/out/", "--no-progress"],
        mounts=[(out_dir, "/out", False)],
    )
    if rc != 0:
        return rc

    rows = []
    for jf in sorted(out_dir.glob("*.json")):
        try:
            d = json.loads(jf.read_text(encoding="utf-8"))
            rows.append(d)
        except Exception:
            pass

    if not rows:
        print("No summary JSON files found.")
        return 0

    rows.sort(key=lambda r: r.get("phi_plateau", -1.0), reverse=True)
    print(f"\n{'case_id':22s} {'status':15s} {'phi_plateau':11s} {'phi_max':9s} {'S/V':8s} {'wall_s':7s}")
    print("-" * 78)
    for r in rows:
        print(
            f"{str(r.get('case_id', '?')):22s} "
            f"{str(r.get('status', '?')):15s} "
            f"{r.get('phi_plateau', 0.0):11.4f} "
            f"{r.get('phi_max', 0.0):9.4f} "
            f"{r.get('surface_to_volume_m_inv', 0.0):8.1f} "
            f"{str(r.get('wall_time_s', '?')):7s}"
        )
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="R2 helper CLI")
    ap.add_argument("--env", type=Path, default=DEFAULT_ENV)
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_ls = sub.add_parser("ls", help="List R2 bucket/prefix")
    p_ls.add_argument("prefix", nargs="?", default="")
    p_ls.add_argument("-r", "--recursive", action="store_true")

    p_up = sub.add_parser("upload-case", help="Upload a single case folder to R2")
    p_up.add_argument("case_dir", type=Path)
    p_up.add_argument("--name", type=str, default=None)

    p_ub = sub.add_parser("upload-batch", help="Upload multiple case folders in one Docker run")
    p_ub.add_argument("parent_dir", type=Path)
    p_ub.add_argument("names", nargs="+")

    p_pull = sub.add_parser("pull-summaries", help="Download _summaries/*.json and print table")
    p_pull.add_argument("--out-dir", type=Path, default=Path(r"D:\InsulationGranules\R2_SUMMARIES"))

    p_clean = sub.add_parser("clean-except", help="Delete all top-level items except given names")
    p_clean.add_argument("keep", nargs="+", help="Top-level names to keep")

    args = ap.parse_args()
    env = load_env(args.env)

    if args.cmd == "ls":
        return cmd_ls(env, args.prefix, args.recursive)
    if args.cmd == "upload-case":
        return cmd_upload_case(env, args.case_dir, args.name)
    if args.cmd == "upload-batch":
        return cmd_upload_batch(env, args.parent_dir, args.names)
    if args.cmd == "pull-summaries":
        return cmd_pull_summaries(env, args.out_dir)
    if args.cmd == "clean-except":
        return cmd_clean_except(env, set(args.keep))
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
