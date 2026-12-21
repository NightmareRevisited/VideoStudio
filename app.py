import asyncio
import mimetypes
import os
import shutil
import uuid

from contextlib import asynccontextmanager
from dataclasses import dataclass
from pathlib import Path

import uvicorn
from dotenv import load_dotenv
from fastapi import (
    BackgroundTasks,
    FastAPI,
    File,
    Form,
    HTTPException,
    Request,
    UploadFile,
    status,
)
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict

from services.llm import optimize_prompt
from services.phosphene import (
    PHOSPHENE_OUTPUTS_DIR,
    generate_video,
    wait_for_video,
)

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent
WEBROOT_DIR = BASE_DIR / "webroot"
UPLOAD_DIR = Path(
    os.getenv("VIDEO_STUDIO_UPLOAD_DIR", str(BASE_DIR / "uploads"))
).expanduser()

ALLOWED_DURATIONS = {3, 5, 7}
ALLOWED_RESOLUTIONS = {
    "640x384",
    "768x448",
    "1024x576",
    "384x640",
    "448x768",
    "576x1024",
}
ALLOWED_IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}


@dataclass
class Task:
    id: str
    status: str = "queued"
    message: str = "排队中..."
    enhanced_prompt: str | None = None
    job_id: str | None = None
    output_path: str | None = None
    error: str | None = None


class TaskResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    status: str
    message: str
    enhanced_prompt: str | None = None
    job_id: str | None = None
    error: str | None = None


tasks: dict[str, Task] = {}


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.pipeline_lock = asyncio.Lock()
    yield


app = FastAPI(
    title="Local AI Video Studio",
    root_path=os.getenv("VIDEO_STUDIO_ROOT_PATH", ""),
    lifespan=lifespan,
)

cors_origins = [
    origin.strip()
    for origin in os.getenv("VIDEO_STUDIO_CORS_ORIGINS", "").split(",")
    if origin.strip()
]
if cors_origins:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=cors_origins,
        allow_methods=["*"],
        allow_headers=["*"],
    )


async def run_pipeline(
    lock: asyncio.Lock,
    task: Task,
    image_path: Path,
    prompt: str,
    width: int,
    height: int,
    duration: int,
    seed: int,
):
    try:
        async with lock:
            task.status = "optimizing"
            task.message = "正在优化 Prompt..."

            enhanced = await asyncio.to_thread(
                optimize_prompt, prompt, duration=duration
            )
            task.enhanced_prompt = enhanced

            task.status = "submitting"
            task.message = "正在提交生成任务..."

            job_id = await asyncio.to_thread(
                generate_video,
                image=image_path,
                prompt=enhanced,
                width=width,
                height=height,
                duration=duration,
                seed=seed,
            )
            task.job_id = job_id
            task.status = "generating"
            task.message = f"正在生成：{job_id}"

            output_path = await asyncio.to_thread(wait_for_video, job_id)
            task.output_path = str(output_path)
            task.status = "done"
            task.message = "生成完成"
    except Exception as exc:
        task.status = "failed"
        task.message = "生成失败"
        task.error = str(exc)


@app.get("/api/health")
async def health():
    return {"status": "ok"}


@app.post(
    "/api/tasks",
    response_model=TaskResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def create_task(
    request: Request,
    background_tasks: BackgroundTasks,
    image: UploadFile = File(...),
    prompt: str = Form(...),
    duration: int = Form(5),
    resolution: str = Form("768x448"),
    seed: int = Form(-1),
):
    prompt = prompt.strip()
    if not prompt:
        raise HTTPException(status_code=422, detail="Prompt 不能为空")
    if duration not in ALLOWED_DURATIONS:
        raise HTTPException(status_code=422, detail=f"不支持的时长: {duration}")
    if resolution not in ALLOWED_RESOLUTIONS:
        raise HTTPException(status_code=422, detail=f"不支持的分辨率: {resolution}")

    suffix = Path(image.filename or "").suffix.lower()
    if suffix not in ALLOWED_IMAGE_SUFFIXES:
        raise HTTPException(
            status_code=422, detail="仅支持 jpg / png / webp / bmp 图片"
        )

    width, height = map(int, resolution.split("x"))

    task_id = uuid.uuid4().hex
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    image_path = UPLOAD_DIR / f"{task_id}{suffix}"

    try:
        with image_path.open("wb") as output:
            await asyncio.to_thread(shutil.copyfileobj, image.file, output)
    finally:
        await image.close()

    if image_path.stat().st_size == 0:
        image_path.unlink(missing_ok=True)
        raise HTTPException(status_code=422, detail="图片文件为空")

    task = Task(id=task_id)
    tasks[task_id] = task
    background_tasks.add_task(
        run_pipeline,
        request.app.state.pipeline_lock,
        task,
        image_path,
        prompt,
        width,
        height,
        duration,
        seed,
    )
    return task


@app.get("/api/tasks/{task_id}", response_model=TaskResponse)
async def get_task(task_id: str):
    task = tasks.get(task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="任务不存在")
    return task


@app.get("/api/tasks/{task_id}/video")
async def get_task_video(task_id: str):
    task = tasks.get(task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="任务不存在")
    if not task.output_path:
        raise HTTPException(status_code=404, detail="视频尚未生成")

    outputs_dir = PHOSPHENE_OUTPUTS_DIR.expanduser().resolve()
    video_path = Path(task.output_path).expanduser().resolve()
    if not video_path.is_relative_to(outputs_dir):
        raise HTTPException(status_code=403, detail="视频路径不在输出目录中")
    if not video_path.is_file():
        raise HTTPException(status_code=404, detail="视频文件不存在")

    media_type = mimetypes.guess_type(video_path.name)[0] or "video/mp4"
    return FileResponse(video_path, media_type=media_type)


app.mount("/", StaticFiles(directory=WEBROOT_DIR, html=True), name="webroot")


if __name__ == "__main__":
    uvicorn.run(
        app,
        host=os.getenv("VIDEO_STUDIO_HOST", "0.0.0.0"),
        port=int(os.getenv("VIDEO_STUDIO_PORT", "7860")),
    )
