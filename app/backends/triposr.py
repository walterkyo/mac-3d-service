import asyncio
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from app.backends.base import Base3DBackend, GenerationOptions, GenerationResult


class TripoSRBackend(Base3DBackend):
    """
    Lightweight fallback backend using VAST-AI-Research/TripoSR on PyTorch MPS.
    Uses ~5GB RAM and ~10-20s on M2 Pro, outputting vertex-colored .glb meshes.
    """

    name = "triposr"

    def __init__(self, triposr_dir: str, device: str = "mps") -> None:
        self.triposr_dir = Path(triposr_dir).expanduser()
        self.device = device

    async def health(self) -> dict:
        run_py = self.triposr_dir / "run.py"
        if run_py.is_file():
            return {"status": "ok", "triposr_dir": str(self.triposr_dir), "device": self.device}
        return {
            "status": "not_installed",
            "triposr_dir": str(self.triposr_dir),
            "hint": "Clone https://github.com/VAST-AI-Research/TripoSR.git to TRIPOSR_DIR",
        }

    @staticmethod
    def _enhance_input_image(image_bytes: bytes) -> bytes:
        import io
        from PIL import Image, ImageFilter

        img = Image.open(io.BytesIO(image_bytes))
        w, h = img.size
        min_dim = min(w, h)
        if min_dim < 512:
            scale = 512 / min_dim
            img = img.resize((int(w * scale), int(h * scale)), Image.Resampling.LANCZOS)
        # Mild unsharp mask so facial features (eyes/mouth) stay crisp for DINOv2
        if img.mode == "RGBA":
            rgb = img.convert("RGB").filter(ImageFilter.UnsharpMask(radius=1.0, percent=115, threshold=2))
            rgb.putalpha(img.getchannel("A"))
            img = rgb
        else:
            img = img.convert("RGB").filter(ImageFilter.UnsharpMask(radius=1.0, percent=115, threshold=2))
        out = io.BytesIO()
        img.save(out, format="PNG")
        return out.getvalue()

    async def generate_glb(self, image_bytes: bytes, options: GenerationOptions) -> GenerationResult:
        run_py = self.triposr_dir / "run.py"
        if not run_py.is_file():
            raise RuntimeError(
                f"TripoSR not found at {self.triposr_dir}. Clone VAST-AI-Research/TripoSR first."
            )

        start = time.perf_counter()
        mc_res = max(128, min(384, options.resolution))
        enhanced_bytes = self._enhance_input_image(image_bytes)

        def _run_sync() -> bytes:
            with tempfile.TemporaryDirectory(prefix="triposr_") as tmp:
                tmp_path = Path(tmp)
                input_img = tmp_path / "input.png"
                out_dir = tmp_path / "out"
                out_dir.mkdir(parents=True, exist_ok=True)
                input_img.write_bytes(enhanced_bytes)

                env = {**os.environ, "PYTORCH_ENABLE_MPS_FALLBACK": "1"}

                # When texture=True, use --bake-texture (2048px UV atlas via xatlas+moderngl)
                # and export OBJ+MTL+PNG to a single textured .glb via trimesh.
                if options.texture:
                    bake_dir = out_dir / "baked"
                    bake_dir.mkdir(parents=True, exist_ok=True)
                    bake_cmd = [
                        sys.executable,
                        str(run_py),
                        str(input_img),
                        "--device",
                        self.device,
                        "--output-dir",
                        str(bake_dir),
                        "--mc-resolution",
                        str(mc_res),
                        "--bake-texture",
                        "--texture-resolution",
                        "2048",
                        "--model-save-format",
                        "obj",
                    ]
                    proc = subprocess.run(
                        bake_cmd,
                        cwd=str(self.triposr_dir),
                        capture_output=True,
                        text=True,
                        env=env,
                    )
                    if proc.returncode == 0:
                        obj_files = list(bake_dir.rglob("*.obj"))
                        if obj_files:
                            import trimesh

                            scene = trimesh.load(str(obj_files[0]), process=False)
                            glb_data = scene.export(file_type="glb")
                            if isinstance(glb_data, (bytes, bytearray)) and glb_data[:4] == b"glTF":
                                return bytes(glb_data)

                # Fallback (or when texture=False): direct vertex-colored .glb
                cmd = [
                    sys.executable,
                    str(run_py),
                    str(input_img),
                    "--device",
                    self.device,
                    "--output-dir",
                    str(out_dir),
                    "--mc-resolution",
                    str(mc_res),
                    "--model-save-format",
                    "glb",
                ]
                proc = subprocess.run(
                    cmd,
                    cwd=str(self.triposr_dir),
                    capture_output=True,
                    text=True,
                    env=env,
                )
                if proc.returncode != 0:
                    raise RuntimeError(
                        f"TripoSR failed (code {proc.returncode}): {proc.stderr[-800:]}"
                    )

                glb_files = list(out_dir.rglob("*.glb"))
                if not glb_files:
                    raise RuntimeError(f"TripoSR produced no .glb file in {out_dir}")
                return glb_files[0].read_bytes()

        glb_bytes = await asyncio.to_thread(_run_sync)
        return GenerationResult(
            glb_bytes=glb_bytes,
            backend=self.name,
            elapsed_seconds=round(time.perf_counter() - start, 2),
        )
