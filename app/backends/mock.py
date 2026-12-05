import json
import struct
import time

from app.backends.base import Base3DBackend, GenerationOptions, GenerationResult


def build_minimal_glb() -> bytes:
    """Build a valid minimal binary glTF 2.0 (.glb) containing a single triangle."""
    # 3 vertices (float32 x 3) = 36 bytes
    positions = struct.pack(
        "<9f",
        0.0, 0.5, 0.0,
        -0.5, -0.5, 0.0,
        0.5, -0.5, 0.0,
    )
    # Pad BIN chunk to 4-byte boundary
    bin_pad = (4 - (len(positions) % 4)) % 4
    bin_chunk_data = positions + (b"\x00" * bin_pad)

    gltf_json = {
        "asset": {"version": "2.0", "generator": "mac-3d-service-mock"},
        "scene": 0,
        "scenes": [{"nodes": [0]}],
        "nodes": [{"mesh": 0, "name": "MockTriangle"}],
        "meshes": [
            {
                "primitives": [
                    {
                        "attributes": {"POSITION": 0},
                        "mode": 4,
                    }
                ]
            }
        ],
        "buffers": [{"byteLength": len(positions)}],
        "bufferViews": [
            {
                "buffer": 0,
                "byteOffset": 0,
                "byteLength": len(positions),
                "target": 34962,
            }
        ],
        "accessors": [
            {
                "bufferView": 0,
                "componentType": 5126,
                "count": 3,
                "type": "VEC3",
                "min": [-0.5, -0.5, 0.0],
                "max": [0.5, 0.5, 0.0],
            }
        ],
    }
    json_bytes = json.dumps(gltf_json, separators=(",", ":")).encode("utf-8")
    json_pad = (4 - (len(json_bytes) % 4)) % 4
    json_chunk_data = json_bytes + (b" " * json_pad)

    total_length = 12 + 8 + len(json_chunk_data) + 8 + len(bin_chunk_data)
    header = struct.pack("<3I", 0x46546C67, 2, total_length)  # "glTF", version 2
    json_header = struct.pack("<2I", len(json_chunk_data), 0x4E4F534A)  # "JSON"
    bin_header = struct.pack("<2I", len(bin_chunk_data), 0x004E4942)  # "BIN\0"
    return header + json_header + json_chunk_data + bin_header + bin_chunk_data


class MockBackend(Base3DBackend):
    """Test backend that returns a valid minimal .glb without requiring ML weights."""

    name = "mock"

    async def health(self) -> dict:
        return {"status": "ok", "mode": "mock"}

    async def generate_glb(self, image_bytes: bytes, options: GenerationOptions) -> GenerationResult:
        start = time.perf_counter()
        glb = build_minimal_glb()
        return GenerationResult(
            glb_bytes=glb,
            backend=self.name,
            elapsed_seconds=round(time.perf_counter() - start, 4),
        )
