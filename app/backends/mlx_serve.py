import base64
import time
import httpx

from app.backends.base import Base3DBackend, GenerationOptions, GenerationResult


class MlxServeBackend(Base3DBackend):
    """
    Adapter for local mlx-serve (Hunyuan3D-2.1 ported natively to Apple Silicon MLX).
    Produces high-detail geometry + 2K PBR textures in .glb format within 16GB unified memory.
    """

    name = "mlx-serve"

    def __init__(self, base_url: str, timeout_seconds: float = 300.0) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout_seconds = timeout_seconds

    async def health(self) -> dict:
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                resp = await client.get(f"{self.base_url}/v1/models")
                if resp.status_code < 400:
                    return {"status": "ok", "url": self.base_url}
                return {"status": "degraded", "http_status": resp.status_code, "url": self.base_url}
        except Exception as exc:
            return {"status": "unreachable", "error": str(exc), "url": self.base_url}

    async def generate_glb(self, image_bytes: bytes, options: GenerationOptions) -> GenerationResult:
        start = time.perf_counter()
        image_b64 = base64.b64encode(image_bytes).decode("ascii")

        payload: dict = {
            "image": image_b64,
            "texture": options.texture,
            "resolution": max(64, min(512, options.resolution)),
        }
        if options.seed is not None:
            payload["seed"] = options.seed

        async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
            resp = await client.post(
                f"{self.base_url}/v1/3d/generations",
                json=payload,
            )

        if resp.status_code >= 400:
            raise RuntimeError(
                f"mlx-serve returned HTTP {resp.status_code}: {resp.text[:500]}"
            )

        content_type = resp.headers.get("content-type", "")
        if "model/gltf-binary" in content_type or resp.content[:4] == b"glTF":
            glb_bytes = resp.content
        else:
            data = resp.json()
            b64_glb = (
                data.get("glb_base64")
                or data.get("glb")
                or data.get("b64_glb")
                or (
                    data.get("data", [{}])[0].get("glb_base64")
                    or data.get("data", [{}])[0].get("b64_json")
                    if isinstance(data.get("data"), list) and data["data"]
                    else None
                )
            )
            if not b64_glb:
                raise RuntimeError(
                    f"Unexpected mlx-serve response format: keys={list(data.keys())}"
                )
            if "," in b64_glb and b64_glb.startswith("data:"):
                b64_glb = b64_glb.split(",", 1)[1]
            glb_bytes = base64.b64decode(b64_glb)

        if glb_bytes[:4] != b"glTF":
            raise RuntimeError("mlx-serve output did not start with valid glTF/GLB magic header")

        return GenerationResult(
            glb_bytes=glb_bytes,
            backend=self.name,
            elapsed_seconds=round(time.perf_counter() - start, 2),
        )
