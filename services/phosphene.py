import os
import time
import requests

from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

BASE_URL = os.getenv("PHOSPHENE_URL", "http://127.0.0.1:8198")

PHOSPHENE_OUTPUTS_DIR = Path(
    os.getenv(
        "PHOSPHENE_OUTPUTS_DIR",
        str(Path.home() / "Library" / "Application Support" / "Phosphene" / "outputs"),
    )
).expanduser()


def generate_video(
    image, prompt, width=768, height=448, duration=5, quality="balanced", seed=-1
):
    image = Path(image).expanduser().resolve()

    if not image.is_file():
        raise FileNotFoundError(image)

    frames = duration * 24 + 1

    payload = {
        "engine": "h3",
        "mode": "t2v",
        # H3 uses `image` in i2v as the first frame; pass the upload as a
        # reference picture so sheets guide the subject instead of appearing.
        "h3_reference": str(image),
        "prompt": prompt,
        "width": width,
        "height": height,
        "frames": frames,
        "frame_rate": 24,
        "steps": 8,
        "quality": quality,
        "seed": seed,
        "enhance": "false",
        "temporal_mode": "native",
        "upscale": "off",
        "accel": "off",
        "h3_quality": "draft",
        "h3_length": "3s",
    }

    response = requests.post(f"{BASE_URL}/queue/add", data=payload, timeout=30)

    if not response.ok:
        print("HTTP Status:", response.status_code)
        print("Response:", response.text)
        print("Payload:", payload)

        raise RuntimeError(
            f"Phosphene API Error {response.status_code}: " f"{response.text}"
        )

    return response.json()["id"]


def wait_for_video(job_id, timeout=7200):
    deadline = time.monotonic() + timeout

    while time.monotonic() < deadline:
        response = requests.get(f"{BASE_URL}/status", timeout=30)
        response.raise_for_status()

        status = response.json()

        for job in status.get("history", []):
            if job.get("id") != job_id:
                continue

            if job["status"] == "done":
                return job["output_path"]

            if job["status"] in ("failed", "error", "cancelled", "stopped"):
                raise RuntimeError(job.get("error") or job["status"])

        time.sleep(15)

    raise TimeoutError(f"Job timeout: {job_id}")
