"""FastAPI wrapper around the CLAP classifier. Model loads once at startup."""
import os
import subprocess
import tempfile
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import urlparse

from fastapi import FastAPI, File, Form, UploadFile
from fastapi.responses import JSONResponse

from classifier import BadAudio, Classifier

GENRES_PATH = Path(__file__).parent / "genres.yaml"
state: dict[str, Classifier] = {}

# /classify-url hands a user-supplied URL to a yt-dlp subprocess, so it is an
# SSRF surface. It ships disabled; the upload path is the primary interface.
# See SECURITY.md for what this does and does not defend against.
DEFAULT_ALLOWED_HOSTS = "youtube.com,youtu.be,soundcloud.com,bandcamp.com,vimeo.com"
DEFAULT_MAX_MB = 60


def url_classify_enabled() -> bool:
    return os.getenv("ENABLE_URL_CLASSIFY", "").strip().lower() in {"1", "true", "yes", "on"}


def allowed_hosts() -> set[str]:
    raw = os.getenv("URL_CLASSIFY_ALLOWED_HOSTS", DEFAULT_ALLOWED_HOSTS)
    return {h.strip().lower().strip(".") for h in raw.split(",") if h.strip(" .")}


def max_download_bytes() -> int:
    try:
        mb = int(os.getenv("URL_CLASSIFY_MAX_MB", str(DEFAULT_MAX_MB)))
    except ValueError:
        mb = DEFAULT_MAX_MB
    return max(1, mb) * 1024 * 1024


def check_url(url: str) -> str | None:
    """Pre-flight check. Returns an error message, or None if the URL passes.

    This is a necessary filter, not a sufficient one: yt-dlp resolves DNS and
    follows redirects itself, so a rebind or a redirect out of an allowlisted
    host is not caught here. The feature flag is what actually contains this.
    """
    try:
        u = urlparse(url)
    except ValueError:
        return "malformed url"
    if u.scheme not in {"http", "https"}:
        return "url must be http(s)"
    if u.username or u.password:
        return "url must not carry credentials"
    try:
        port = u.port
    except ValueError:
        return "malformed url"
    if port not in (None, 80, 443):
        return "url must use the default http(s) port"
    host = (u.hostname or "").lower().rstrip(".")
    if not host:
        return "url has no host"
    # Suffix match on a dot boundary, so "evil-youtube.com" does not pass as
    # a subdomain of "youtube.com".
    if not any(host == h or host.endswith("." + h) for h in allowed_hosts()):
        return f"host not allowed: {host}"
    return None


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
    if not url_classify_enabled():
        # 404 rather than 403: an endpoint that is off should not advertise itself.
        return JSONResponse({"error": "not found"}, status_code=404)
    problem = check_url(url)
    if problem:
        return JSONResponse({"error": problem}, status_code=400)
    try:
        audio_bytes = _download_audio(url)
        return state["clf"].classify(audio_bytes)
    except BadAudio as e:
        return JSONResponse({"error": str(e)}, status_code=400)


def _download_audio(url: str) -> bytes:
    """yt-dlp -> bestaudio to a temp file, return the bytes. Reuses the ffmpeg
    already in the image. --match-filter rejects long videos before download so
    we don't pull a 3-hour mix just to hit the 15-min classify() cap."""
    cap = max_download_bytes()
    with tempfile.TemporaryDirectory() as d:
        out = Path(d) / "audio.%(ext)s"
        try:
            subprocess.run(
                ["yt-dlp", "-f", "bestaudio", "--no-playlist",
                 "--match-filter", "duration < 900",
                 # Belt and braces against filling the disk: yt-dlp aborts on a
                 # declared size over the cap, and we re-check the file on disk
                 # because a chunked response may not declare one.
                 "--max-filesize", str(cap),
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
        if files[0].stat().st_size > cap:
            raise BadAudio(f"download exceeded the {cap // (1024 * 1024)} MB cap")
        return files[0].read_bytes()
