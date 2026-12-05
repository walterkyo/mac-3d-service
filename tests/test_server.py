import base64
import io
import os
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.server import app


def _make_png_bytes() -> bytes:
    img = Image.new("RGB", (64, 64), color=(120, 180, 240))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    monkeypatch.setenv("MAC_3D_API_KEY", "test-secret-key")
    monkeypatch.setenv("DEFAULT_BACKEND", "mock")


def test_health():
    client = TestClient(app)
    resp = client.get("/health")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "ok"
    assert data["auth_enabled"] is True
    assert data["default_backend"] == "mock"


def test_auth_required():
    client = TestClient(app)
    png = _make_png_bytes()
    resp = client.post(
        "/v1/image-to-3d",
        files={"image": ("test.png", png, "image/png")},
    )
    assert resp.status_code == 401

    resp_bad = client.post(
        "/v1/image-to-3d",
        headers={"Authorization": "Bearer wrong"},
        files={"image": ("test.png", png, "image/png")},
    )
    assert resp_bad.status_code == 403


def test_multipart_upload_returns_glb():
    client = TestClient(app)
    png = _make_png_bytes()
    resp = client.post(
        "/v1/image-to-3d",
        headers={"Authorization": "Bearer test-secret-key"},
        files={"image": ("knight.png", png, "image/png")},
        data={"backend": "mock", "texture": "true", "resolution": "256"},
    )
    assert resp.status_code == 200
    assert resp.headers["content-type"] == "model/gltf-binary"
    assert 'filename="knight.glb"' in resp.headers["content-disposition"]
    assert resp.content[:4] == b"glTF"


def test_json_base64_upload_returns_json_glb():
    client = TestClient(app)
    png = _make_png_bytes()
    b64 = base64.b64encode(png).decode("ascii")
    resp = client.post(
        "/v1/image-to-3d",
        headers={"Authorization": "Bearer test-secret-key"},
        json={
            "image_base64": b64,
            "filename": "shield.png",
            "backend": "mock",
            "response_format": "json",
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["filename"] == "shield.glb"
    assert data["backend"] == "mock"
    glb_bytes = base64.b64decode(data["glb_base64"])
    assert glb_bytes[:4] == b"glTF"
