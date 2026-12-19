"""Connect Clicker to MCP (Model Context Protocol) servers, like open-source Jarvis MCP tool support.

Servers are local stdio programs using JSON-RPC over newline-delimited JSON.
Server list is saved in Clicker's data folder (or CLICKER_MCP).
"""

import json
import os
import queue
import shlex
import subprocess
import threading
import time
from pathlib import Path

from .config import data_dir

CREATE_NO_WINDOW = 0x08000000
_LOCK = threading.RLock()


class MCPError(Exception):
    """A friendly MCP error."""


def mcp_path():
    override = (os.environ.get("CLICKER_MCP") or "").strip()
    if override:
        return override
    return os.path.join(data_dir(), "mcp.json")


def _load():
    try:
        with open(mcp_path(), "r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict) and isinstance(data.get("servers"), list):
            return data
    except (OSError, ValueError):
        pass
    return {"servers": []}


def _save(data):
    path = mcp_path()
    folder = os.path.dirname(path)
    if folder:
        os.makedirs(folder, exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
    os.replace(tmp, path)


def list_servers():
    with _LOCK:
        return [dict(item) for item in _load()["servers"]]


def get_server(name):
    target = str(name or "").strip().lower()
    for server in list_servers():
        if server.get("name", "").lower() == target:
            return server
    return None


def add_server(name, command, cmd_args=None, env=None):
    name = " ".join(str(name or "").split()).strip()
    if not name:
        raise ValueError("Give the MCP server a name.")
    command = str(command or "").strip()
    if not command:
        raise ValueError("Give the command that starts the MCP server.")
    if isinstance(cmd_args, str):
        cmd_args = shlex.split(cmd_args, posix=(os.name != "nt"))
    if cmd_args is None:
        cmd_args = []
    if not isinstance(cmd_args, list) or not all(isinstance(a, (str, int, float)) for a in cmd_args):
        raise ValueError("cmd_args must be a list of text arguments.")
    cmd_args = [str(a) for a in cmd_args]
    env = env if isinstance(env, dict) else {}
    server = {"name": name, "command": command, "cmd_args": cmd_args,
              "env": {str(k): str(v) for k, v in env.items()}, "enabled": True}
    with _LOCK:
        data = _load()
        for index, item in enumerate(data["servers"]):
            if item.get("name", "").lower() == name.lower():
                data["servers"][index] = server
                _save(data)
                return server
        data["servers"].append(server)
        if len(data["servers"]) > 40:
            data["servers"] = data["servers"][-40:]
        _save(data)
    return server


def remove_server(name):
    target = str(name or "").strip().lower()
    with _LOCK:
        data = _load()
        for index, item in enumerate(data["servers"]):
            if item.get("name", "").lower() == target:
                removed = data["servers"].pop(index)
                _save(data)
                return removed
    return None


def _session(server, requests, timeout=20):
    """Start one stdio MCP session and return results keyed by request id."""
    command = [server.get("command", "")] + list(server.get("cmd_args") or [])
    command = [c for c in command if c != ""]
    if not command:
        raise MCPError("The MCP server has no command.")
    env = os.environ.copy()
    if server.get("env"):
        env.update({str(k): str(v) for k, v in server["env"].items()})
    kwargs = {"stdin": subprocess.PIPE, "stdout": subprocess.PIPE, "stderr": subprocess.PIPE,
              "text": True, "encoding": "utf-8", "errors": "replace", "bufsize": 1, "env": env}
    if os.name == "nt":
        kwargs["creationflags"] = CREATE_NO_WINDOW
    try:
        proc = subprocess.Popen(command, **kwargs)
    except Exception as exc:
        raise MCPError("Could not start MCP server '%s': %s" % (server.get("name", ""), exc))
    lines = queue.Queue()

    def reader():
        try:
            for line in proc.stdout:
                lines.put(line)
        except Exception:
            pass
        lines.put(None)

    threading.Thread(target=reader, daemon=True).start()

    def send(message):
        if proc.poll() is not None:
            raise MCPError("MCP server '%s' stopped early." % server.get("name", ""))
        try:
            proc.stdin.write(json.dumps(message) + "\n")
            proc.stdin.flush()
        except Exception as exc:
            raise MCPError("Could not send to MCP server '%s': %s" % (server.get("name", ""), exc))

    def wait_for(rid, deadline):
        while time.time() < deadline:
            left = max(0.05, deadline - time.time())
            try:
                line = lines.get(timeout=left)
            except queue.Empty:
                break
            if line is None:
                break
            try:
                message = json.loads(line)
            except ValueError:
                continue
            if isinstance(message, dict) and message.get("id") == rid:
                if "error" in message:
                    err = message["error"]
                    msg = err.get("message", str(err)) if isinstance(err, dict) else str(err)
                    raise MCPError("MCP server error: %s" % str(msg)[:300])
                return message.get("result") or {}
        raise MCPError("MCP server '%s' did not answer in time." % server.get("name", ""))

    try:
        deadline = time.time() + timeout
        send({"jsonrpc": "2.0", "id": 1, "method": "initialize",
              "params": {"protocolVersion": "2025-06-18", "capabilities": {},
                         "clientInfo": {"name": "Clicker", "version": "3.4.0"}}})
        wait_for(1, min(deadline, time.time() + timeout))
        send({"jsonrpc": "2.0", "method": "notifications/initialized", "params": {}})
        results = {}
        next_id = 2
        for method, params in requests:
            rid = next_id
            next_id += 1
            send({"jsonrpc": "2.0", "id": rid, "method": method, "params": params})
            results[rid] = wait_for(rid, time.time() + timeout)
        return results
    finally:
        try:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=2)
                except Exception:
                    proc.kill()
        except Exception:
            pass


def server_tools(name, timeout=20):
    server = get_server(name)
    if not server:
        raise MCPError("No MCP server named '%s'. Use mcp action list_servers to see saved servers." % name)
    results = _session(server, [("tools/list", {})], timeout=timeout)
    result = results.get(2) or {}
    tools = result.get("tools") if isinstance(result, dict) else []
    return tools if isinstance(tools, list) else []


def call_tool(name, tool, params=None, timeout=30):
    server = get_server(name)
    if not server:
        raise MCPError("No MCP server named '%s'. Use mcp action list_servers to see saved servers." % name)
    tool = str(tool or "").strip()
    if not tool:
        raise MCPError("Give the MCP tool name.")
    if params is None:
        params = {}
    if isinstance(params, str):
        try:
            params = json.loads(params)
        except ValueError:
            raise MCPError("params must be a JSON object.")
    if not isinstance(params, dict):
        raise MCPError("params must be a JSON object.")
    results = _session(server, [("tools/call", {"name": tool, "arguments": params})], timeout=timeout)
    result = results.get(2) or {}
    if not isinstance(result, dict):
        return str(result)
    if result.get("isError"):
        pass
    content = result.get("content")
    parts = []
    if isinstance(content, list):
        for part in content:
            if isinstance(part, dict) and part.get("type") == "text":
                parts.append(str(part.get("text", "")))
            elif isinstance(part, dict) and part.get("type") == "resource":
                parts.append(str((part.get("resource") or {}).get("text", "")))
    if not parts and result.get("structuredContent") is not None:
        parts.append(json.dumps(result["structuredContent"], ensure_ascii=False)[:4000])
    text = "\n".join(p for p in parts if p).strip()
    if not text:
        text = json.dumps(result, ensure_ascii=False)[:4000]
    if result.get("isError"):
        return "MCP tool returned an error: " + text[:2000]
    return text[:6000]


def describe_tools(tools):
    if not tools:
        return "No tools reported."
    lines = []
    for tool in tools:
        if not isinstance(tool, dict):
            continue
        desc = " ".join(str(tool.get("description") or "").split())[:220]
        lines.append("- %s: %s" % (tool.get("name", "?"), desc))
    return "\n".join(lines) if lines else "No tools reported."


def execute_mcp(args):
    action = str(args.get("action") or "list_servers").strip().lower()
    if action in ("list_servers", "servers", "list"):
        servers = list_servers()
        if not servers:
            return ("No MCP servers saved yet. Add one with mcp action add_server, name, command and cmd_args. "
                    "MCP lets Clicker use tools from other open-source Jarvis and AI projects.")
        lines = ["MCP servers (%d):" % len(servers)]
        for server in servers:
            lines.append("- %s: %s %s" % (server.get("name", ""), server.get("command", ""),
                                          " ".join(str(a) for a in server.get("cmd_args") or [])))
        return "\n".join(lines)
    if action in ("add_server", "add", "save"):
        server = add_server(args.get("name", "") or args.get("server", ""), args.get("command", ""),
                            args.get("cmd_args", args.get("arguments", [])), args.get("env", {}))
        return "Saved MCP server '%s': %s %s. Use mcp action tools with server set to this name to see its tools." % (
            server["name"], server["command"], " ".join(server["cmd_args"]))
    if action in ("remove_server", "remove", "delete"):
        removed = remove_server(args.get("name", "") or args.get("server", ""))
        return ("Removed MCP server '%s'." % removed["name"]) if removed else "No MCP server has that name."
    if action in ("tools", "list_tools", "discover"):
        targets = []
        if args.get("server"):
            targets = [args.get("server")]
        else:
            targets = [s.get("name", "") for s in list_servers()]
        if not targets:
            return "No MCP servers saved. Add one first with mcp action add_server."
        lines = []
        for name in targets:
            try:
                lines.append("%s:\n%s" % (name, describe_tools(server_tools(name))))
            except MCPError as exc:
                lines.append("%s: %s" % (name, exc))
        return "\n\n".join(lines)
    if action in ("call", "run", "use"):
        try:
            return call_tool(args.get("server", ""), args.get("tool", ""), args.get("params", {}))
        except MCPError as exc:
            return str(exc)
    if action in ("status", "test"):
        servers = list_servers()
        if not servers:
            return "No MCP servers saved yet."
        lines = []
        for server in servers:
            try:
                tools = server_tools(server.get("name", ""), timeout=12)
                lines.append("%s: OK, %d tools" % (server.get("name", ""), len(tools)))
            except MCPError as exc:
                lines.append("%s: %s" % (server.get("name", ""), exc))
        return "\n".join(lines)
    return "Unknown mcp action. Use list_servers, add_server, remove_server, tools, call or status."
