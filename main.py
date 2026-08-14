"""
Minimal FastAPI service for removing static rectangular watermarks
using FFmpeg delogo filter. Optimized for short videos (~1 min)
on Render free tier (512MB RAM / limited CPU).

Endpoints designed for easy use with n8n HTTP Request node.
"""

import os
import uuid
import tempfile
import subprocess
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, File, UploadFile, Form, HTTPException, BackgroundTasks
from fastapi.responses import FileResponse, JSONResponse
from fastapi.middleware.cors import CORSMiddleware

app = FastAPI(
    title="FFmpeg Delogo Watermark Remover",
    description="Lightweight open-source API to remove static rectangular watermarks using FFmpeg delogo. Suitable for ~1 min videos on free tiers.",
    version="1.0.0",
)

# Allow CORS (useful if calling from browsers or other services)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# Configuration tuned for free tier
MAX_FILE_SIZE_MB = 80          # Safety limit for free tier
MAX_DURATION_SECONDS = 90      # Soft limit (~1.5 min)
TEMP_DIR = Path(tempfile.gettempdir()) / "delogo"
TEMP_DIR.mkdir(parents=True, exist_ok=True)


def run_ffmpeg(cmd: list[str], timeout: int = 300) -> None:
    """Run FFmpeg command with timeout and basic error handling."""
    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
        if result.returncode != 0:
            raise RuntimeError(f"FFmpeg failed:\n{result.stderr[-2000:]}")
    except subprocess.TimeoutExpired:
        raise RuntimeError("FFmpeg processing timed out (try a shorter video or lower resolution)")


def cleanup_files(*paths: Path) -> None:
    for p in paths:
        try:
            if p and p.exists():
                p.unlink(missing_ok=True)
        except Exception:
            pass


@app.get("/")
async def root():
    return {
        "service": "FFmpeg Delogo Watermark Remover",
        "status": "ok",
        "docs": "/docs",
        "health": "/health",
        "endpoint": "POST /remove-watermark",
    }


@app.get("/health")
async def health():
    """Simple health check for n8n / uptime monitors."""
    # Quick check that ffmpeg is available
    try:
        subprocess.run(["ffmpeg", "-version"], capture_output=True, check=True, timeout=5)
        return {"status": "healthy", "ffmpeg": "available"}
    except Exception as e:
        return JSONResponse(
            status_code=503,
            content={"status": "unhealthy", "error": str(e)},
        )


@app.post("/remove-watermark")
async def remove_watermark(
    background_tasks: BackgroundTasks,
    video: UploadFile = File(..., description="Input video file (mp4, mov, mkv, webm...)"),
    x: int = Form(..., description="X coordinate of top-left corner of watermark"),
    y: int = Form(..., description="Y coordinate of top-left corner of watermark"),
    w: int = Form(..., description="Width of the watermark rectangle"),
    h: int = Form(..., description="Height of the watermark rectangle"),
    band: int = Form(10, description="Edge blending band (default 10, higher = softer edges)"),
    preset: str = Form("veryfast", description="x264 preset: ultrafast, veryfast, faster, fast, medium"),
    crf: int = Form(23, description="Quality (18-28). Lower = better quality, larger file"),
):
    """
    Remove a static rectangular watermark using FFmpeg delogo.

    Optimized for short (~1 min) videos on limited resources.
    Returns the cleaned video as a downloadable file.
    """
    # Basic validation
    if not video.content_type or not video.content_type.startswith("video/"):
        # Some clients send application/octet-stream
        pass

    if w <= 0 or h <= 0:
        raise HTTPException(400, "w and h must be positive integers")

    if preset not in {"ultrafast", "veryfast", "faster", "fast", "medium"}:
        raise HTTPException(400, "Invalid preset")

    # Generate unique filenames
    job_id = str(uuid.uuid4())[:8]
    input_path = TEMP_DIR / f"in_{job_id}{Path(video.filename or 'video').suffix or '.mp4'}"
    output_path = TEMP_DIR / f"out_{job_id}.mp4"

    try:
        # Save uploaded file
        content = await video.read()
        size_mb = len(content) / (1024 * 1024)
        if size_mb > MAX_FILE_SIZE_MB:
            raise HTTPException(413, f"File too large ({size_mb:.1f} MB). Max {MAX_FILE_SIZE_MB} MB on free tier.")

        with open(input_path, "wb") as f:
            f.write(content)

        # Build delogo filter
        # show=0 disables the green debug rectangle
        delogo_filter = f"delogo=x={x}:y={y}:w={w}:h={h}:band={band}:show=0"

        # FFmpeg command optimized for free tier:
        # -c:a copy  → no audio re-encode (fast + preserves quality)
        # -preset veryfast / ultrafast → much faster encode
        # -movflags +faststart → better for progressive download
        cmd = [
            "ffmpeg",
            "-y",                          # overwrite
            "-i", str(input_path),
            "-vf", delogo_filter,
            "-c:v", "libx264",
            "-preset", preset,
            "-crf", str(crf),
            "-c:a", "copy",                # critical for speed
            "-movflags", "+faststart",
            "-pix_fmt", "yuv420p",         # maximum compatibility
            str(output_path),
        ]

        # Run with generous timeout (5 min)
        run_ffmpeg(cmd, timeout=300)

        if not output_path.exists() or output_path.stat().st_size == 0:
            raise RuntimeError("Output file was not created or is empty")

        # Clean input immediately
        cleanup_files(input_path)

        # Schedule output cleanup after the response is sent
        background_tasks.add_task(cleanup_files, output_path)

        return FileResponse(
            path=output_path,
            media_type="video/mp4",
            filename=f"cleaned_{job_id}.mp4",
        )

    except HTTPException:
        cleanup_files(input_path, output_path)
        raise
    except Exception as e:
        cleanup_files(input_path, output_path)
        raise HTTPException(500, detail=str(e))


# Optional: simple cleanup endpoint or periodic cleanup can be added later
@app.on_event("startup")
async def startup():
    # Ensure temp dir exists
    TEMP_DIR.mkdir(parents=True, exist_ok=True)
    # Optional: clean old files on startup
    for f in TEMP_DIR.glob("*"):
        try:
            if f.is_file() and (os.path.getmtime(f) < (os.path.getmtime(TEMP_DIR) - 3600)):
                f.unlink(missing_ok=True)
        except Exception:
            pass
