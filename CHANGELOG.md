# Changelog

## 1.2.0 — 2026-12-25

- Merge T20 / AutoCAD 2024 DWG reverse-engineering pack into `research/t20/`:
  pure-stdlib AC1024–AC1032 parser tools, 49 TCH_* custom-class object parsers
  (520–546), TgDataEncrypt codec, principle/spec notes and a real sample
  (`sample/TZ_native4.dwg`); TCH sweep verification 49/49 closed,
  907/907 handle objects three-stream closed on the sample
- Bump version 0.2.4 -> 1.2.0

## 0.2.4 — 2026-12-20

- Add `scripts/dwg_mcp.py`: minimal MCP (stdio) server exposing `read_dwg`
- Add `install.sh` (user-prefix install, creates `dwg-read` and `dwg-mcp` launchers)
- Add `tests/` (unittest, 16 cases) and `.gitignore`
- Add `README.md` / `README_ZH.md` / `LICENSE` (MIT)
- Fix: `--md` combined with `--type/--layer/--limit` printed an empty summary; now renders a query result list
- `--oda` is a generic interface only: no built-in service URL, no embedded token; requires
  `--oda-url` or `DWG_SVC_URL` (token optional, sent as `X-Token`)

## 0.2.3 — 2026-12-20

- Remove hard-coded converter endpoint and built-in token; `--oda` requires user-supplied URL
- Docs: drop internal paths/endpoints; add external converter service contract

## 0.2.2 — 2026-12-19

- Internal iteration (AC1018/R2004 decoding and compare path present in this release)

## 0.2.1 — 2026-12-19

- JSON Lines logging, `--log/--log-dir/--no-log/--debug`
