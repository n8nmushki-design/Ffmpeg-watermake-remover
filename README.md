# Ffmpeg-watermake-remover
# FFmpeg Delogo Watermark Remover API

Minimal, open-source FastAPI service that removes **static rectangular watermarks** from videos using FFmpeg's `delogo` filter.

Optimized for **~1 minute videos** on **Render free tier** (512 MB RAM / limited CPU).

Perfect for use with **n8n HTTP Request node**.

## Features

- Very lightweight (no AI models)
- Audio is copied (no re-encode → faster + better quality)
- Fast encode presets (`veryfast` / `ultrafast`)
- Clean HTTP API for automation (n8n, Make, etc.)
- Works with mp4, mov, mkv, webm, etc.

## Quick Deploy on Render (Free Tier)

1. Push this folder to a GitHub repository.
2. Go to [Render Dashboard](https://dashboard.render.com) → **New +** → **Web Service**.
3. Connect the repository.
4. Settings:
   - **Runtime**: Docker
   - **Instance Type**: Free
   - **Region**: Choose closest to you
5. Click **Create Web Service**.

Render will build the Docker image (includes FFmpeg) and give you a public URL like:
`https://your-service-name.onrender.com`

### Important notes for free tier
- First request after 15 min of inactivity has a cold start (30–60 s).
- Keep videos ≤ 1–1.5 minutes and preferably ≤ 1080p for best results.
- Set a long timeout in n8n (5–10 minutes recommended).

## API Endpoints

### `GET /health`
Health check (also verifies FFmpeg is available).

### `POST /remove-watermark`
Main endpoint.

**Form fields (multipart/form-data):**

| Field   | Type   | Required | Description                                      | Example |
|---------|--------|----------|--------------------------------------------------|---------|
| video   | file   | Yes      | Input video                                      | -       |
| x       | int    | Yes      | X of top-left corner of watermark                | 20      |
| y       | int    | Yes      | Y of top-left corner of watermark                | 20      |
| w       | int    | Yes      | Width of watermark rectangle                     | 180     |
| h       | int    | Yes      | Height of watermark rectangle                    | 60      |
| band    | int    | No       | Soft edge blending (default 10)                  | 10      |
| preset  | string | No       | ultrafast / veryfast / faster / fast / medium    | veryfast|
| crf     | int    | No       | Quality 18-28 (default 23). Lower = better       | 23      |

**Response:** The cleaned video file (`video/mp4`).

## Using with n8n HTTP Request node

1. **Method**: POST
2. **URL**: `https://your-service.onrender.com/remove-watermark`
3. **Body Content Type**: Form-Data / Multipart
4. **Body Parameters**:
   - `video` → Binary (from previous node, e.g. Read Binary File or HTTP Request that downloaded the video)
   - `x` → Number (e.g. 20)
   - `y` → Number (e.g. 20)
   - `w` → Number (e.g. 180)
   - `h` → Number (e.g. 60)
   - (optional) `preset` → `veryfast`
   - (optional) `band` → `10`
5. **Options → Timeout**: 300000–600000 ms (5–10 minutes)
6. **Response**: Binary (the cleaned video)

Tip: Put a simple "Keep Alive" workflow that hits `/health` every 10–14 minutes if you want to reduce cold starts.

## Local testing

```bash
# With Docker
docker build -t delogo-api .
docker run -p 8000:8000 delogo-api

# Or without Docker (requires ffmpeg installed)
pip install -r requirements.txt
uvicorn main:app --reload
```

Then open http://localhost:8000/docs for interactive Swagger UI.

## Example curl

```bash
curl -X POST "http://localhost:8000/remove-watermark" \
  -F "video=@input.mp4" \
  -F "x=20" \
  -F "y=20" \
  -F "w=180" \
  -F "h=60" \
  -F "preset=veryfast" \
  --output cleaned.mp4
```

## Limitations

- Only works well for **static rectangular** watermarks.
- Free tier is slow for high-resolution or longer videos.
- No automatic watermark detection (you must supply x,y,w,h).

## License

MIT – free to use, modify, and deploy.
