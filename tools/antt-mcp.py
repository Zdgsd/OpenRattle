#!/usr/bin/env python3
"""antt-mcp — the proof checker as an MCP server.

The concept: AnTT is already a plugin-able Rust library ("a host can add its
own modules, syntax, or tactics as plugins"), and `antt lsp --stdio` covers
editors. What was missing is the agent surface: a Model Context Protocol
server that lets any MCP host (Claude, opencode, Hermes) call the checker
directly — check a file, report verdicts, get types, normalise terms — without
shelling out.

This is a thin stdio MCP server over the `antt` CLI: each MCP tool maps to one
antt subcommand, and the verdict text is returned as the tool result. The
server holds no state; every call is a fresh antt invocation, so the cache
(~/.cache/antt) is what makes repeated checks fast.

Usage:
    antt-mcp                     # run the MCP server on stdio
    antt-mcp --check FILE        # one-shot check (for testing)
    antt-mcp --type FILE NAME    # one-shot type query (for testing)

Tools exposed:
    antt_check(file)      -> verdict + receipt text
    antt_report(file)     -> report (verdicts, axioms, notes)
    antt_type(file, name) -> the type of a declaration
    antt_nf(file, name)   -> normal form of a term
    antt_info(file)       -> project/module info
    antt_tokens(file)     -> token-level type info (hover data)
"""
import json
import shutil
import subprocess
import sys

ANTT = shutil.which("antt") or "antt"


def run_antt(args, timeout=300):
    """Run antt with args, return (stdout, stderr, exit_code)."""
    try:
        p = subprocess.run([ANTT] + args, capture_output=True, text=True, timeout=timeout)
        return p.stdout, p.stderr, p.returncode
    except subprocess.TimeoutExpired:
        return "", "antt timed out after %ds" % timeout, 3


def tool_check(file):
    out, err, rc = run_antt(["check", file, "--no-advice"])
    text = (out + ("\n" + err if err else "")).strip()
    verdict = "accepted" if rc == 0 else ("refused" if rc == 1 else "could-not-tell")
    return {"verdict": verdict, "exit": rc, "receipt": text}


def tool_report(file):
    out, err, rc = run_antt(["report", file])
    return {"report": (out + ("\n" + err if err else "")).strip(), "exit": rc}


def tool_type(file, name):
    out, err, rc = run_antt(["type", file, name])
    return {"type": (out + ("\n" + err if err else "")).strip(), "exit": rc}


def tool_nf(file, name):
    out, err, rc = run_antt(["nf", file, name])
    return {"normal-form": (out + ("\n" + err if err else "")).strip(), "exit": rc}


def tool_info(file):
    out, err, rc = run_antt(["info", "--json", file])
    return {"info": out.strip() or err.strip(), "exit": rc}


def tool_tokens(file):
    out, err, rc = run_antt(["tokens", file])
    return {"tokens": (out + ("\n" + err if err else "")).strip(), "exit": rc}


TOOLS = {
    "antt_check": {
        "description": "Check an AnTT file: elaborates and type-checks every declaration, returns the verdict (accepted / refused / could-not-tell) and the receipt text. This is the proof checker — the receipt is what CI gates on.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "file": {"type": "string", "description": "Path to the .antt file or project dir to check"}
            },
            "required": ["file"],
        },
        "fn": "check",
    },
    "antt_report": {
        "description": "Report on an AnTT file or project: verdicts per declaration, axioms reached, notes and warnings. Use after antt_check to see the full picture.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "file": {"type": "string", "description": "Path to the .antt file or project dir"}
            },
            "required": ["file"],
        },
        "fn": "report",
    },
    "antt_type": {
        "description": "Get the type of a declaration in an AnTT file by name.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "file": {"type": "string", "description": "Path to the .antt file"},
                "name": {"type": "string", "description": "Declaration name to query"}
            },
            "required": ["file", "name"],
        },
        "fn": "type",
    },
    "antt_nf": {
        "description": "Normalise a term (normal form) in an AnTT file. Shows what a declaration reduces to.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "file": {"type": "string", "description": "Path to the .antt file"},
                "name": {"type": "string", "description": "Declaration or term name to normalise"}
            },
            "required": ["file", "name"],
        },
        "fn": "nf",
    },
    "antt_info": {
        "description": "Project and module info for an AnTT file (JSON): which library it belongs to, what it imports, cache state.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "file": {"type": "string", "description": "Path to the .antt file"}
            },
            "required": ["file"],
        },
        "fn": "info",
    },
    "antt_tokens": {
        "description": "Token-level type information for an AnTT file (hover data): what each identifier's type is at each position.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "file": {"type": "string", "description": "Path to the .antt file"}
            },
            "required": ["file"],
        },
        "fn": "tokens",
    },
}


def dispatch(fn_name, args):
    """Call the named tool function with args."""
    if fn_name == "check":
        return tool_check(args["file"])
    if fn_name == "report":
        return tool_report(args["file"])
    if fn_name == "type":
        return tool_type(args["file"], args["name"])
    if fn_name == "nf":
        return tool_nf(args["file"], args["name"])
    if fn_name == "info":
        return tool_info(args["file"])
    if fn_name == "tokens":
        return tool_tokens(args["file"])
    raise ValueError("unknown tool fn: %s" % fn_name)


def mcp_request(req):
    """Handle one JSON-RPC request, return a response dict (or None for notifications)."""
    method = req.get("method")
    rid = req.get("id")
    params = req.get("params", {})

    if method == "initialize":
        return {
            "jsonrpc": "2.0", "id": rid,
            "result": {
                "protocolVersion": params.get("protocolVersion", "2024-11-05"),
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "antt-mcp", "version": "0.1.0"},
            },
        }
    if method == "notifications/initialized":
        return None
    if method == "tools/list":
        tools = []
        for name, spec in TOOLS.items():
            tools.append({
                "name": name,
                "description": spec["description"],
                "inputSchema": spec["inputSchema"],
            })
        return {"jsonrpc": "2.0", "id": rid, "result": {"tools": tools}}
    if method == "tools/call":
        name = params.get("name")
        args = params.get("arguments", {})
        spec = TOOLS.get(name)
        if spec is None:
            return {"jsonrpc": "2.0", "id": rid,
                    "result": {"content": [{"type": "text", "text": "unknown tool: %s" % name}], "isError": True}}
        try:
            result = dispatch(spec["fn"], args)
            return {"jsonrpc": "2.0", "id": rid,
                    "result": {"content": [{"type": "text", "text": json.dumps(result, indent=2)}]}}
        except Exception as e:
            return {"jsonrpc": "2.0", "id": rid,
                    "result": {"content": [{"type": "text", "text": "error: %s" % e}], "isError": True}}
    if method == "ping":
        return {"jsonrpc": "2.0", "id": rid, "result": {}}
    return {"jsonrpc": "2.0", "id": rid,
            "result": {"content": [{"type": "text", "text": "method not found: %s" % method}], "isError": True}}


def serve():
    """Run the MCP server on stdio: read one JSON object per line, write responses."""
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except json.JSONDecodeError:
            continue
        resp = mcp_request(req)
        if resp is not None:
            sys.stdout.write(json.dumps(resp) + "\n")
            sys.stdout.flush()


def main():
    if len(sys.argv) >= 2:
        # One-shot mode for testing
        if sys.argv[1] == "--check" and len(sys.argv) >= 3:
            print(json.dumps(tool_check(sys.argv[2]), indent=2))
        elif sys.argv[1] == "--type" and len(sys.argv) >= 4:
            print(json.dumps(tool_type(sys.argv[2], sys.argv[3]), indent=2))
        elif sys.argv[1] == "--report" and len(sys.argv) >= 3:
            print(json.dumps(tool_report(sys.argv[2]), indent=2))
        else:
            print("usage: antt-mcp [--check FILE | --type FILE NAME | --report FILE]", file=sys.stderr)
            sys.exit(2)
    else:
        serve()


if __name__ == "__main__":
    main()