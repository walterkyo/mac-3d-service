from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Optional


@dataclass
class GenerationOptions:
    texture: bool = True
    resolution: int = 256
    seed: Optional[int] = None
    filename: str = "model.png"


@dataclass
class GenerationResult:
    glb_bytes: bytes
    backend: str
    elapsed_seconds: float


class Base3DBackend(ABC):
    name: str

    @abstractmethod
    async def health(self) -> dict:
        """Return backend health metadata."""

    @abstractmethod
    async def generate_glb(self, image_bytes: bytes, options: GenerationOptions) -> GenerationResult:
        """Convert a 2D image into a binary .glb 3D model."""
