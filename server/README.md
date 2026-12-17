# lidar-vlm API

Upload + real LiDAR pipeline + chat service for the `/playground/lidar-vlm/` page.
Python 3.13 (`python:3.13-slim`, matching the Dockerfile), FastAPI, Uvicorn. No database, no persistence.

Accepts LAS/LAZ tiles up to `MAX_UPLOAD_MB` (default **1000**), stores them in
chunks, validates the `LASF` header, then runs the ported reference pipeline:
streaming adaptive-voxel downsampling → CSF ground → top-view raster (capped)
→ SAM ViT-B INT8 segmentation → segmented LAZ → tile facts. Chat answers fact
questions with Flan-T5-base INT8 from computed tile facts; BLIP-base INT8
captions load lazily only for describe/caption requests.

## Layout

| File | Purpose |
| --- | --- |
| `app/main.py` | FastAPI app, CORS, JSON error shape. |
| `app/routes.py` | Upload, job polling, `chat/warm`, `/ask` endpoints. |
| `app/config.py` | Environment settings (all defaults live here). |
| `app/models/api.py` | Pydantic request/response models. |
| `app/models/job.py` | In-memory `Job` model. |
| `app/store.py` | Job store, chunk writes, assembly, validation. |
| `app/las.py` | LAS magic and point-count reads. |
| `app/pipeline.py` | Streaming read → views → CSF → raster → SAM → segmented LAZ → render. |
| `app/pipeline.py` (reader section) | Streaming LAS reader (`read_voxel_cloud`) + adaptive voxel ladder — no separate `voxel.py`. |
| `app/segment_lidar/` | Vendored SAM/CSF/top-view helpers (see license note in `__init__.py`). |
| `app/samload.py` | SAM ViT-B loader (dynamic INT8 on CPU, checkpoint download fallback). |
| `app/runtime.py` | One-model-at-a-time holder: at most one of SAM / Flan / BLIP resident. |
| `app/chat.py`, `app/caption.py` | Flan-T5-base INT8 reader; lazy BLIP-base INT8 captioner. |
| `app/meta.py`, `app/prompt.py`, `app/answer.py` | Tile facts → facts prompt → short answer. |
| `eval/run_flan_eval.py` | INT8 fact-set eval vs reference baselines (writes JSON under `eval/`). |

## Run locally

Local installs need torch first (same as the Dockerfile), because
`requirements.txt` stays index-free. Use the CUDA wheel if you have a local
GPU, the CPU wheel otherwise — device `auto` picks at runtime:

```bash
cd server
python -m venv .venv
.venv/Scripts/activate        # Windows
# source .venv/bin/activate   # macOS / Linux
pip install torch torchvision --index-url https://download.pytorch.org/whl/cu126
# CPU-only: pip install torch torchvision --index-url https://download.pytorch.org/whl/cpu
pip install -r requirements.txt
uvicorn app.main:app --host 127.0.0.1 --port 7860 --reload
```

Check it:

```bash
curl http://127.0.0.1:7860/health
# {"status":"ok"}
```

The Astro page defaults to `http://127.0.0.1:7860`, so `pnpm dev` plus this
server is enough. First SAM job downloads the ViT-B checkpoint (~375 MB from
Meta's official segment-anything CDN — `facebook/sam-vit-base` on the Hub holds
transformers-format weights only, no `.pth`); first chat-open downloads
Flan-T5-base. Nothing is committed.

## Configuration

Copy `.env.example` and export the variables you need. The service reads them
from the environment; it does not load `.env` itself.

| Variable | Default | Meaning |
| --- | --- | --- |
| `PORT` | `7860` | Listen port (Docker CMD uses it). |
| `MAX_UPLOAD_MB` | `1000` | Hard upload cap; init-time `413` over this. |
| `CHUNK_MB` | `8` | Chunk size advertised to the browser. |
| `DATA_DIR` | `./data` (Docker: `/app/data`) | Scratch directory (ephemeral is fine). |
| `ALLOWED_ORIGINS` | `http://localhost:4321,http://127.0.0.1:4321` | Comma-separated CORS origins. |
| `VIEW_MAX_POINTS` | `250000` | Point cap for browser view payloads. |
| `MAX_POINTS` | `2000000` | Voxel ladder escalates until downsampled count fits. |
| `MAX_RASTER_PX` | `2048` | Raster resolution = `max(0.3, longest_extent / MAX_RASTER_PX)`. |
| `SAM_CHECKPOINT` | `./weights/sam_vit_b_01ec64.pth` (Docker: `/app/weights/sam_vit_b_01ec64.pth`) | ViT-B checkpoint path; downloaded when missing. |
| `SAM_DEVICE` | `auto` | `auto` = CUDA when available else CPU; INT8 on CPU path. |
| `MODEL_DEVICE` | `auto` | Flan/BLIP device: `auto` = CUDA when available else CPU (INT8 on CPU). Docker image ships CUDA torch (cu126): on a GPU Space tier SAM/chat run on GPU in FP32; on CPU-only Spaces they fall back to CPU INT8 automatically. |
| `SAM_HF_REPO` | unset (official Meta CDN) | Optional Hub repo override holding a root-level `sam_vit_b_01ec64.pth`. |
| `TEXT_MODEL` | `google/flan-t5-base` | Chat reader model (dynamic INT8 on CPU). |
| `CAPTION_MODEL` | `Salesforce/blip-image-captioning-base` | Lazy caption model (dynamic INT8 on CPU). |

## Model lifecycle

One learned model resident at a time (`app/runtime.py` lock-guarded holder):

- Pipeline `segment` stage loads SAM ViT-B INT8, segments, then **unloads in a
  `finally`** (refs dropped, `gc.collect()`, CUDA cache cleared).
- `POST /jobs/{id}/chat/warm` loads Flan-T5-base INT8 only when the chat window
  opens (idempotent; `409` before the job is `done` or while SAM is busy). Warm
  is **blocking**: it returns `{status: "ready"}` only after the load finishes.
- Plain fact questions never load BLIP. A caption request (`caption: true` or a
  describe-like question) loads BLIP INT8, captions (masked to the segment when
  `segment_id` is given), unloads BLIP, then loads Flan and answers.
- Loading any model unloads the other two. Space sleep/disk wipe loses all
  downloaded weights and jobs — next warm/job re-downloads. That is fine here.

### Blocking-warm timeout risk (checked 2026-12-17)

Hugging Face's official Spaces docs publish **no per-request/ingress timeout**
for Docker Spaces — only `startup_duration_timeout` (default 30 min, Space
startup, not requests; see the Spaces configuration reference). Community
reports of ~60 s cutoffs are old, Gradio-queue-era, and not documented for
Docker Spaces, so they are inconclusive. Blocking warm therefore stays, with
two mitigations:

1. Chunked upload sends the 1000 MB cap as many small chunk requests, never
   one long request.
2. Use `preload_from_hub` (below) so Flan weights are fetched at Space build
   time; first warm then only loads + INT8-quantizes (~seconds), not downloads.

Residual risk: if a live Space ever shows a gateway timeout on warm, switch
warm to `202` + `GET /jobs/{id}/chat/status` polling (routes + frontend) —
recorded here as the pre-planned fallback, not implemented.

## Latency warning (read before pushing to a Space)

Measured on the dev host for a cropped tile (328,963 pts) at
`points_per_side=64` on a ≤2048px raster (`MAX_RASTER_PX` default):
the SAM segment stage took **482.5s**, whole job **493.1s**. On a 2-vCPU
Hugging Face Space expect ≫15 min/tile — likely far worse. Reducing
`points_per_side` and/or the raster cap for CPU is an explicit pre-push
decision, not yet taken (no parameter changes ship with this warning).
Keep tiles small until that decision is made; jobs run one at a time
(queued jobs hold `stage="queued"`), so a second upload waits, it does
not run concurrently.

## API

| Method | Path | Body | Returns |
| --- | --- | --- | --- |
| `GET` | `/health` | — | `{ "status": "ok" }` |
| `POST` | `/upload/init` | `{ "filename", "size" }` | `{ "job_id", "chunk_size", "max_bytes" }` |
| `POST` | `/upload/chunk/{job}/{n}` | raw bytes | `{ "received", "chunk" }` |
| `POST` | `/upload/complete` | `{ "job_id" }` | `{ "job_id", "status": "queued" }` |
| `GET` | `/jobs/{job}` | — | job status (`stage/progress/done/points`) |
| `POST` | `/jobs/{id}/chat/warm` | — | `{ "status": "ready" }` (`404`/`409` errors) |
| `POST` | `/jobs/{id}/ask` | `{ "question", "segment_id"?, "caption"? }` | `{ "answer", "segment_id", "caption" }` (`422` unknown segment/empty question, `409` not done/busy) |

Errors always use the same shape: `{ "error": "message" }`.

## Docker

```bash
cd server
docker build -t lidar-vlm-api .
docker run --rm -p 7860:7860 -e ALLOWED_ORIGINS=http://localhost:4321 lidar-vlm-api
```

Image is `python:3.13-slim` (glibc — torch and other wheels need it; musl
alpine bases cannot install them), installs CUDA torch (cu126) before
`requirements.txt`, runs as uid 1000, creates `/app/data` and
`/app/weights`, and listens on `:7860` (`PORT` overridable). On a GPU Space
tier SAM/chat run on the GPU (FP32); on CPU Basic they fall back to the CPU
INT8 paths automatically — no code change.

## Deploy to Hugging Face (Docker Space)

1. Create a **Docker** Space. Push the contents of this `server/` folder to the
   Space repository root (`Dockerfile`, `requirements.txt`, `app/`, …).
2. The Space root `README.md` needs YAML frontmatter, e.g.:

   ```yaml
   ---
   title: lidar-vlm-api
   sdk: docker
   app_port: 7860
   preload_from_hub:
     - google/flan-t5-base
   ---
   ```

   `preload_from_hub` downloads Flan at build time into the default HF cache,
   so first warm loads local files instead of downloading (see timeout risk
   above). SAM's checkpoint is not on the Hub in segment-anything `.pth`
   format; it downloads from Meta's CDN on first job. Keep this README body
   below the frontmatter.
3. In the Space settings, set variables:
   - `ALLOWED_ORIGINS` → your deployed site origin, e.g. `https://leamandeep.github.io`
   - `DATA_DIR` → `/app/data` (the image default)
   - `MAX_UPLOAD_MB` → `1000` (optional, this is the default)
4. Build the site with `PUBLIC_LIDAR_API=https://<owner>-<space>.hf.space pnpm build`.

Space disk is ephemeral, so stored tiles and downloaded weights disappear on
restart/rebuild. That is fine for this demo.

## Tests / eval

```bash
cd server
python -m pytest -v
python eval/run_flan_eval.py --laz <segmented.laz> --baseline <reference results_*.json>
```
