
import os
import uuid
import shutil
import subprocess
import tempfile

from pathlib import Path
from fastapi import FastAPI, UploadFile, File, HTTPException, Header
from fastapi.responses import FileResponse
from starlette.background import BackgroundTask

app = FastAPI(
    title="Shiraz Music AI Audio Processor",
    version="1.0.0"
)

MAX_FILE_SIZE = 50 * 1024 * 1024

ALLOWED_EXTENSIONS = {
    ".mp3", ".wav", ".mp4",
    ".m4a", ".aac", ".flac", ".ogg"
}

API_KEY = os.getenv("PROCESSOR_API_KEY", "")


def check_api_key(key):
    if API_KEY and key != API_KEY:
        raise HTTPException(
            status_code=401,
            detail="Invalid API key"
        )


@app.get("/")
async def home():
    return {
        "service": "SHIRAZ MUSIC AI",
        "processor": "Audio 3D Processor",
        "version": "1.0.0",
        "status": "online"
    }


@app.get("/health")
async def health():
    return {"status": "ok"}


@app.post("/process")
async def process_audio(
    file: UploadFile = File(...),
    x_api_key: str = Header(default="")
):
    check_api_key(x_api_key)

    extension = Path(file.filename or "").suffix.lower()

    if extension not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail="Unsupported file format"
        )

    input_path = None
    output_path = None

    try:
        data = await file.read(MAX_FILE_SIZE + 1)

        if not data:
            raise HTTPException(
                status_code=400,
                detail="Empty file"
            )

        if len(data) > MAX_FILE_SIZE:
            raise HTTPException(
                status_code=413,
                detail="Maximum file size is 50 MB"
            )

        workdir = tempfile.mkdtemp(prefix="shiraz_")

        input_path = os.path.join(
            workdir,
            "input" + extension
        )

        output_path = os.path.join(
            workdir,
            "shiraz_3d_" + uuid.uuid4().hex[:8] + ".mp3"
        )

        with open(input_path, "wb") as f:
            f.write(data)

        # Stereo 3D audio processing
        audio_filter = (
            "aformat=channel_layouts=stereo,"
            "extrastereo=m=1.8:c=0.6,"
            "aecho=0.8:0.88:60|120:0.18|0.12"
        )

        command = [
            "ffmpeg",
            "-hide_banner",
            "-loglevel", "error",
            "-y",
            "-i", input_path,
            "-map", "0:a:0",
            "-vn",
            "-af", audio_filter,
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
                status_code=422,
                detail="Audio processing failed"
            )

        if not os.path.exists(output_path):
            raise HTTPException(
                status_code=500,
                detail="Output file was not created"
            )

        def cleanup():
            shutil.rmtree(workdir, ignore_errors=True)

        return FileResponse(
            output_path,
            media_type="audio/mpeg",
            filename="SHIRAZ_MUSIC_AI_3D.mp3",
            background=BackgroundTask(cleanup)
        )

    except subprocess.TimeoutExpired:
        raise HTTPException(
            status_code=408,
            detail="Processing timeout"
        )

    except HTTPException:
        if input_path:
            shutil.rmtree(
                os.path.dirname(input_path),
                ignore_errors=True
            )
        raise

    except Exception:
        if input_path:
            shutil.rmtree(
                os.path.dirname(input_path),
                ignore_errors=True
            )

        raise HTTPException(
            status_code=500,
            detail="Internal processing error"
        )

    finally:
        await file.close()
