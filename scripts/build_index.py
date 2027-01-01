#!/usr/bin/env python3
"""
Builds the static subtitle index that the X Vision TV app reads from GitHub.

The repository holds:
  library/                         subtitle files you add (naming below)
  index/by-imdb/<imdb>.json               one JSON file per title
  index/by-tmdb/movie/<tmdb>.json         same list, when a TMDB id is known
  index/by-tmdb/series/<tmdb>.json        (movie and series ids are separate)
  index/manifest.json                     generation summary

File naming inside library/ (case-insensitive):

  Movies:  tt1375666.ar.srt
           tt1375666.en.vtt
           tt1375666.fr.BluRay.x264-GRP.ass        (optional release tag)

  Series:  tt0903747.s01e01.ar.srt
           tt0903747.s01e02.en.srt

  Language codes are ISO 639-1 ("ar", "en", "fr", ...).
  Formats: srt, vtt, ass, ssa (ssa is published as "ass").

Optional TMDB ids: library/meta.json
  {"tmdb_ids": {"tt1375666": "27205", "tt0903747": "1396"}}

Run:
  python3 scripts/build_index.py \
      --library library \
      --output index \
      --base-url "https://raw.githubusercontent.com/<owner>/<repo>/<branch>"
"""
from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import os
import re
import sys
from collections import defaultdict
from pathlib import Path

SUPPORTED = {"srt", "vtt", "ass", "ssa"}
NAME_PATTERN = re.compile(
    r"^(tt\d{7,10})(?:\.s(\d{1,2})e(\d{1,3}))?\.([a-z]{2,3})(?:\.[A-Za-z0-9_. \-]+)?\.(srt|vtt|ass|ssa)$",
    re.IGNORECASE,
)


def parse_name(filename: str):
    match = NAME_PATTERN.match(filename)
    if not match:
        return None
    imdb = match.group(1).lower()
    season = int(match.group(2)) if match.group(2) else None
    episode = int(match.group(3)) if match.group(3) else None
    lang = match.group(4).lower()
    ext = match.group(5).lower()
    fmt = "ass" if ext == "ssa" else ext
    # Optional release tag between language and extension.
    parts = filename.rsplit(".", 2)
    release = ""
    if len(parts) == 3:
        candidate = parts[1]
        if candidate.lower() != lang:
            release = candidate
    return imdb, season, episode, lang, fmt, release


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--library", default="library")
    parser.add_argument("--output", default="index")
    parser.add_argument(
        "--base-url",
        default=os.environ.get(
            "INDEX_BASE_URL",
            "",
        ),
        help="Base raw URL that points at this repository root (no trailing slash).",
    )
    args = parser.parse_args()

    library = Path(args.library)
    output = Path(args.output)
    base_url = args.base_url.rstrip("/")

    if not base_url:
        repo = os.environ.get("GITHUB_REPOSITORY", "")
        branch = os.environ.get("GITHUB_REF_NAME", "main")
        if repo:
            base_url = f"https://raw.githubusercontent.com/{repo}/{branch}"
        else:
            print("Missing --base-url (or GITHUB_REPOSITORY)", file=sys.stderr)
            return 2

    tmdb_map = {}
    meta_path = library / "meta.json"
    if meta_path.exists():
        try:
            tmdb_map = json.loads(meta_path.read_text(encoding="utf-8")).get("tmdb_ids", {})
            tmdb_map = {str(k).lower(): str(v) for k, v in tmdb_map.items()}
        except Exception as error:  # noqa: BLE001
            print(f"meta.json ignored: {error}", file=sys.stderr)

    by_imdb = defaultdict(list)
    skipped = 0

    if library.exists():
        for path in sorted(library.rglob("*")):
            if not path.is_file() or path.name.lower() == "meta.json":
                continue
            if path.suffix.lower().lstrip(".") not in SUPPORTED:
                continue
            parsed = parse_name(path.name)
            if not parsed:
                print(f"Skipping unrecognised file name: {path}")
                skipped += 1
                continue
            imdb, season, episode, lang, fmt, release = parsed
            relative = path.relative_to(library).as_posix()
            by_imdb[imdb].append(
                {
                    "lang": lang,
                    "format": fmt,
                    "season": season,
                    "episode": episode,
                    "release": release or path.stem,
                    "name": path.name,
                    "url": f"{base_url}/library/{relative}",
                    "size": path.stat().st_size,
                    "sha256": sha256_of(path),
                }
            )

    output.mkdir(parents=True, exist_ok=True)
    by_imdb_dir = output / "by-imdb"
    by_tmdb_dir = output / "by-tmdb"
    by_imdb_dir.mkdir(parents=True, exist_ok=True)
    for kind_dir in ("movie", "series"):
        (by_tmdb_dir / kind_dir).mkdir(parents=True, exist_ok=True)

    # Remove stale shards so the index only lists what the library holds.
    for existing in by_imdb_dir.glob("*.json"):
        existing.unlink()
    for kind_dir in ("movie", "series"):
        for existing in (by_tmdb_dir / kind_dir).glob("*.json"):
            existing.unlink()

    now = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    languages = set()
    title_count = 0
    subtitle_count = 0

    for imdb, subtitles in sorted(by_imdb.items()):
        subtitles.sort(key=lambda item: (item["season"] or 0, item["episode"] or 0, item["lang"], item["format"]))
        for item in subtitles:
            languages.add(item["lang"])
        subtitle_count += len(subtitles)
        title_count += 1
        # Series files always carry sXXeYY; anything else is a movie.
        kind = "series" if any(item["season"] is not None for item in subtitles) else "movie"
        document = {
            "schema": 2,
            "kind": kind,
            "imdb": imdb,
            "tmdb": tmdb_map.get(imdb),
            "generated_at": now,
            "subtitles": subtitles,
        }
        text = json.dumps(document, ensure_ascii=False, separators=(",", ":"))
        (by_imdb_dir / f"{imdb}.json").write_text(text, encoding="utf-8")
        tmdb = tmdb_map.get(imdb)
        if tmdb:
            (by_tmdb_dir / kind / f"{tmdb}.json").write_text(text, encoding="utf-8")

    manifest = {
        "schema": 1,
        "generated_at": now,
        "titles": title_count,
        "subtitles": subtitle_count,
        "languages": sorted(languages),
    }
    (output / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(
        f"Index written: {title_count} titles, {subtitle_count} subtitles, "
        f"{len(languages)} languages, {skipped} files skipped"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
