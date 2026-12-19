#!/bin/sh
# dwg-read installer — copies the reader into your user prefix and adds `dwg-read` / `dwg-mcp` launchers.
# Usage:  ./install.sh            (prefix: ~/.local)
#         PREFIX=/some/dir ./install.sh
# No root required. No third-party packages. Requires python3 (3.8+).
set -eu

SRC=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
PREFIX=${PREFIX:-"$HOME/.local"}
BIN="$PREFIX/bin"
LIB="$PREFIX/share/dwg-read"

command -v python3 >/dev/null 2>&1 || { echo "dwg-read: python3 not found in PATH" >&2; exit 1; }
PYV=$(python3 -c 'import sys;print("%d.%d"%sys.version_info[:2])')
echo "dwg-read: python3 $PYV"

mkdir -p "$BIN" "$LIB/scripts"
cp "$SRC/scripts/dwg_read.py" "$SRC/scripts/dwg_mcp.py" "$LIB/scripts/"
for f in SKILL.md README.md README_ZH.md LICENSE; do
  [ -f "$SRC/$f" ] && cp "$SRC/$f" "$LIB/"
done
chmod +x "$LIB/scripts/dwg_read.py" "$LIB/scripts/dwg_mcp.py"

cat > "$BIN/dwg-read" <<EOF
#!/bin/sh
exec python3 "$LIB/scripts/dwg_read.py" "\$@"
EOF
cat > "$BIN/dwg-mcp" <<EOF
#!/bin/sh
exec python3 "$LIB/scripts/dwg_mcp.py" "\$@"
EOF
chmod +x "$BIN/dwg-read" "$BIN/dwg-mcp"

echo "installed: $BIN/dwg-read  ($LIB/scripts/dwg_read.py)"
echo "installed: $BIN/dwg-mcp   ($LIB/scripts/dwg_mcp.py)"
case ":$PATH:" in
  *":$BIN:"*) ;;
  *) echo "note: $BIN is not on PATH — add:  export PATH=\"$BIN:\$PATH\"" ;;
esac
echo "try: dwg-read drawing.dwg --md"
