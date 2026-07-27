"""FastAPI wrapper around the CLAP classifier. Model loads once at startup."""
import subprocess
import tempfile
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, File, Form, UploadFile
from fastapi.responses import JSONResponse

from classifier import BadAudio, Classifier

GENRES_PATH = Path(__file__).parent / "genres.yaml"
state: dict[str, Classifier] = {}


@asynccontextmanager
async def lifespan(app: FastAPI):
    state["clf"] = Classifier(GENRES_PATH)  # downloads + loads the checkpoint once
    yield
    state.clear()


app = FastAPI(title="EDM Subgenre Classifier (CLAP)", lifespan=lifespan)


@app.get("/health")
def health():
    return {"status": "ok"} if "clf" in state else JSONResponse(
        {"status": "loading"}, status_code=503
    )


@app.post("/classify")
async def classify(file: UploadFile = File(...)):
    audio_bytes = await file.read()
    if not audio_bytes:
        return JSONResponse({"error": "empty upload"}, status_code=400)
    try:
        return state["clf"].classify(audio_bytes)
    except BadAudio as e:
        return JSONResponse({"error": str(e)}, status_code=400)


@app.post("/classify-url")
def classify_url(url: str = Form(...)):
    if not url.startswith(("http://", "https://")):
        return JSONResponse({"error": "url must be http(s)"}, status_code=400)
    try:
        audio_bytes = _download_audio(url)
    except BadAudio as e:
        return JSONResponse({"error": str(e)}, status_code=400)
    try:
        return state["clf"].classify(audio_bytes)
    except BadAudio as e:
        return JSONResponse({"error": str(e)}, status_code=400)


def _download_audio(url: str) -> bytes:
    """yt-dlp -> bestaudio to a temp file, return the bytes. Reuses the ffmpeg
    already in the image. --match-filter rejects long videos before download so
    we don't pull a 3-hour mix just to hit the 15-min classify() cap."""
    with tempfile.TemporaryDirectory() as d:
        out = Path(d) / "audio.%(ext)s"
        try:
            subprocess.run(
                ["yt-dlp", "-f", "bestaudio", "--no-playlist",
                 "--match-filter", "duration < 900",
                 # YouTube serves webm/opus, which libsndfile can't read; -x
                 # transcodes to mp3 via the image's ffmpeg (matches the upload path).
                 "-x", "--audio-format", "mp3",
                 "-o", str(out), url],
                check=True, capture_output=True, timeout=180,
            )
        except subprocess.CalledProcessError as e:
            raise BadAudio(f"download failed: {e.stderr.decode()[-300:]}") from e
        except subprocess.TimeoutExpired as e:
            raise BadAudio("download timed out") from e
        files = [p for p in Path(d).iterdir() if p.is_file()]
        if not files:
            raise BadAudio("nothing downloaded (video too long, private, or unsupported)")
        return files[0].read_bytes()
