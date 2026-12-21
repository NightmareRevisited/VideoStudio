# Project Instructions

## Scope
Applies repo-wide. Local AI Video Studio: FastAPI backend + Vue 3 frontend (no frontend build step).

## Commands
- Install/sync deps: `uv sync`
- Run server: `uv run python app.py` (default `0.0.0.0:7860`)
- Syntax check: `uv run python -m py_compile app.py services/llm.py services/phosphene.py`
- Tests: none configured; verify API changes with mocked `optimize_prompt` / `generate_video` / `wait_for_video` and `TestClient`, or run the server and curl endpoints.

## Architecture
- `app.py`: FastAPI routes, `Task`/`TaskResponse`, in-memory `tasks` dict, `run_pipeline` background task. Serializes pipeline runs via `app.state.pipeline_lock` (created in lifespan). Mounts `webroot/` at `/` after API routes.
- `services/llm.py`: `optimize_prompt(prompt, duration)` calls DeepSeek via OpenAI-compatible client; client is lazy so missing `DEEPSEEK_API_KEY` fails only at call time.
- `services/phosphene.py`: `generate_video(...)`, `wait_for_video(job_id, timeout=7200)` polls `/status` every 15s; `PHOSPHENE_OUTPUTS_DIR` defines allowed video dir.
- `webroot/`: `index.html`, `app.js`, `styles.css`, `vendor/vue.global.prod.js` (Vue 3.5.48, no CDN/Node). Frontend polls task status every 1s.
- `src/videopipeline/`: packaging stub only; not the runtime entrypoint.

## API Contract
- `POST /api/tasks` (multipart): `image`, `prompt`, `duration` in {3, 5, 7}, `resolution` in `ALLOWED_RESOLUTIONS`, `seed`. Returns `202` with `{id, status, message, enhanced_prompt, job_id, error}`.
- `GET /api/tasks/{task_id}`: current task state. Status flow: `queued` → `optimizing` → `submitting` → `generating` → `done` / `failed`.
- `GET /api/tasks/{task_id}/video`: `FileResponse`; rejects paths outside `PHOSPHENE_OUTPUTS_DIR` with 403.
- `GET /api/health`.

## Constraints
- Frontend calls API with relative paths (`api/...`) so deployment under `/video_studio/` reverse proxy works; keep it that way.
- Keep allowed durations/resolutions in sync between `app.py` and `webroot/app.js` (duplicated lists).
- Keep video path containment check when touching video serving.
- Blocking service functions called from async code must use `asyncio.to_thread`.
- Uploaded images use uuid filenames under `uploads/` (gitignored); never use client-provided paths.
- Do not add a Node build step or external CDN assets without request; edit `webroot/` files directly.
- Add/remove Python deps with `uv add` / `uv remove` so `pyproject.toml` and `uv.lock` stay in sync.
- Never commit `.env` or secrets.

## Environment Variables
Loaded from `.env` via python-dotenv.
- DeepSeek: `DEEPSEEK_API_KEY` (required at call time), `DEEPSEEK_BASE_URL` (default `https://api.deepseek.com`), `DEEPSEEK_MODEL` (default `deepseek-flash`).
- Phosphene: `PHOSPHENE_URL` (default `http://127.0.0.1:8198`), `PHOSPHENE_OUTPUTS_DIR` (default `~/Library/Application Support/Phosphene/outputs`).
- Server: `VIDEO_STUDIO_HOST` (default `0.0.0.0`), `VIDEO_STUDIO_PORT` (default `7860`), `VIDEO_STUDIO_ROOT_PATH` (default empty), `VIDEO_STUDIO_CORS_ORIGINS` (comma-separated, empty = no CORS middleware), `VIDEO_STUDIO_UPLOAD_DIR` (default `./uploads`).
