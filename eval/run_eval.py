"""Run the CLAP classifier over eval/manifest.csv and emit metrics.

Calls inference/classifier.py directly -- no FastAPI layer. Writes a JSON and
a markdown rendering of the same numbers to eval/results/.

Read eval/README.md before believing any number this prints.
"""
import argparse
import csv
import hashlib
import io
import json
import statistics
import sys
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).parent
REPO = HERE.parent
sys.path.insert(0, str(REPO / "inference"))

COLLAPSE_THRESHOLD = 0.30  # mean max-softmax below this == text tower not discriminating


def sha256(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()[:16]


def excerpt_wav(path: Path, start: float, duration: float, sr: int) -> bytes:
    """Cut the manifest's excerpt and hand it back as WAV bytes.

    ponytail: re-encodes so classify() keeps its bytes-in interface. Costs a
    decode/encode round-trip per track; irrelevant next to a CLAP forward pass.
    """
    import librosa
    import soundfile as sf

    audio, _ = librosa.load(str(path), sr=sr, mono=True, offset=start, duration=duration)
    if audio.size == 0:  # excerpt starts past the end of a short track
        audio, _ = librosa.load(str(path), sr=sr, mono=True, duration=duration)
    if audio.size == 0:
        raise ValueError("empty after decode")
    buf = io.BytesIO()
    sf.write(buf, audio, sr, format="WAV", subtype="PCM_16")
    return buf.getvalue()


def metrics(labels, records):
    """Top-1/top-3, per-class P/R/F1, confusion matrix. No sklearn needed."""
    idx = {lab: i for i, lab in enumerate(labels)}
    n = len(labels)
    cm = [[0] * n for _ in range(n)]  # cm[true][pred]
    top1 = top3 = 0
    for r in records:
        cm[idx[r["true"]]][idx[r["ranked"][0]]] += 1
        top1 += r["ranked"][0] == r["true"]
        top3 += r["true"] in r["ranked"][:3]

    total = len(records)
    per_class = {}
    for i, lab in enumerate(labels):
        tp = cm[i][i]
        support = sum(cm[i])
        predicted = sum(cm[r][i] for r in range(n))
        prec = tp / predicted if predicted else 0.0
        rec = tp / support if support else 0.0
        f1 = 2 * prec * rec / (prec + rec) if prec + rec else 0.0
        per_class[lab] = {"precision": prec, "recall": rec, "f1": f1,
                          "support": support, "predicted": predicted}

    supports = [per_class[lab]["support"] for lab in labels]
    scores = [r["max_score"] for r in records]
    return {
        "n_tracks": total,
        "n_classes": n,
        "top1_accuracy": top1 / total if total else 0.0,
        "top3_accuracy": top3 / total if total else 0.0,
        "mean_max_softmax": statistics.fmean(scores) if scores else 0.0,
        "stdev_max_softmax": statistics.stdev(scores) if len(scores) > 1 else 0.0,
        "baseline_random": 1 / n,
        "baseline_majority": (max(supports) / total) if total else 0.0,
        "per_class": per_class,
        "confusion_matrix": {"labels": labels, "rows_true_cols_pred": cm},
    }


def render_md(meta, m, warnings):
    labels = m["confusion_matrix"]["labels"]
    out = ["# Eval run " + meta["timestamp"], ""]
    out += ["- model: `%s`" % meta["model_id"],
            "- transformers: `%s` / torch: `%s`" % (meta["transformers_version"],
                                                    meta["torch_version"]),
            "- genres: `%s` (sha256 `%s`)" % (meta["genres_path"], meta["genres_sha256"]),
            "- manifest: `%s` (sha256 `%s`)" % (meta["manifest_path"], meta["manifest_sha256"]),
            "- tracks scored: %d across %d classes" % (m["n_tracks"], m["n_classes"]), ""]
    if warnings:
        out += ["> **WARNING**"] + ["> - " + w for w in warnings] + [""]
    out += ["## Headline", "",
            "| metric | value |", "|---|---|",
            "| top-1 accuracy | %.4f |" % m["top1_accuracy"],
            "| top-3 accuracy | %.4f |" % m["top3_accuracy"],
            "| random baseline | %.4f |" % m["baseline_random"],
            "| majority-class baseline | %.4f |" % m["baseline_majority"],
            "| mean max-softmax | %.4f |" % m["mean_max_softmax"],
            "| stdev max-softmax | %.4f |" % m["stdev_max_softmax"], "",
            "## Per class", "",
            "| label | precision | recall | F1 | support | predicted |",
            "|---|---|---|---|---|---|"]
    for lab in labels:
        c = m["per_class"][lab]
        out.append("| %s | %.4f | %.4f | %.4f | %d | %d |"
                   % (lab, c["precision"], c["recall"], c["f1"], c["support"], c["predicted"]))
    out += ["", "## Confusion matrix (rows = true, cols = predicted)", "",
            "| true \\ pred | " + " | ".join(labels) + " |",
            "|---" * (len(labels) + 1) + "|"]
    for lab, row in zip(labels, m["confusion_matrix"]["rows_true_cols_pred"]):
        out.append("| **%s** | " % lab + " | ".join(str(v) for v in row) + " |")
    return "\n".join(out) + "\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model-id", default=None, help="override the CLAP checkpoint")
    ap.add_argument("--genres", default=str(REPO / "inference" / "genres.yaml"))
    ap.add_argument("--manifest", default=str(HERE / "manifest.csv"))
    ap.add_argument("--audio-dir", default=str(HERE / "audio"))
    ap.add_argument("--out-dir", default=str(HERE / "results"))
    ap.add_argument("--limit", type=int, default=0, help="score only the first N rows")
    ap.add_argument("--tag", default="", help="extra token in the output filename")
    a = ap.parse_args()

    import classifier as clf_mod
    if a.model_id:
        clf_mod.MODEL_ID = a.model_id

    import torch
    import transformers

    rows = list(csv.DictReader(open(a.manifest, encoding="utf-8")))
    if a.limit:
        rows = rows[:a.limit]
    if not rows:
        sys.exit("manifest is empty")

    print("loading " + clf_mod.MODEL_ID + " ...")
    clf = clf_mod.Classifier(a.genres)
    labels = list(clf.labels)

    records, skipped = [], []
    for i, r in enumerate(rows, 1):
        path = Path(a.audio_dir) / (r["id"] + ".mp3")
        if r["label"] not in labels:
            skipped.append((r["id"], "label %r not in genres.yaml" % r["label"]))
            continue
        if not path.exists():
            skipped.append((r["id"], "audio missing -- run fetch.py"))
            continue
        try:
            wav = excerpt_wav(path, float(r["start_seconds"]), float(r["duration_seconds"]),
                              clf_mod.SAMPLE_RATE)
            res = clf.classify(wav)
        except Exception as e:
            skipped.append((r["id"], "%s: %s" % (type(e).__name__, e)))
            continue
        ranked = [p["label"] for p in res["predictions"]]
        records.append({
            "id": r["id"], "true": r["label"], "ranked": ranked,
            "max_score": res["predictions"][0]["score"],
            "scores": {p["label"]: p["score"] for p in res["predictions"]},
        })
        mark = "OK " if ranked[0] == r["label"] else "   "
        print("[%d/%d] %s%-14s true=%-12s pred=%-12s %.3f"
              % (i, len(rows), mark, r["id"], r["label"], ranked[0],
                 res["predictions"][0]["score"]))

    if not records:
        sys.exit("nothing scored (%d skipped) -- did you run fetch.py?" % len(skipped))

    m = metrics(labels, records)
    warnings = []
    if m["mean_max_softmax"] < COLLAPSE_THRESHOLD:
        warnings.append(
            "mean max-softmax %.4f < %.2f (random floor is %.4f). The text tower is most "
            "likely collapsed -- prompts map to near-identical embeddings and the model is "
            "not discriminating. Treat the accuracy above as meaningless until this is fixed."
            % (m["mean_max_softmax"], COLLAPSE_THRESHOLD, m["baseline_random"]))
    missing = [lab for lab in labels if m["per_class"][lab]["support"] == 0]
    if missing:
        warnings.append(
            "no labelled tracks for: %s -- those classes are untested, and accuracy is over "
            "%d real classes, not %d."
            % (", ".join(missing), m["n_classes"] - len(missing), m["n_classes"]))
    if skipped:
        warnings.append("%d manifest rows were not scored (see 'skipped' in the JSON)."
                        % len(skipped))

    meta = {
        "timestamp": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "model_id": clf_mod.MODEL_ID,
        "transformers_version": transformers.__version__,
        "torch_version": torch.__version__,
        "genres_path": Path(a.genres).name,
        "genres_sha256": sha256(Path(a.genres)),
        "manifest_path": Path(a.manifest).name,
        "manifest_sha256": sha256(Path(a.manifest)),
    }
    payload = {"meta": meta, "metrics": m, "warnings": warnings,
               "skipped": [{"id": i, "reason": w} for i, w in skipped],
               "per_track": records}

    out_dir = Path(a.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = (datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "__"
            + clf_mod.MODEL_ID.replace("/", "_") + (("__" + a.tag) if a.tag else ""))
    (out_dir / (stem + ".json")).write_text(json.dumps(payload, indent=2), encoding="utf-8")
    md = render_md(meta, m, warnings)
    (out_dir / (stem + ".md")).write_text(md, encoding="utf-8")

    print("\n" + md)
    print("wrote %s.json / .md" % (out_dir / stem))


if __name__ == "__main__":
    main()
