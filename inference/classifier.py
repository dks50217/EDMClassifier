"""Zero-shot EDM subgenre classification with CLAP.

Averages three ~10s window embeddings (25/50/75% of the track) before
comparing to the genre text prompts, then softmaxes over the genre set.
"""
from pathlib import Path

import librosa
import numpy as np
import torch
import yaml
from transformers import ClapModel, ClapProcessor

# laion/larger_clap_music ships a broken text tower in transformers 4.42 — every
# prompt collapses to ~the same embedding, so scores come out uniform. The spec's
# sanctioned fallback discriminates correctly (verified: sine tone vs noise → 100%).
MODEL_ID = "laion/larger_clap_general"
SAMPLE_RATE = 48_000  # CLAP's expected rate
WINDOW_SECONDS = 10
WINDOW_POSITIONS = (0.25, 0.50, 0.75)
MAX_DURATION_SECONDS = 15 * 60


class BadAudio(Exception):
    """Raised for unreadable / too-long / non-audio input."""


class Classifier:
    def __init__(self, genres_path: str | Path):
        data = yaml.safe_load(Path(genres_path).read_text(encoding="utf-8"))
        self.labels = list(data["genres"].keys())
        self.prompts = [data["genres"][label] for label in self.labels]

        self.model = ClapModel.from_pretrained(MODEL_ID)
        self.model.eval()
        self.processor = ClapProcessor.from_pretrained(MODEL_ID)

        # Text prompts never change -> embed once at startup.
        with torch.no_grad():
            text_inputs = self.processor(text=self.prompts, return_tensors="pt", padding=True)
            text_emb = self.model.get_text_features(**text_inputs)
        self.text_emb = torch.nn.functional.normalize(text_emb, dim=-1)

    def classify(self, audio_bytes: bytes):
        audio = self._load(audio_bytes)
        windows = self._windows(audio)

        with torch.no_grad():
            audio_inputs = self.processor(
                audios=windows, sampling_rate=SAMPLE_RATE, return_tensors="pt"
            )
            audio_emb = self.model.get_audio_features(**audio_inputs)  # (n_windows, d)
        audio_emb = torch.nn.functional.normalize(audio_emb, dim=-1)
        avg_emb = torch.nn.functional.normalize(audio_emb.mean(dim=0, keepdim=True), dim=-1)

        # Cosine similarity (both normalized) scaled by the model's logit temperature.
        logit_scale = self.model.logit_scale_a.exp()
        logits = logit_scale * avg_emb @ self.text_emb.t()  # (1, n_labels)
        scores = torch.softmax(logits, dim=-1).squeeze(0).tolist()

        ranked = sorted(zip(self.labels, scores, strict=True), key=lambda x: x[1], reverse=True)
        return {
            "top": ranked[0][0],
            "predictions": [{"label": lbl, "score": float(s)} for lbl, s in ranked],
        }

    def _load(self, audio_bytes: bytes) -> np.ndarray:
        import io

        try:
            audio, _ = librosa.load(io.BytesIO(audio_bytes), sr=SAMPLE_RATE, mono=True)
        except Exception as e:  # librosa/soundfile raise a zoo of errors
            raise BadAudio(f"could not decode audio: {e}") from e
        if audio.size == 0:
            raise BadAudio("empty audio")
        if audio.size / SAMPLE_RATE > MAX_DURATION_SECONDS:
            raise BadAudio("audio longer than 15 minutes")
        return audio

    def _windows(self, audio: np.ndarray) -> list[np.ndarray]:
        win = WINDOW_SECONDS * SAMPLE_RATE
        # Short clip: one window covering the whole thing.
        if audio.size <= win:
            return [audio]
        out = []
        for pos in WINDOW_POSITIONS:
            center = int(audio.size * pos)
            start = max(0, min(center - win // 2, audio.size - win))
            out.append(audio[start : start + win])
        return out
