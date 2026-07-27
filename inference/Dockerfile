FROM python:3.11-slim

# libsndfile is needed by soundfile/librosa at runtime.
RUN apt-get update && apt-get install -y --no-install-recommends libsndfile1 ffmpeg \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# Checkpoint cache lives here; mount a named volume at this path in compose.
ENV HF_HOME=/hf-cache

EXPOSE 8000
CMD ["uvicorn", "app:app", "--host", "0.0.0.0", "--port", "8000"]
