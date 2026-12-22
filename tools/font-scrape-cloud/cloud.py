"""Control an authenticated PLATE cloud run."""
import argparse
import json
import os
import urllib.request
from pathlib import Path

BASE = os.environ.get("PLATE_CLOUD_URL", "").rstrip("/")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["seed", "run", "status", "stop"])
    parser.add_argument("name")
    parser.add_argument("--file", type=Path)
    parser.add_argument("--workers", type=int, default=5, choices=range(1, 11))
    parser.add_argument("--mode", choices=["families", "browse"], default="families")
    args = parser.parse_args()
    if not BASE:
        parser.error("Set PLATE_CLOUD_URL to your Worker URL")
    token = os.environ["PLATE_CLOUD_TOKEN"]
    path = f"/{args.action}/{args.name}"
    data = None
    method = "GET"
    if args.action == "seed":
        if not args.file:
            parser.error("seed requires --file")
        data = args.file.read_bytes()
        method = "PUT"
    elif args.action in ("run", "stop"):
        method = "POST"
        data = b""
        if args.action == "run":
            path += f"?workers={args.workers}&mode={args.mode}"
    request = urllib.request.Request(BASE + path, data=data, method=method, headers={
        "Authorization": "Bearer " + token,
        "User-Agent": "PLATECloudClient/0.1 (mailto:info@digitaldefiance.org)"
    })
    with urllib.request.urlopen(request, timeout=180) as response:
        print(response.read().decode())


if __name__ == "__main__":
    main()
