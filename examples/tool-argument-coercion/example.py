"""Author: Sandeep Belgavi.

What a Python MCP server's tool function receives when a model sends loosely typed arguments.
Registers the same refund tool twice on the official MCP Python SDK (MCPServer in mcp 2.x,
FastMCP in mcp 1.x): once with ordinary annotations and once with Strict scalar fields. An
in-process client calls both with thirteen argument sets and records, for each, whether the
server's own published input schema accepts the arguments, what the default tool received, and
what the strict tool received. No network and no model.

`gate` is the schema-first alternative from the article: validate the raw arguments against the
published schema, and additionally require integer arguments to arrive as JSON integers.
"""
import asyncio
import importlib.metadata as md
import json
import sys
from pathlib import Path
from typing import Annotated

HERE = Path(__file__).parent
BASE = {"order_id": 7781, "amount_cents": 1999, "notify_customer": True, "items": ["B-12"]}
CASES = [
    ("typed", {}),
    ("strings for every scalar", {"order_id": "7781", "amount_cents": "1999", "notify_customer": "yes"}),
    ('notify "no"', {"notify_customer": "no"}),
    ('notify "off"', {"notify_customer": "off"}),
    ('notify "0"', {"notify_customer": "0"}),
    ('notify "maybe"', {"notify_customer": "maybe"}),
    ("amount 1999.0", {"amount_cents": 1999.0}),
    ("amount 19.99", {"amount_cents": 19.99}),
    ('amount "19.99"', {"amount_cents": "19.99"}),
    ('amount " 1999 "', {"amount_cents": " 1999 "}),
    ('amount "1_999"', {"amount_cents": "1_999"}),
    ("items as JSON text", {"items": '["B-12", "B-14"]'}),
    ("items as one string", {"items": "B-12"}),
]


def gate(args, schema):
    """Error messages for arguments the published schema rejects, plus integers sent as floats."""
    import jsonschema

    errors = [f"{'/'.join(map(str, e.path)) or 'arguments'}: {e.message}"
              for e in jsonschema.Draft202012Validator(schema).iter_errors(args)]
    for name, prop in schema.get("properties", {}).items():
        if prop.get("type") == "integer" and isinstance(args.get(name), float):
            errors.append(f"{name}: expected a JSON integer, received {args[name]!r}")
    return errors


def build_server():
    from pydantic import Strict

    version = md.version("mcp")
    if version.startswith("1."):
        from mcp.server.fastmcp import FastMCP as Server
    else:
        from mcp.server.mcpserver import MCPServer as Server
    received = {}
    server = Server("refund-desk")

    @server.tool()
    def issue_refund(order_id: int, amount_cents: int, notify_customer: bool, items: list[str]) -> str:
        """Refund part of a book order. Amounts are whole cents."""
        received["default"] = {"order_id": order_id, "amount_cents": amount_cents, "notify_customer": notify_customer, "items": items}
        return "ok"

    @server.tool()
    def issue_refund_strict(order_id: Annotated[int, Strict()], amount_cents: Annotated[int, Strict()],
                            notify_customer: Annotated[bool, Strict()], items: list[str]) -> str:
        """Same tool with strict scalar fields."""
        received["strict"] = {"order_id": order_id, "amount_cents": amount_cents, "notify_customer": notify_customer, "items": items}
        return "ok"

    return version, server, received


async def probe():
    import jsonschema

    version, server, received = build_server()

    async def run(call, tools):
        tool = next(t for t in tools if t.name == "issue_refund")
        schema = getattr(tool, "inputSchema", None) or getattr(tool, "input_schema")
        rows = []
        for name, delta in CASES:
            args = {**BASE, **delta}
            row = {"case": name, "args": args,
                   "schema_accepts": jsonschema.Draft202012Validator(schema).is_valid(args),
                   "gate_accepts": not gate(args, schema)}
            for tool_name, key in (("issue_refund", "default"), ("issue_refund_strict", "strict")):
                received.clear()
                result = await call(tool_name, args)
                failed = getattr(result, "isError", getattr(result, "is_error", False))
                row[key] = "validation error" if failed else received.get(key)
            rows.append(row)
        return schema, rows

    if version.startswith("1."):
        from mcp.shared.memory import create_connected_server_and_client_session as connect

        async with connect(server._mcp_server) as client:
            schema, rows = await run(client.call_tool, (await client.list_tools()).tools)
    else:
        from mcp import Client

        async with Client(server) as client:
            schema, rows = await run(client.call_tool, (await client.list_tools()).tools)
    return {"mcp": version, "pydantic": md.version("pydantic"), "input_schema": schema, "rows": rows}


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    out = asyncio.run(probe())
    text = json.dumps(out, indent=2) + "\n"
    if "--write" in argv:
        (HERE / f"expected-mcp-{out['mcp']}.json").write_text(text, encoding="utf-8")
    sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
