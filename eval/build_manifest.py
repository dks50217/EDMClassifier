"""Build eval/manifest.csv from Free Music Archive, plus Jamendo for Trance.

Ground-truth rule, applied to both sources: a track is kept only if exactly
ONE of the five target labels appears in its genre tags. A track tagged both
House and Techno is ambiguous, so it is dropped rather than assigned
arbitrarily.

Free Music Archive covers House, Techno, Dubstep and Drum & Bass. It has no
Trance genre page at all, so Trance comes from Jamendo, which needs a free
client id from https://developer.jamendo.com:

    JAMENDO_CLIENT_ID=xxxxxxxx python eval/build_manifest.py

Without it, Trance is left empty and reported as such rather than padded from
a source whose tags are too noisy to be ground truth.

Re-run this to refresh the candidate set; the committed manifest.csv is the
human-reviewed result, so diff before overwriting.
"""
import argparse
import csv
import html
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

HERE = Path(__file__).parent
UA = {"User-Agent": "Mozilla/5.0 (EDMClassifier eval harness)"}

# label -> FMA genre-page slug. Trance has no genre page on FMA (verified
# 2026-09-07 against /genre/Electronic/); it comes from Jamendo instead.
FMA_SLUGS = {
    "House": "House",
    "Techno": "Techno",
    "Dubstep": "Dubstep",
    "Drum & Bass": "Drum_amp_Bass",
    "Trance": None,
}
SLUG_TO_LABEL = {v: k for k, v in FMA_SLUGS.items() if v}

# Jamendo tag -> our label, for the same one-label-only disambiguation.
JAMENDO_TAGS = {
    "trance": "Trance",
    "house": "House",
    "techno": "Techno",
    "dubstep": "Dubstep",
    "drumnbass": "Drum & Bass",
    "drumandbass": "Drum & Bass",
    "jungle": "Drum & Bass",
}

CC_RE = re.compile(r"creativecommons\.org/(?:licenses|publicdomain)/([a-z-]+)/([0-9.]+)")

# Rows a human rejected during review. Without this a rebuild silently puts them
# back and the review has to happen again.
REJECTED = {
    "jamendo-1061489": "Ableton Live project file, not a finished track",
    "jamendo-998523": "sample pack, not a finished track",
    "jamendo-453157": "tagged trance/rock; not Trance on a listen",
}


def get(url: str) -> str:
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=45) as r:
        return r.read().decode("utf-8", "replace")


def cc_name(license_url: str) -> str:
    m = CC_RE.search(license_url or "")
    if not m:
        return ""
    kind, ver = m.groups()
    return f"CC0 {ver}" if kind == "zero" else f"CC {kind.upper()} {ver}"


def rows_on_page(page_html: str):
    for seg in page_html.split('class="play-item')[1:]:
        m = re.search(r"data-track-info='(.*?)'", seg, re.S)
        if not m:
            continue
        info = json.loads(m.group(1))
        info["genres"] = re.findall(r'/genre/([A-Za-z0-9_%-]+)/"', seg)
        yield info


def license_of(track_url: str) -> str:
    try:
        return cc_name(get(track_url))
    except Exception:
        return ""


def collect_jamendo(label: str, tag: str, want: int, per_artist: int, client_id: str):
    """Jamendo's musicinfo.tags.genres are curated, unlike archive.org's free-text
    subjects, so the same one-label-only rule is worth applying to them."""
    kept, by_artist, offset = [], {}, 0
    while len(kept) < want and offset < 600:
        q = urllib.parse.urlencode({
            "client_id": client_id, "format": "json", "limit": 200, "offset": offset,
            "tags": tag, "include": "musicinfo", "audioformat": "mp32",
        })
        payload = json.loads(get("https://api.jamendo.com/v3.0/tracks/?" + q))
        head = payload.get("headers", {})
        if head.get("status") != "success":
            raise RuntimeError(f"Jamendo: {head.get('error_message') or head}")
        results = payload.get("results", [])
        if not results:
            break
        for t in results:
            genres = [g.lower() for g in t.get("musicinfo", {}).get("tags", {}).get("genres", [])]
            hits = {JAMENDO_TAGS[g] for g in genres if g in JAMENDO_TAGS}
            if hits != {label}:
                continue  # ambiguous or mislisted
            if f"jamendo-{t['id']}" in REJECTED:
                continue
            artist = t.get("artist_name") or "unknown"
            if by_artist.get(artist, 0) >= per_artist:
                continue
            lic = cc_name(t.get("license_ccurl", ""))
            if not lic:
                continue
            audio = t.get("audiodownload") if t.get("audiodownload_allowed") else t.get("audio")
            if not audio:
                continue
            by_artist[artist] = by_artist.get(artist, 0) + 1
            kept.append({
                "id": f"jamendo-{t['id']}",
                "label": label,
                "source_url": t.get("shareurl") or t.get("prourl", ""),
                "license": lic,
                "artist": artist,
                "title": html.unescape(t.get("name") or "").strip(),
                "start_seconds": 60,
                "duration_seconds": 60,
                "notes": f"Jamendo genres: {'/'.join(genres)}",
                "audio_url": audio,
            })
            if len(kept) >= want:
                break
        offset += len(results)
        time.sleep(0.5)
    return kept


def collect(label: str, slug: str, want: int, per_artist: int, max_pages: int):
    kept, by_artist = [], {}
    for page in range(1, max_pages + 1):
        url = f"https://freemusicarchive.org/genre/{slug}/?page={page}"
        try:
            page_html = get(url)
        except Exception as e:
            print(f"  page {page}: {e}", file=sys.stderr)
            break
        rows = list(rows_on_page(page_html))
        if not rows:
            break
        for t in rows:
            hits = {SLUG_TO_LABEL[g] for g in t["genres"] if g in SLUG_TO_LABEL}
            if hits != {label}:
                continue  # ambiguous or mislisted
            if f"fma-{t['id']}" in REJECTED:
                continue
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
                "title": html.unescape(re.sub(r"\.mp3$", "", t["title"])).strip(),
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

    client_id = os.getenv("JAMENDO_CLIENT_ID", "").strip()

    all_rows = []
    for label, slug in FMA_SLUGS.items():
        if slug is None:
            if not client_id:
                print(f"{label}: no FMA genre page, and JAMENDO_CLIENT_ID is unset - skipped")
                continue
            print(f"{label}: querying Jamendo ...")
            rows = collect_jamendo(label, "trance", a.per_label, a.per_artist, client_id)
        else:
            print(f"{label}: scraping /genre/{slug}/ ...")
            rows = collect(label, slug, a.per_label, a.per_artist, a.max_pages)
        print(f"  kept {len(rows)} from {len({r['artist'] for r in rows})} artists")
        all_rows += rows

    all_rows.sort(key=lambda r: (list(FMA_SLUGS).index(r["label"]), r["artist"], r["id"]))

    # A source can hand back an empty page transiently (Jamendo did, twice, on
    # 2026-09-07). Refuse to overwrite a good manifest with a short one.
    empty = [lab for lab in FMA_SLUGS
             if not any(r["label"] == lab for r in all_rows)
             and (FMA_SLUGS[lab] is not None or client_id)]
    if empty:
        sys.exit(f"no rows for {', '.join(empty)} - source returned nothing, "
                 f"not overwriting {a.out}. Re-run.")

    with open(a.out, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=COLUMNS)
        w.writeheader()
        w.writerows(all_rows)
    print(f"\nwrote {len(all_rows)} rows -> {a.out}")


if __name__ == "__main__":
    main()
