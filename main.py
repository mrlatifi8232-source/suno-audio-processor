
import os
import uuid
import shutil
import subprocess
import tempfile

from pathlib import Path
from fastapi import FastAPI, UploadFile, File, Form, Header, HTTPException
from fastapi.responses import FileResponse
from starlette.background import BackgroundTask

app = FastAPI(title="SHIRAZ MUSIC AI Processor", version="2.1")

MAX_SIZE = 50 * 1024 * 1024
API_KEY = os.getenv("PROCESSOR_API_KEY", "")

ALLOWED = {
    ".mp3", ".wav", ".mp4", ".m4a",
    ".aac", ".flac", ".ogg", ".webm"
}


def check_key(key):
    if not API_KEY or key != API_KEY:
        raise HTTPException(401, "Invalid API key")


@app.get("/")
async def home():
    return {
        "service": "SHIRAZ MUSIC AI",
        "status": "online",
        "version": "2.1"
    }


@app.get("/health")
async def health():
    return {"status": "ok", "version": "2.1"}


@app.post("/process")
async def process_audio(
    file: UploadFile = File(...),
    mode: str = Form("mp3"),
    x_api_key: str = Header(default="")
):
    check_key(x_api_key)

    if mode not in {"mp3", "wav", "mp4", "3d"}:
        raise HTTPException(400, "Invalid output mode")

    ext = Path(file.filename or "").suffix.lower()

    if ext not in ALLOWED:
        raise HTTPException(400, "Unsupported input format")

    workdir = tempfile.mkdtemp(prefix="shiraz_")
    input_path = os.path.join(workdir, "input" + ext)

    output_ext = "wav" if mode == "wav" else (
        "mp4" if mode == "mp4" else "mp3"
    )

    output_path = os.path.join(
        workdir,
        "output_" + uuid.uuid4().hex[:8] + "." + output_ext
    )

    try:
        data = await file.read(MAX_SIZE + 1)

        if not data:
            raise HTTPException(400, "Empty file")

        if len(data) > MAX_SIZE:
            raise HTTPException(413, "Maximum file size is 50 MB")

        with open(input_path, "wb") as f:
            f.write(data)

        if mode == "mp4":
            command = [
                "ffmpeg", "-hide_banner", "-loglevel", "error",
                "-y",
                "-f", "lavfi",
                "-i", "color=c=black:s=1280x720:r=30",
                "-i", input_path,
                "-map", "0:v:0",
                "-map", "1:a:0",
                "-c:v", "libx264",
                "-preset", "veryfast",
                "-tune", "stillimage",
                "-pix_fmt", "yuv420p",
                "-c:a", "aac",
                "-b:a", "192k",
                "-shortest",
                "-movflags", "+faststart",
                output_path
            ]

        else:
            command = [
                "ffmpeg", "-hide_banner", "-loglevel", "error",
                "-y",
                "-i", input_path,
                "-map", "0:a:0",
                "-vn"
            ]

            if mode == "3d":
                command += [
                    "-af",
                    "aformat=channel_layouts=stereo,"
                    "extrastereo=m=1.8,"
                    "aecho=0.8:0.88:60|120:0.18|0.12"
                ]

            if mode == "wav":
                command += [
                    "-c:a", "pcm_s16le",
                    "-ar", "44100",
                    output_path
                ]
            else:
                command += [
                    "-c:a", "libmp3lame",
                    "-b:a", "192k",
                    "-ar", "44100",
                    output_path
                ]

        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=240
        )

        if result.returncode != 0:
            raise HTTPException(
                422,
                "Processing failed: " + result.stderr[-1000:]
            )

        if not os.path.isfile(output_path):
            raise HTTPException(500, "Output file missing")

        if os.path.getsize(output_path) == 0:
            raise HTTPException(500, "Output file is empty")

        names = {
            "mp3": "SHIRAZ_MUSIC_AI.mp3",
            "wav": "SHIRAZ_MUSIC_AI.wav",
            "mp4": "SHIRAZ_MUSIC_AI.mp4",
            "3d": "SHIRAZ_MUSIC_AI_3D.mp3"
        }

        media = {
            "mp3": "audio/mpeg",
            "3d": "audio/mpeg",
            "wav": "audio/wav",
            "mp4": "video/mp4"
        }

        return FileResponse(
            output_path,
            media_type=media[mode],
            filename=names[mode],
            background=BackgroundTask(
                shutil.rmtree,
                workdir,
                ignore_errors=True
            )
        )

    except subprocess.TimeoutExpired:
        shutil.rmtree(workdir, ignore_errors=True)
        raise HTTPException(408, "Processing timeout")

    except HTTPException:
        shutil.rmtree(workdir, ignore_errors=True)
        raise

    except Exception as e:
        shutil.rmtree(workdir, ignore_errors=True)
        raise HTTPException(
            500,
            "Internal processing error: " + str(e)[:300]
        )

    finally:
        await file.close()
