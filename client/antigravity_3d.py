#!/usr/bin/env python3
"""
Zero-dependency CLI client for Google Antigravity to call the MacBook 3D service.

Usage:
  python3 antigravity_3d.py --image input.png --output model.glb

Environment variables:
  MAC_3D_SERVICE_URL  Base URL of your MacBook tunnel (e.g. https://xxx.trycloudflare.com)
  MAC_3D_API_KEY      Bearer token configured in .env on your MacBook
"""

import argparse
import base64
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path


def generate_3d(
    image_path: Path,
    output_path: Path,
    service_url: str,
    api_key: str = "",
    backend: str = "",
    texture: bool = True,
    resolution: int = 256,
    seed: int | None = None,
    timeout: int = 300,
) -> Path:
    if not image_path.is_file():
        raise FileNotFoundError(f"Input image not found: {image_path}")

    img_b64 = base64.b64encode(image_path.read_bytes()).decode("ascii")
    payload: dict = {
        "image_base64": img_b64,
        "filename": image_path.name,
        "texture": texture,
        "resolution": resolution,
        "response_format": "glb",
    }
    if backend:
        payload["backend"] = backend
    if seed is not None:
        payload["seed"] = seed

    endpoint = f"{service_url.rstrip('/')}/v1/image-to-3d"
    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"

    req = urllib.request.Request(
        endpoint,
        data=json.dumps(payload).encode("utf-8"),
        headers=headers,
        method="POST",
    )

    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            glb_bytes = resp.read()
            used_backend = resp.headers.get("X-Backend", "unknown")
            elapsed = resp.headers.get("X-Elapsed-Seconds", "?")
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"Service returned HTTP {exc.code}: {detail}") from exc

    if glb_bytes[:4] != b"glTF":
        raise RuntimeError("Response did not contain a valid .glb (glTF binary) file")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_bytes(glb_bytes)
    print(
        f"Generated {output_path} ({len(glb_bytes)} bytes) via {used_backend} in {elapsed}s"
    )
    return output_path


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate a .glb 3D model from a 2D image via Mac 3D Service")
    parser.add_argument("--image", required=True, type=Path, help="Path to 2D input image")
    parser.add_argument("--output", required=True, type=Path, help="Path to write .glb output")
    parser.add_argument(
        "--url",
        default=os.getenv("MAC_3D_SERVICE_URL", ""),
        help="Mac 3D Service URL (or set MAC_3D_SERVICE_URL)",
    )
    parser.add_argument(
        "--api-key",
        default=os.getenv("MAC_3D_API_KEY", ""),
        help="Bearer API key (or set MAC_3D_API_KEY)",
    )
    parser.add_argument("--backend", default="", help="Override backend (mlx-serve, triposr, mock)")
    parser.add_argument("--no-texture", action="store_true", help="Disable PBR texture paint")
    parser.add_argument("--resolution", type=int, default=256, help="Octree resolution (64-512)")
    parser.add_argument("--seed", type=int, default=None, help="Optional random seed")
    parser.add_argument("--timeout", type=int, default=300, help="HTTP timeout in seconds")
    args = parser.parse_args()

    if not args.url:
        print("Error: --url or MAC_3D_SERVICE_URL environment variable is required.", file=sys.stderr)
        return 1

    generate_3d(
        image_path=args.image,
        output_path=args.output,
        service_url=args.url,
        api_key=args.api_key,
        backend=args.backend,
        texture=not args.no_texture,
        resolution=args.resolution,
        seed=args.seed,
        timeout=args.timeout,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
