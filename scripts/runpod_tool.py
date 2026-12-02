#!/usr/bin/env python3
"""
RunPod GraphQL API helper for InsulationGranules.
Reads RUNPOD_API_KEY from D:\\InsulationGranules\\runpod.env (never prints secrets).
"""

from __future__ import annotations

import argparse
import json
import sys
import urllib.request
import urllib.error
from pathlib import Path


DEFAULT_ENV = Path(r"D:\InsulationGranules\runpod.env")
R2_ENV = Path(r"D:\InsulationGranules\Blaze\BlazeDEM_New\cloud_entrypoint.env")
GRAPHQL_URL = "https://api.runpod.io/graphql"


def load_kv(path: Path) -> dict[str, str]:
    out: dict[str, str] = {}
    if not path.exists():
        return out
    for line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        out[k.strip()] = v.strip()
    return out


def gql(api_key: str, query: str, variables: dict | None = None) -> dict:
    payload = json.dumps({"query": query, "variables": variables or {}}).encode("utf-8")
    req = urllib.request.Request(
        GRAPHQL_URL,
        data=payload,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
            "User-Agent": "InsulationGranules-RunPodTool/1.0",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"HTTP {e.code}: {body}") from e
    if "errors" in data and data["errors"]:
        raise RuntimeError(f"GraphQL error: {data['errors']}")
    return data.get("data", {})


def cmd_status(api_key: str) -> int:
    q = """
    query {
      myself {
        id
        email
        clientBalance
        currentSpendPerHr
        pods {
          id
          name
          desiredStatus
          imageName
          costPerHr
          machine { gpuDisplayName }
        }
        podTemplates {
          id
          name
          imageName
          containerDiskInGb
          volumeInGb
        }
      }
    }
    """
    me = gql(api_key, q)["myself"]
    print(f"Balance: ${me.get('clientBalance', 0):.2f} | Current spend/hr: ${me.get('currentSpendPerHr', 0):.3f}")

    pods = me.get("pods") or []
    print(f"\nActive/Existing Pods ({len(pods)}):")
    for p in pods:
        gpu = (p.get("machine") or {}).get("gpuDisplayName", "?")
        print(f"  - {p['id']} | {p['name']} | {p['desiredStatus']} | {gpu} | ${p.get('costPerHr', 0):.3f}/hr | {p['imageName']}")

    tmpls = me.get("podTemplates") or []
    print(f"\nTemplates ({len(tmpls)}):")
    for t in tmpls:
        print(f"  - {t['id']} | {t['name']} | {t['imageName']} | disk={t.get('containerDiskInGb')}GB")
    return 0


def cmd_gpus(api_key: str, filter_str: str | None) -> int:
    q = """
    query {
      gpuTypes {
        id
        displayName
        memoryInGb
        communityCloud
        secureCloud
        lowestPrice(input: {gpuCount: 1}) {
          minimumBidPrice
          uninterruptablePrice
          stockStatus
        }
      }
    }
    """
    gpus = gql(api_key, q)["gpuTypes"]
    print(f"{'ID':38s} {'VRAM':5s} {'Stock':12s} {'Spot$/hr':9s} {'OnDem$/hr':9s}")
    print("-" * 80)
    for g in gpus:
        gid = g["id"]
        if filter_str and filter_str.lower() not in gid.lower() and filter_str.lower() not in g["displayName"].lower():
            continue
        lp = g.get("lowestPrice") or {}
        stock = lp.get("stockStatus") or "-"
        spot = lp.get("minimumBidPrice")
        ondem = lp.get("uninterruptablePrice")
        if not spot and not ondem:
            continue
        spot_s = f"${spot:.3f}" if spot else "-"
        ondem_s = f"${ondem:.3f}" if ondem else "-"
        print(f"{gid:38s} {str(g.get('memoryInGb', '?'))+'GB':5s} {str(stock):12s} {spot_s:9s} {ondem_s:9s}")
    return 0


def cmd_launch(
    api_key: str,
    name: str,
    gpu_id: str,
    projects: str,
    image: str,
    template_id: str | None,
    spot: bool,
    bid_per_hr: float | None,
) -> int:
    r2 = load_kv(R2_ENV)
    env_list = [
        {"key": "SIM_STEP_CLOUD_PROJECT_FOLDERS", "value": projects},
        {"key": "AWS_BUCKET", "value": r2["AWS_BUCKET"]},
        {"key": "AWS_ACCESS_KEY_ID", "value": r2["AWS_ACCESS_KEY_ID"]},
        {"key": "AWS_SECRET_ACCESS_KEY", "value": r2["AWS_SECRET_ACCESS_KEY"]},
        {"key": "AWS_ENDPOINT_URL", "value": r2["AWS_ENDPOINT_URL"]},
        {"key": "NVIDIA_VISIBLE_DEVICES", "value": r2.get("NVIDIA_VISIBLE_DEVICES", "all")},
        {"key": "NVIDIA_DRIVER_CAPABILITIES", "value": r2.get("NVIDIA_DRIVER_CAPABILITIES", "compute,utility")},
    ]

    if spot:
        if bid_per_hr is None:
            raise ValueError("--bid-per-hr is required for --spot")
        q = """
        mutation($input: PodRentInterruptableInput!) {
          podRentInterruptable(input: $input) {
            id
            desiredStatus
            imageName
            costPerHr
          }
        }
        """
        inp = {
            "bidPerGpu": bid_per_hr,
            "cloudType": "ALL",
            "gpuCount": 1,
            "volumeInGb": 0,
            "containerDiskInGb": 20,
            "minVcpuCount": 2,
            "minMemoryInGb": 15,
            "gpuTypeId": gpu_id,
            "name": name,
            "imageName": image,
            "env": env_list,
        }
        if template_id:
            inp["templateId"] = template_id
        res = gql(api_key, q, {"input": inp})["podRentInterruptable"]
    else:
        q = """
        mutation($input: PodFindAndDeployOnDemandInput!) {
          podFindAndDeployOnDemand(input: $input) {
            id
            desiredStatus
            imageName
            costPerHr
          }
        }
        """
        inp = {
            "cloudType": "ALL",
            "gpuCount": 1,
            "volumeInGb": 0,
            "containerDiskInGb": 20,
            "minVcpuCount": 2,
            "minMemoryInGb": 15,
            "gpuTypeId": gpu_id,
            "name": name,
            "imageName": image,
            "env": env_list,
        }
        if template_id:
            inp["templateId"] = template_id
        res = gql(api_key, q, {"input": inp})["podFindAndDeployOnDemand"]

    print(json.dumps(res, indent=2))
    return 0


def cmd_terminate(api_key: str, pod_id: str) -> int:
    q = """
    mutation($input: PodTerminateInput!) {
      podTerminate(input: $input)
    }
    """
    res = gql(api_key, q, {"input": {"podId": pod_id}})
    print(f"Terminated {pod_id}: {res}")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="RunPod control CLI")
    ap.add_argument("--env", type=Path, default=DEFAULT_ENV)
    sub = ap.add_subparsers(dest="cmd", required=True)

    sub.add_parser("status", help="Show balance, active pods, and templates")

    p_gpus = sub.add_parser("gpus", help="List available GPU types and prices")
    p_gpus.add_argument("--filter", type=str, default=None)

    p_launch = sub.add_parser("launch", help="Launch a GPU pod")
    p_launch.add_argument("--name", required=True)
    p_launch.add_argument("--gpu-id", required=True)
    p_launch.add_argument("--projects", required=True, help="Comma-separated R2 project folders")
    p_launch.add_argument("--image", default="artemmouraviev/insulation:cloud-v2")
    p_launch.add_argument("--template-id", default=None)
    p_launch.add_argument("--spot", action="store_true")
    p_launch.add_argument("--bid-per-hr", type=float, default=None)

    p_term = sub.add_parser("terminate", help="Terminate a pod")
    p_term.add_argument("pod_id")

    args = ap.parse_args()
    kv = load_kv(args.env)
    api_key = kv.get("RUNPOD_API_KEY")
    if not api_key:
        print(f"ERROR: RUNPOD_API_KEY not found in {args.env}", file=sys.stderr)
        return 2

    if args.cmd == "status":
        return cmd_status(api_key)
    if args.cmd == "gpus":
        return cmd_gpus(api_key, args.filter)
    if args.cmd == "launch":
        return cmd_launch(api_key, args.name, args.gpu_id, args.projects, args.image, args.template_id, args.spot, args.bid_per_hr)
    if args.cmd == "terminate":
        return cmd_terminate(api_key, args.pod_id)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
