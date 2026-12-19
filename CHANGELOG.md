# Changelog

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
