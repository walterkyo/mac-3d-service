# Mac 3D Service — Local Image-to-3D (`.glb`) for Apple Silicon & Google Antigravity

Turn any 2D image into a 3D `.glb` model locally on your **MacBook M2 Pro (16GB)** and connect it directly to **Google Antigravity** over an authenticated **Cloudflare Tunnel** (`cloudflared`).

---

## Why Hunyuan3D-2.1 via MLX (`mlx-serve`) is Recommended for Detailed 3D Models

Since you want **detailed 3D models**, here is how the two local Apple Silicon options compare on an **M2 Pro with 16GB unified memory**:

| Feature | **Hunyuan3D-2.1 via `mlx-serve` (Recommended)** | **TripoSR (PyTorch MPS Fallback)** |
| :--- | :--- | :--- |
| **Geometry Detail** | High (3.3B diffusion shape transformer, octree up to 512) | Moderate (blobby on thin/complex parts) |
| **Textures** | **Full 2K UV-mapped PBR textures** (albedo + metallic-roughness) | Vertex colors only (no UV texture maps) |
| **Memory on 16GB Mac** | Native Apple **MLX** (~12–14GB peak, fits 16GB without PyTorch MPS bloat) | ~5GB RAM |
| **Speed on M2 Pro** | ~30–90s (depending on resolution & PBR paint) | ~10–20s |
| **Output Format** | Standard `.glb` with PBR materials | Standard `.glb` (vertex-colored) |

This service supports **both**: `mlx-serve` is the default for high-detail PBR `.glb` models, and `triposr` is available as a fast draft fallback.

---

## 1. MacBook Setup (M2 Pro, 16GB)

### Step 1: Install the 3D Inference Engine (`mlx-serve`)
1. Download and install **MLX-Serve** for macOS from [mlxserve.com/3d-generation](https://mlxserve.com/3d-generation/).
2. Open MLX-Serve, go to the **3D** pane, and click to download the **Hunyuan3D-2.1 (Shape + Texture)** stack.
3. Make sure MLX-Serve's local API server is running (default: `http://127.0.0.1:11434`).

*(Optional)* If you also want the lightweight **TripoSR** fallback:
```bash
git clone https://github.com/VAST-AI-Research/TripoSR.git ~/TripoSR
pip install -r requirements-triposr.txt
```

### Step 2: Clone & Configure This Gateway Service
```bash
git clone https://github.com/walterkyo/mac-3d-service.git
cd mac-3d-service

python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

cp .env.example .env
```
Edit `.env` and set a strong secret token:
```bash
openssl rand -hex 24
```
Paste that token into `MAC_3D_API_KEY=...` in `.env`.

### Step 3: Install Cloudflare Tunnel (`cloudflared`)
```bash
brew install cloudflared
```

### Step 4: Start the Service + Tunnel
```bash
chmod +x scripts/start_mac.sh
./scripts/start_mac.sh
```
This will:
1. Start the FastAPI gateway on `http://127.0.0.1:8765` (with a built-in 3D Web UI at `/`!).
2. Start `cloudflared` and print a public HTTPS URL like:
   ```
   https://random-words-here.trycloudflare.com
   ```
   *(For a permanent URL that never changes on restart, you can use a free Cloudflare Named Tunnel with your own domain.)*

---

## 2. Connect to Google Antigravity

Because Google Antigravity runs in a cloud Linux VM, it reaches your MacBook through the `cloudflared` HTTPS URL:

1. **Allow the tunnel domain** in Antigravity (if not using Turbo mode): add `*.trycloudflare.com` (or your custom Cloudflare Tunnel domain) to your Antigravity **Allowed Hosts**.
2. **Save your credentials** in Antigravity:
   - `MAC_3D_SERVICE_URL`: e.g. `https://random-words-here.trycloudflare.com`
   - `MAC_3D_API_KEY`: the secret token from your MacBook's `.env`
3. **Ask Antigravity** in any project conversation:
   > *"Use my Mac 3D service to convert `assets/concept.png` into `assets/models/hero.glb`."*

Antigravity will use the `mac-3d-generator` skill (or `client/antigravity_3d.py`) to send the 2D image to your MacBook, wait for the `.glb` to be generated on your M2 Pro, and save it directly into your project workspace.

---

## API Reference

- `GET /` — Drag-and-drop Web UI with live `<model-viewer>` 3D preview.
- `GET /health` — Service & backend health check.
- `POST /v1/image-to-3d` — Requires `Authorization: Bearer <MAC_3D_API_KEY>`:
  - **Multipart form-data**: `image` (file), `texture` (`true`/`false`), `resolution` (`64`–`512`), `backend` (`mlx-serve`/`triposr`/`mock`), `response_format` (`glb`/`json`).
  - **JSON**: `{"image_base64": "...", "texture": true, "resolution": 256, "response_format": "glb"}`.
