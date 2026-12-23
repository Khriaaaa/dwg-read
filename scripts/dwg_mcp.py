#!/usr/bin/env python3
"""dwg_mcp.py — minimal MCP (stdio, JSON-RPC 2.0) server exposing dwg-read.

Run:  python3 scripts/dwg_mcp.py
Client config (Claude Desktop / Cursor / any MCP stdio client):
  {"mcpServers": {"dwg-read": {"command": "python3", "args": ["/path/to/dwg-read/scripts/dwg_mcp.py"]}}}

Tools:
  read_dwg(path, mode="md"|"json", type=None, layer=None, limit=None)
"""
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
CLI = os.path.join(HERE, "dwg_read.py")
SERVER_NAME = "dwg-read"
SERVER_VERSION = "0.2.4"
PROTOCOL_VERSION = "2024-11-05"

TOOLS = [
    {
        "name": "read_dwg",
        "description": (
            "Read a DWG drawing and return structured content for an LLM: version, layers, "
            "entity counts, text labels (with layer/position), blocks/inserts, layouts, warnings. "
            "mode=md returns a compact Markdown summary; mode=json returns the full JSON."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "absolute or relative path to a .dwg file"},
                "mode": {"type": "string", "enum": ["md", "json"], "default": "md",
                         "description": "md = compact Markdown (default), json = full structured JSON"},
                "type": {"type": "string", "description": "optional entity type filter, e.g. TEXT,MTEXT,INSERT"},
                "layer": {"type": "string", "description": "optional layer name filter"},
                "limit": {"type": "integer", "description": "optional max items returned"},
            },
            "required": ["path"],
        },
        "annotations": {
            "readOnlyHint": True,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": False,
        },
    }
]


def _call_tool(name, args):
    if name != "read_dwg":
        return {"content": [{"type": "text", "text": f"unknown tool: {name}"}], "isError": True}
    path = (args or {}).get("path")
    if not path:
        return {"content": [{"type": "text", "text": "read_dwg: 'path' is required"}], "isError": True}
    cmd = [sys.executable, CLI, str(path), "--no-log"]
    mode = (args.get("mode") or "md").lower()
    cmd.append("--json" if mode == "json" else "--md")
    if args.get("type"):
        cmd += ["--type", str(args["type"])]
    if args.get("layer"):
        cmd += ["--layer", str(args["layer"])]
    if args.get("limit") is not None:
        cmd += ["--limit", str(int(args["limit"]))]
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
    except Exception as e:  # noqa: BLE001
        return {"content": [{"type": "text", "text": f"dwg-read failed: {type(e).__name__}: {e}"}], "isError": True}
    out = (p.stdout or "").strip()
    err = (p.stderr or "").strip()
    is_err = p.returncode != 0 or not out
    if is_err:
        msg = out or err or f"dwg_read.py exited with code {p.returncode}"
        return {"content": [{"type": "text", "text": msg}], "isError": True}
    return {"content": [{"type": "text", "text": out}], "isError": False}


def _handle(msg):
    """Return a response dict for a request, or None for a notification."""
    mid = msg.get("id")
    method = msg.get("method")
    params = msg.get("params") or {}
    if mid is None and method and method.startswith("notifications/"):
        return None
    if method == "initialize":
        result = {
            "protocolVersion": params.get("protocolVersion") or PROTOCOL_VERSION,
            "capabilities": {"tools": {}},
            "serverInfo": {"name": SERVER_NAME, "version": SERVER_VERSION},
        }
    elif method == "ping":
        result = {}
    elif method == "tools/list":
        result = {"tools": TOOLS}
    elif method == "tools/call":
        result = _call_tool(params.get("name"), params.get("arguments") or {})
    elif method == "resources/list":
        result = {"resources": []}
    elif method == "prompts/list":
        result = {"prompts": []}
    else:
        return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": f"Method not found: {method}"}}
    return {"jsonrpc": "2.0", "id": mid, "result": result}


def main():
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except Exception:  # noqa: BLE001
            sys.stdout.write(json.dumps({"jsonrpc": "2.0", "id": None,
                                         "error": {"code": -32700, "message": "Parse error"}}) + "\n")
            sys.stdout.flush()
            continue
        resp = _handle(msg)
        if resp is not None:
            sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
            sys.stdout.flush()
    return 0


if __name__ == "__main__":
    sys.exit(main())
