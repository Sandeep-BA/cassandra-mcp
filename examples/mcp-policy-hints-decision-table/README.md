# MCP policy hints: compile every tool to an explicit decision

**Author: Sandeep Belgavi**

A dependency-free Python companion to *Agent Registry MCP Policy Hints: an Omitted toolDisabled Means Enabled, So Compile Every Tool to an Explicit Decision* (https://aicassindra.com/blogs/mcp/agent_registry_mcp_policy_hints_defaults.html).

Google's Agent Registry release note of 19 November 2026 announced, in Preview, MCP tool metadata carrying
Identity-Aware Proxy policy hints for tool enablement and human-in-the-loop approval. The documentation says an
omitted `toolDisabled` means the tool is enabled. This example reads two synthetic registry snapshots for a
Belgavi's Book Store help desk and compiles every tool to an explicit row: enabled or not, which approval rule
applies, which local definition of "unsafe" a conditional mode uses, and which values were defaulted rather than
written. It fails closed on values it cannot interpret and diffs two snapshots so a loosened rule is reviewed.

**No Google Cloud API, MCP server, model or network is used.** The approval-mode strings in `MODE_NAMES` were
copied from the schema page as read on 1 December 2026; check them against the current page.

## Prerequisites

- CPython 3.11 or newer. Standard library only; nothing to install.
- No credentials. `.env.example` documents that nothing is read from the environment.

## Commands

From this directory:

```text
python example.py
python -m unittest -v test_example.py
```

## Expected output

`expected.json`: `inventory_adjust` has no hints and compiles to enabled with approval always, both values
reported as defaulted; `gift_cards_issue` has an unknown mode and is denied; `loyalty_adjust` asks for approval
only when unsafe but has no local definition, so it becomes approval always; `refunds_issue` allows 24.00 and asks a
person for 180.00. Between the two snapshots the diff flags `customers_delete` (always to never) and
`orders_cancel` (disabled to enabled once `toolDisabled` is removed) as looser, and `suppliers_pay` as a new tool.
Nine tests pass.

## Limitations

A compiler for a documented, Preview metadata shape, not an IAP enforcement point: the registry and IAP decide at
run time, and this table is a review artefact to compare with what they do. Annotations are hints a server can set
wrongly. All data is synthetic. Views are my own and do not represent any employer, past or present.
