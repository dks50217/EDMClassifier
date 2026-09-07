"""Scrape Free Music Archive genre pages into eval/manifest.csv.

Ground-truth rule: a track is kept only if exactly ONE of the five target
labels appears in its FMA genre chips. A track tagged both House and Techno
is ambiguous, so it is dropped rather than assigned arbitrarily.

Re-run this to refresh the candidate set; the committed manifest.csv is the
human-reviewed result, so diff before overwriting.
"""
import argparse
import csv
import json
import re
import sys
import time
import urllib.request
from pathlib import Path

HERE = Path(__file__).parent
UA = {"User-Agent": "Mozilla/5.0 (EDMClassifier eval harness)"}

# label -> FMA genre-page slug. Trance has no genre page on FMA (verified
# 2026-09-07 against /genre/Electronic/); it has to come from elsewhere.
FMA_SLUGS = {
    "House": "House",
    "Techno": "Techno",
    "Dubstep": "Dubstep",
    "Drum & Bass": "Drum_amp_Bass",
    "Trance": None,
}
SLUG_TO_LABEL = {v: k for k, v in FMA_SLUGS.items() if v}

CC_RE = re.compile(r"creativecommons\.org/(?:licenses|publicdomain)/([a-z-]+)/([0-9.]+)")


def get(url: str) -> str:
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=45) as r:
        return r.read().decode("utf-8", "replace")


def rows_on_page(html: str):
    for seg in html.split('class="play-item')[1:]:
        m = re.search(r"data-track-info='(.*?)'", seg, re.S)
        if not m:
            continue
        info = json.loads(m.group(1))
        info["genres"] = re.findall(r'/genre/([A-Za-z0-9_%-]+)/"', seg)
        yield info


def license_of(track_url: str) -> str:
    try:
        m = CC_RE.search(get(track_url))
    except Exception:
        return ""
    if not m:
        return ""
    kind, ver = m.groups()
    return f"CC {kind.upper()} {ver}" if kind != "zero" else f"CC0 {ver}"


def collect(label: str, slug: str, want: int, per_artist: int, max_pages: int):
    kept, by_artist = [], {}
    for page in range(1, max_pages + 1):
        url = f"https://freemusicarchive.org/genre/{slug}/?page={page}"
        try:
            html = get(url)
        except Exception as e:
            print(f"  page {page}: {e}", file=sys.stderr)
            break
        rows = list(rows_on_page(html))
        if not rows:
            break
        for t in rows:
            hits = {SLUG_TO_LABEL[g] for g in t["genres"] if g in SLUG_TO_LABEL}
            if hits != {label}:
                continue  # ambiguous or mislisted
            artist = t.get("artistName") or "unknown"
            if by_artist.get(artist, 0) >= per_artist:
                continue
            lic = license_of(t["url"])
            if not lic:
                continue  # no explicit license -> not usable
            by_artist[artist] = by_artist.get(artist, 0) + 1
            kept.append({
                "id": f"fma-{t['id']}",
                "label": label,
                "source_url": t["url"],
                "license": lic,
                "artist": artist,
                "title": re.sub(r"\.mp3$", "", t["title"]).strip(),
                "start_seconds": 60,
                "duration_seconds": 60,
                "notes": f"FMA genres: {'/'.join(t['genres'])}",
                "audio_url": t["playbackUrl"],
            })
            if len(kept) >= want:
                return kept
        time.sleep(0.5)
    return kept


COLUMNS = ["id", "label", "source_url", "license", "artist", "title",
           "start_seconds", "duration_seconds", "notes", "audio_url"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--per-label", type=int, default=14)
    ap.add_argument("--per-artist", type=int, default=2)
    ap.add_argument("--max-pages", type=int, default=12)
    ap.add_argument("--out", default=str(HERE / "manifest.csv"))
    a = ap.parse_args()

    all_rows = []
    for label, slug in FMA_SLUGS.items():
        if slug is None:
            print(f"{label}: no FMA genre page - skipped, needs another source")
            continue
        print(f"{label}: scraping /genre/{slug}/ ...")
        rows = collect(label, slug, a.per_label, a.per_artist, a.max_pages)
        print(f"  kept {len(rows)} from {len({r['artist'] for r in rows})} artists")
        all_rows += rows

    with open(a.out, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=COLUMNS)
        w.writeheader()
        w.writerows(all_rows)
    print(f"\nwrote {len(all_rows)} rows -> {a.out}")


if __name__ == "__main__":
    main()
