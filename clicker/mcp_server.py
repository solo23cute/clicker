"""Run Clicker as an MCP (Model Context Protocol) stdio server, like Freefall.

Other agents such as Claude Code, Codex or Cursor can start it with:
    python -m clicker.mcp_server
and then list and call Clicker's tools over MCP.
"""

import json
import sys

from . import tools
from .config import load_config


def _tool_list():
    result = []
    for item in tools.tool_schemas():
        fn = item.get("function") if isinstance(item, dict) else None
        if not isinstance(fn, dict):
            continue
        result.append({
            "name": fn.get("name", ""),
            "description": fn.get("description", ""),
            "inputSchema": fn.get("parameters") or {"type": "object", "properties": {}},
        })
    return result


def _handle(message, cfg):
    method = message.get("method")
    rid = message.get("id")
    params = message.get("params") if isinstance(message.get("params"), dict) else {}
    if method == "initialize":
        return {"jsonrpc": "2.0", "id": rid, "result": {
            "protocolVersion": params.get("protocolVersion") or "2025-06-18",
            "capabilities": {"tools": {}},
            "serverInfo": {"name": "Clicker", "version": "3.5.0"},
        }}
    if method in ("notifications/initialized", "initialized"):
        return None
    if method == "ping":
        return {"jsonrpc": "2.0", "id": rid, "result": {}}
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": rid, "result": {"tools": _tool_list()}}
    if method == "tools/call":
        name = str(params.get("name") or "").strip()
        args = params.get("arguments") if isinstance(params.get("arguments"), dict) else {}
        if not name:
            return {"jsonrpc": "2.0", "id": rid, "result": {
                "content": [{"type": "text", "text": "No tool name was given."}], "isError": True}}
        try:
            text = tools.execute_tool(name, args, cfg, hooks=None)
        except Exception as exc:
            text = "Tool %s failed: %s" % (name, exc)
        return {"jsonrpc": "2.0", "id": rid, "result": {
            "content": [{"type": "text", "text": str(text)}], "isError": False}}
    if rid is not None:
        return {"jsonrpc": "2.0", "id": rid, "error": {"code": -32601, "message": "Unknown method: %s" % method}}
    return None


def serve(stdin=None, stdout=None):
    stdin = stdin or sys.stdin
    stdout = stdout or sys.stdout
    try:
        cfg = load_config()
    except Exception:
        cfg = {}
    for line in stdin:
        line = line.strip()
        if not line:
            continue
        try:
            message = json.loads(line)
        except ValueError:
            continue
        if not isinstance(message, dict):
            continue
        response = _handle(message, cfg)
        if response is not None:
            stdout.write(json.dumps(response, ensure_ascii=False) + "\n")
            stdout.flush()
    return 0


def main():
    return serve()


if __name__ == "__main__":
    raise SystemExit(main())
