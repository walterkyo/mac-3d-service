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

    async def generate_glb(self, image_bytes: bytes, options: GenerationOptions) -> GenerationResult:
        run_py = self.triposr_dir / "run.py"
        if not run_py.is_file():
            raise RuntimeError(
                f"TripoSR not found at {self.triposr_dir}. Clone VAST-AI-Research/TripoSR first."
            )

        start = time.perf_counter()

        def _run_sync() -> bytes:
            with tempfile.TemporaryDirectory(prefix="triposr_") as tmp:
                tmp_path = Path(tmp)
                ext = Path(options.filename).suffix or ".png"
                input_img = tmp_path / f"input{ext}"
                out_dir = tmp_path / "out"
                out_dir.mkdir(parents=True, exist_ok=True)
                input_img.write_bytes(image_bytes)

                cmd = [
                    sys.executable,
                    str(run_py),
                    str(input_img),
                    "--device",
                    self.device,
                    "--output-dir",
                    str(out_dir),
                    "--model-save-format",
                    "glb",
                ]
                proc = subprocess.run(
                    cmd,
                    cwd=str(self.triposr_dir),
                    capture_output=True,
                    text=True,
                    env={**os.environ, "PYTORCH_ENABLE_MPS_FALLBACK": "1"},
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
