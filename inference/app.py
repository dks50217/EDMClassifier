"""FastAPI wrapper around the CLAP classifier. Model loads once at startup."""
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, File, UploadFile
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
