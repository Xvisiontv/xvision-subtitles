# library/

Put the subtitle files you want the app to be able to download here.
The GitHub Action rebuilds `index/` on every push to this folder.

Naming (case-insensitive):

- Movie: `<imdb id>.<language>.<format>`
  - `tt1375666.ar.srt`
  - `tt1375666.en.vtt`
  - `tt1375666.fr.BluRay.x264-GRP.ass` (optional release tag)
- Series episode: `<imdb id>.sXXeYY.<language>.<format>`
  - `tt0903747.s01e01.ar.srt`

Languages are ISO 639-1 codes (`ar`, `en`, `fr`, `es`, `it`, `de`, `pt`, `tr`,
`ru`, `nl`, `pl`, ...). Formats: `srt`, `vtt`, `ass`, `ssa`.

Optional `meta.json` in this folder maps IMDb ids to TMDB ids so the app can
find the same file by TMDB id (written to `index/by-tmdb/movie/` when the files
have no season/episode, `index/by-tmdb/series/` when they do):

```json
{ "tmdb_ids": { "tt1375666": "27205", "tt0903747": "1396" } }
```

Files that do not follow the naming rule are skipped with a message in the
action log.
