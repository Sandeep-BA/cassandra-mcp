# Validate Model Tool Arguments Before Lax Coercion Changes Their Meaning

Author: **Sandeep Belgavi**.

Original synthetic teaching example for https://aicassindra.com/blogs/mcp/tool_argument_lax_coercion_strict.html.

`example.py` registers a partial-refund tool for a book order twice on the official MCP Python SDK (`MCPServer` in mcp 2.x, `FastMCP` in mcp 1.x): once with plain annotations (`order_id: int`, `amount_cents: int`, `notify_customer: bool`, `items: list[str]`) and once with Pydantic `Strict()` on the three scalars. An in-process client calls both with thirteen argument sets, such as `"yes"` for a boolean, `"1_999"` or `1999.0` for an integer and a JSON array sent as text. For each it records whether the server's own published input schema accepts the arguments, what the default tool function received and what the strict one received. `gate` is the schema-first alternative: it validates raw arguments against the published schema and also requires integers to arrive as JSON integers.

## Prerequisites

CPython 3.11 or newer (recorded with 3.13.5 on Windows x64) and one of the pinned environments, `requirements-mcp-2.3.0.txt` or `requirements-mcp-1.30.0.txt` (both with Pydantic 2.14.4). The recorded-output tests run with the standard library alone.

## Commands

From this directory:

```text
python -m venv .venv
.venv/bin/pip install -r requirements-mcp-2.3.0.txt   # Windows: .venv\Scripts\pip
.venv/bin/python example.py
.venv/bin/python -m unittest -v test_example.py
```

Repeat with `requirements-mcp-1.30.0.txt` in a second environment. `python example.py --write` refreshes `expected-mcp-<version>.json` for the installed SDK.

## Expected output

Both SDK versions give identical rows. Of the twelve argument sets other than the correctly typed call, the published schema rejects eleven, and the default tool runs on seven of those: strings for every scalar, `"no"`, `"off"`, `"0"`, `" 1999 "`, `"1_999"` and the JSON-text list. The schema accepts `1999.0` for an integer; the strict field and `gate` reject it. The strict tool rejects every scalar conversion but still receives the JSON-text list as a list, because the SDK parses JSON-looking strings for non-`str` parameters before validation.

## Limitations

In process only: no transport, gateway or model is involved, and only one tool shape is tested. Behaviour is recorded for the two pinned dependency sets on one host. Pydantic's lax rules are documented upstream; this example observes them, it does not define them. Views are my own and do not represent any employer, past or present.

## Configuration

`.env.example` documents that the example needs no settings or secrets.
