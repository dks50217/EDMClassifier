# Evaluation harness

Before this directory existed, the repo had no way to know whether it classified
anything correctly. The only recorded evidence was "sine tone vs noise → 100%",
which is not evidence of genre discrimination — any audio model separates a pure
tone from white noise.

This harness produces a number instead.

## Running it

Requires Python 3.11 (`inference/classifier.py` uses `X | Y` type syntax) and
`inference/requirements.txt` installed.

```bash
python eval/fetch.py                 # downloads audio into eval/audio/ (gitignored)
python eval/run_eval.py              # scores the set, writes eval/results/<ts>__<model>.{json,md}
python eval/test_metrics.py          # self-check for the metric maths (no audio needed)
```

Useful flags on `run_eval.py`:

| flag | purpose |
|---|---|
| `--model-id laion/larger_clap_music` | compare checkpoints without editing code |
| `--genres path/to/other.yaml` | compare prompt sets |
| `--limit 10` | smoke-test the loop |
| `--tag tf-latest` | distinguish runs of the same model on different deps |

`run_eval.py` imports `Classifier` from `inference/classifier.py` directly. It
does not go through FastAPI — the HTTP layer adds nothing to a measurement and
slows the loop down.

`eval/build_manifest.py` regenerates the candidate set (Free Music
Archive + Jamendo). `manifest.csv` is the **human-reviewed** result, so diff
before overwriting it.

## What the numbers mean

**top-1 accuracy** — fraction where the highest-scoring genre is the true one.
With 5 classes, random guessing gets 0.20. **A top-1 below roughly 0.35 is
statistically close to noise** and should not be described as working. Every
report also prints the random and majority-class baselines so the headline
number is never read without its floor.

**top-3 accuracy** — the true label anywhere in the top 3. With 5 classes,
random gets 0.60, so top-3 is a weak signal here. It is worth watching only for
whether the right answer is present-but-outranked.

**mean max-softmax** — the early-warning metric, and the reason it is in the
report at all. `laion/larger_clap_music` under `transformers==4.42.4` collapses:
every prompt maps to nearly the same text embedding, so all five scores come out
around 1/5 and the model is not discriminating at all. Accuracy can look
non-terrible in that state purely by chance. If mean max-softmax sits near 0.20
with a small standard deviation, the model is broken regardless of accuracy.
`run_eval.py` prints an explicit warning below 0.30.

**per-class precision / recall / F1 and the confusion matrix** — where the errors
actually go. A 5-class top-1 of 0.40 that comes from Techno absorbing every House
track is a different problem than one spread evenly.

Every result file records the model id, the `genres.yaml` hash, the manifest
hash, and the transformers/torch versions, so a number can always be traced back
to the configuration that produced it.

## The dataset

`manifest.csv` columns:

| column | meaning |
|---|---|
| `id` | stable key; also the audio filename (`eval/audio/<id>.mp3`) |
| `label` | ground truth, one of the genres in `inference/genres.yaml` |
| `source_url` | human-readable page for the track |
| `license` | the CC licence stated on that page |
| `artist`, `title` | provenance |
| `start_seconds`, `duration_seconds` | the excerpt to score — pins the measurement to a representative section rather than an intro or an ambient outro |
| `notes` | why this row is what it is |
| `audio_url` | direct audio URL for `fetch.py` |

`audio_url` is an addition to the column list in the spec. Without it `fetch.py`
would have to hardcode one source's URL structure, which breaks the moment a
label has to come from a different site — and one already does (see below).

**Sources.** House, Techno, Dubstep and Drum & Bass come from Free Music Archive
genre pages. Trance comes from Jamendo, because **FMA has no Trance genre page
at all** (checked against `/genre/Electronic/`, 2026-09-07). Rebuilding the
Trance rows therefore needs a free client id from
<https://developer.jamendo.com>:

```bash
JAMENDO_CLIENT_ID=xxxxxxxx python eval/build_manifest.py
```

Archive.org was investigated for Trance and rejected: its user-supplied subject
tags are unusable as ground truth — the same item is routinely tagged trance,
techno, house and electro at once, and the top results for a trance-only query
include DJ podcasts, "rock/trance" and "tango/trance".

**Ground-truth rule.** A track is kept only if exactly one of the five target
labels appears in its genre tags — FMA's genre chips, Jamendo's
`musicinfo.tags.genres`. Anything tagged both House and Techno is dropped rather
than assigned arbitrarily. Two tracks per artist maximum, so the set does not
become a test of whether the model recognises one producer.

### Licensing

All tracks carry an explicit Creative Commons licence, recorded per row. The
audio is downloaded locally, excerpted in memory, and scored; nothing is
redistributed and no derivative work is published, so NC and ND terms are not
engaged. **No audio is ever committed** — `eval/audio/` is gitignored.

### Review status

The label set was signed off by a human on 2026-09-07, at 67 tracks. The Trance
rows were reviewed one by one because they are the only ones not from FMA; the
other four labels were accepted on the strength of the FMA genre pages plus the
one-label-only rule, without a track-by-track listen. That is the honest
description of how much checking these labels have had.

### Known weaknesses in the set

These are stated rather than quietly corrected, because a number computed over a
set is only as good as the set.

- **Trance is the weakest label.** It is the only one not from FMA, so it is also
  the only one with a different audio distribution, and it sits at 11 tracks
  rather than 14: three rows were removed in review - a sample pack, an Ableton
  project file, and one track tagged `trance/rock` that is not Trance on a listen.
  Every remaining Trance row carrying a secondary tag (`trance/ambient`,
  `trance/disco`) was listened to and confirmed, so the label is small but it is
  the only one where a human has checked the questionable cases one by one.
- **Human review is recorded in the manifest, not in someone's head.** Confirmed
  rows say `human-confirmed <label>` in `notes`; rejected ids live in
  `REJECTED` in `build_manifest.py` so a rebuild cannot quietly put them back.
  A secondary tag is a flag for review, not a verdict — `jamendo-101898` is
  tagged `trance/ambient` and was confirmed Trance.
- **Recent FMA uploads skew toward production/library music** ("Orchestral
  Dubstep Short 04") rather than scene releases. The genre tags are still the
  uploader's own, but this is a distribution the model may find easier or harder
  than real club tracks.
- **Genre tags are uploader-supplied, on both sources.** Nobody has listened to
  these 67 tracks and confirmed the labels. The one-label-only rule removes the
  ambiguous cases; it does not make the remaining ones correct.
- **67 tracks is small.** A top-1 difference of a few points between two
  configurations is inside the noise; treat only large gaps as real.

If a label ever drops below 10 usable tracks, say so in the results rather than
padding it with weakly-matching tracks.

## Security note

`SECURITY.md` at the repo root covers the `/classify-url` endpoint and what is
and is not defended there.
