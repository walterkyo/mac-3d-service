import os
from dataclasses import dataclass
from dotenv import load_dotenv

load_dotenv()


@dataclass(frozen=True)
class Settings:
    api_key: str = os.getenv("MAC_3D_API_KEY", "")
    default_backend: str = os.getenv("DEFAULT_BACKEND", "mlx-serve")
    mlx_serve_url: str = os.getenv("MLX_SERVE_URL", "http://127.0.0.1:11434").rstrip("/")
    triposr_dir: str = os.path.expanduser(os.getenv("TRIPOSR_DIR", "~/TripoSR"))
    triposr_device: str = os.getenv("TRIPOSR_DEVICE", "mps")
    host: str = os.getenv("HOST", "127.0.0.1")
    port: int = int(os.getenv("PORT", "8765"))
    max_image_bytes: int = int(os.getenv("MAX_IMAGE_BYTES", str(20 * 1024 * 1024)))


def get_settings() -> Settings:
    return Settings(
        api_key=os.getenv("MAC_3D_API_KEY", ""),
        default_backend=os.getenv("DEFAULT_BACKEND", "mlx-serve"),
        mlx_serve_url=os.getenv("MLX_SERVE_URL", "http://127.0.0.1:11434").rstrip("/"),
        triposr_dir=os.path.expanduser(os.getenv("TRIPOSR_DIR", "~/TripoSR")),
        triposr_device=os.getenv("TRIPOSR_DEVICE", "mps"),
        host=os.getenv("HOST", "127.0.0.1"),
        port=int(os.getenv("PORT", "8765")),
        max_image_bytes=int(os.getenv("MAX_IMAGE_BYTES", str(20 * 1024 * 1024))),
    )
