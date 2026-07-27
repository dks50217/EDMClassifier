# EDM Subgenre Classifier

[中文](README.md)

Upload an audio track, get a ranked list of EDM subgenres with confidence
scores. Classification is **zero-shot** with a pre-trained
[CLAP](https://huggingface.co/laion/larger_clap_general) model — no training, no
dataset, no labelling.

> Note: the spec's first-choice checkpoint `larger_clap_music` ships a broken
> text tower under transformers 4.42 (all prompts collapse to one embedding →
> uniform scores). We use the spec's sanctioned fallback `larger_clap_general`,
> which discriminates correctly. See `inference/classifier.py`.

A .NET 10 (C# 14) Clean Architecture solution for the app, plus a Python
FastAPI service for the model. Wired together with Docker Compose.

## Run it

```bash
docker compose up
```

Then open <http://localhost:8080>. The first run downloads the CLAP checkpoint
(a few hundred MB) — the web app waits on the inference service's healthcheck,
so the page is ready only once the model is loaded. The checkpoint is cached in
a named volume, so later starts are fast.

Only `web` is exposed to the host. It reaches `inference` over the compose
network at `http://inference:8000`.

## Architecture

```
User → Blazor Server (Web)                              Python FastAPI (CLAP)
          │                                                       ▲
          │  ClassifyAudioHandler                                 │ HTTP multipart
          ▼                                                       │
      Application  ──►  Domain          Infrastructure ───────────┘
      (IInferenceService port)          (InferenceService: typed HttpClient)

Dependencies point inward only:
  Web ──► Infrastructure ──► Application ──► Domain
  Web ─────────────────────► Application            (composition root only)
```

| Project | Role |
|---|---|
| `EdmClassifier.Domain` | `GenrePrediction`, `ClassificationResult`. No dependencies. |
| `EdmClassifier.Application` | `IInferenceService` port, `ClassifyAudioHandler` use case, upload validation. Depends on Domain only. |
| `EdmClassifier.Infrastructure` | `InferenceService` — typed `HttpClient` to the Python service. Implements the port. |
| `EdmClassifier.Web` | Blazor Server upload page + composition root (DI wiring). |
| `inference/` | FastAPI + CLAP. `/classify` and `/health`. |

## Why this architecture

- **The model is isolated behind one port.** The audio-ML ecosystem lives in
  Python, so the model stays in its own service, reached through
  `IInferenceService`. Application and Domain depend on that abstraction, not on
  HTTP or Python. Swapping the transport (or the model) touches only
  Infrastructure.
- **The dependency rule is enforced by project references.** Domain references
  nothing; Application references Domain; Infrastructure references Application;
  Web references both — but only wires concrete types at the composition root
  (`Program.cs`). The tell that it's leaking would be `HttpClient` or JSON
  attributes showing up in Application or Domain — they don't.
- **The use case is unit-testable without HTTP.** `ClassifyAudioHandler` is
  tested against a fake `IInferenceService` (`tests/`), so validation and
  orchestration are verified with no network involved.
- **Why zero-shot CLAP.** CLAP embeds audio and text into a shared space.
  Classification is cosine similarity between the audio embedding and each
  genre's text-prompt embedding, softmaxed over the genre set — no training
  required. It gets coarse genres roughly right; it is not a trained
  classifier.

## Tuning

`inference/genres.yaml` is the tuning surface: each genre maps to a
natural-language prompt (CLAP responds to phrasing, not bare genre words). Keep
the set small — fine-grained subgenres aren't reliably separable zero-shot.

The inference service samples three ~10s windows (25/50/75% of the track),
averages their embeddings, then compares to the prompts — one clip would
misrepresent a track's intro/breakdown/drop.

## Tests

```bash
dotnet test
```

## Notes

- Scores are relative: softmax over a fixed genre set forces any track into some
  bucket. Adding a "not EDM" prompt to `genres.yaml` is the way to catch
  off-target uploads.
- CPU-only Torch. CLAP on a short clip is fast enough for a demo; no CUDA image.
- **Classify from a URL** (YouTube etc.): the inference service downloads the
  audio with `yt-dlp`, transcodes to mp3 via ffmpeg, then classifies. Videos
  over 15 minutes are rejected before download.

> **Disclaimer.** The URL feature is for personal, research, and educational use.
> Downloading media from third-party platforms may violate their Terms of
> Service, and downloaded content stays subject to its copyright — do not
> redistribute it. You are responsible for complying with the terms of any
> platform you point it at. This is not legal advice.

## License

[MIT](LICENSE) © dks50217.

Covers this repository's source only. The CLAP model weights
(`laion/larger_clap_general`) are downloaded at runtime and are governed by
their own license on HuggingFace, not by this repo.
