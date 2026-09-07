"""Download the manifest's audio into eval/audio/. Skips what is already there.

Audio is never committed; eval/audio/ is gitignored.
"""
import argparse
import csv
import sys
import urllib.request
from pathlib import Path

HERE = Path(__file__).parent
UA = {"User-Agent": "Mozilla/5.0 (EDMClassifier eval harness)"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--manifest", default=str(HERE / "manifest.csv"))
    ap.add_argument("--audio-dir", default=str(HERE / "audio"))
    a = ap.parse_args()

    out_dir = Path(a.audio_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    rows = list(csv.DictReader(open(a.manifest, encoding="utf-8")))

    ok = skipped = failed = 0
    for i, r in enumerate(rows, 1):
        dest = out_dir / f"{r['id']}.mp3"
        if dest.exists() and dest.stat().st_size > 0:
            skipped += 1
            continue
        try:
            req = urllib.request.Request(r["audio_url"], headers=UA)
            with urllib.request.urlopen(req, timeout=120) as resp:
                data = resp.read()
            if len(data) < 10_000:
                raise ValueError(f"suspiciously small ({len(data)} bytes)")
            dest.write_bytes(data)
            ok += 1
            print(f"[{i}/{len(rows)}] {r['id']} {len(data)//1024} KB")
        except Exception as e:
            failed += 1
            print(f"[{i}/{len(rows)}] {r['id']} FAILED: {e}", file=sys.stderr)

    print(f"\ndownloaded {ok}, already present {skipped}, failed {failed}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
