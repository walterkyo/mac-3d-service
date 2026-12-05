import asyncio
import base64
import io
import os
from pathlib import Path
from typing import Optional

from fastapi import Depends, FastAPI, Header, HTTPException, Request, Response
from fastapi.responses import HTMLResponse, JSONResponse
from PIL import Image

from app.backends import (
    Base3DBackend,
    GenerationOptions,
    MlxServeBackend,
    MockBackend,
    TripoSRBackend,
)
from app.config import Settings, get_settings

app = FastAPI(
    title="Mac 3D Service",
    description="Local Apple Silicon Image-to-3D (.glb) service for Google Antigravity",
    version="1.0.0",
)

# Serialize 3D generation on 16GB unified memory to prevent concurrent OOM
_generation_lock = asyncio.Lock()

STATIC_DIR = Path(__file__).resolve().parent.parent / "static"


def _build_backends(settings: Settings) -> dict[str, Base3DBackend]:
    return {
        "mlx-serve": MlxServeBackend(base_url=settings.mlx_serve_url),
        "triposr": TripoSRBackend(
            triposr_dir=settings.triposr_dir, device=settings.triposr_device
        ),
        "mock": MockBackend(),
    }


def _verify_auth(
    authorization: Optional[str] = Header(default=None),
    settings: Settings = Depends(get_settings),
) -> None:
    if not settings.api_key:
        return
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing Bearer token")
    token = authorization.removeprefix("Bearer ").strip()
    if token != settings.api_key:
        raise HTTPException(status_code=403, detail="Invalid API key")


def _validate_and_normalize_image(raw_bytes: bytes, max_bytes: int) -> bytes:
    if not raw_bytes:
        raise HTTPException(status_code=400, detail="Empty image payload")
    if len(raw_bytes) > max_bytes:
        raise HTTPException(
            status_code=413,
            detail=f"Image exceeds max size ({max_bytes} bytes)",
        )
    try:
        img = Image.open(io.BytesIO(raw_bytes))
        img.verify()
        # Re-open after verify() to normalize to PNG for consistent backend input
        img = Image.open(io.BytesIO(raw_bytes))
        out = io.BytesIO()
        if img.mode not in ("RGB", "RGBA"):
            img = img.convert("RGBA")
        img.save(out, format="PNG")
        return out.getvalue()
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Invalid image file: {exc}")


@app.get("/", response_class=HTMLResponse)
async def index() -> HTMLResponse:
    index_path = STATIC_DIR / "index.html"
    if index_path.is_file():
        return HTMLResponse(index_path.read_text(encoding="utf-8"))
    return HTMLResponse("<h1>Mac 3D Service</h1><p>POST /v1/image-to-3d</p>")


@app.get("/health")
async def health(settings: Settings = Depends(get_settings)) -> dict:
    backends = _build_backends(settings)
    default_name = settings.default_backend
    backend_status = {}
    for name, backend in backends.items():
        if name == default_name or name == "mock":
            backend_status[name] = await backend.health()
    return {
        "status": "ok",
        "default_backend": default_name,
        "auth_enabled": bool(settings.api_key),
        "backends": backend_status,
    }


@app.post("/v1/image-to-3d", dependencies=[Depends(_verify_auth)])
async def image_to_3d(
    request: Request,
    settings: Settings = Depends(get_settings),
) -> Response:
    content_type = request.headers.get("content-type", "")
    filename = "model.png"
    texture = True
    resolution = 256
    seed: Optional[int] = None
    backend_name = settings.default_backend
    response_format = "glb"
    raw_image_bytes: bytes

    if "application/json" in content_type:
        body = await request.json()
        b64_img = body.get("image_base64") or body.get("image")
        if not b64_img:
            raise HTTPException(status_code=400, detail="Missing 'image_base64' in JSON body")
        if "," in b64_img and b64_img.startswith("data:"):
            b64_img = b64_img.split(",", 1)[1]
        try:
            raw_image_bytes = base64.b64decode(b64_img)
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"Invalid base64 image: {exc}")
        filename = body.get("filename", filename)
        texture = bool(body.get("texture", True))
        resolution = int(body.get("resolution", 256))
        seed = body.get("seed")
        backend_name = body.get("backend") or backend_name
        response_format = body.get("response_format", "glb")
    else:
        form = await request.form()
        upload = form.get("image")
        if upload is None or not hasattr(upload, "read"):
            raise HTTPException(status_code=400, detail="Missing 'image' file in form-data")
        raw_image_bytes = await upload.read()
        filename = getattr(upload, "filename", None) or filename
        if "texture" in form:
            texture = str(form["texture"]).lower() in ("1", "true", "yes", "on")
        if "resolution" in form:
            resolution = int(form["resolution"])
        if "seed" in form and str(form["seed"]).strip():
            seed = int(form["seed"])
        if "backend" in form and str(form["backend"]).strip():
            backend_name = str(form["backend"]).strip()
        if "response_format" in form and str(form["response_format"]).strip():
            response_format = str(form["response_format"]).strip()

    backends = _build_backends(settings)
    if backend_name not in backends:
        raise HTTPException(
            status_code=400,
            detail=f"Unknown backend '{backend_name}'. Available: {list(backends.keys())}",
        )

    png_bytes = _validate_and_normalize_image(raw_image_bytes, settings.max_image_bytes)
    options = GenerationOptions(
        texture=texture,
        resolution=resolution,
        seed=seed,
        filename=filename,
    )

    async with _generation_lock:
        try:
            result = await backends[backend_name].generate_glb(png_bytes, options)
        except Exception as exc:
            raise HTTPException(status_code=502, detail=f"3D generation failed: {exc}")

    stem = os.path.splitext(os.path.basename(filename))[0] or "model"
    out_name = f"{stem}.glb"

    if response_format == "json":
        return JSONResponse(
            {
                "filename": out_name,
                "backend": result.backend,
                "elapsed_seconds": result.elapsed_seconds,
                "size_bytes": len(result.glb_bytes),
                "glb_base64": base64.b64encode(result.glb_bytes).decode("ascii"),
            }
        )

    return Response(
        content=result.glb_bytes,
        media_type="model/gltf-binary",
        headers={
            "Content-Disposition": f'attachment; filename="{out_name}"',
            "X-Backend": result.backend,
            "X-Elapsed-Seconds": str(result.elapsed_seconds),
        },
    )
