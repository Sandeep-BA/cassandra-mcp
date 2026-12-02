"""Author: Sandeep Belgavi. Lax coercion versus Strict fields versus the published schema."""
import asyncio
import importlib.util
import json
import unittest
from pathlib import Path

import example

HERE = Path(__file__).parent
HAVE_SDK = all(importlib.util.find_spec(m) for m in ("mcp", "jsonschema", "pydantic"))
RECORDED = {p.name: json.loads(p.read_text(encoding="utf-8")) for p in HERE.glob("expected-mcp-*.json")}
SCHEMA = next(iter(RECORDED.values()))["input_schema"]
COERCED = {"strings for every scalar", 'notify "no"', 'notify "off"', 'notify "0"', "amount 1999.0",
           'amount " 1999 "', 'amount "1_999"', "items as JSON text"}


class Recorded(unittest.TestCase):
    def test_both_sdk_versions_behave_the_same(self):
        rows = [r["rows"] for r in RECORDED.values()]
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0], rows[1])

    def test_article_counts(self):
        rows = {r["case"]: r for r in RECORDED["expected-mcp-2.3.0.json"]["rows"]}
        others = [r for name, r in rows.items() if name != "typed"]
        rejected_by_schema = [r for r in others if not r["schema_accepts"]]
        self.assertEqual((len(others), len(rejected_by_schema)), (12, 11))
        ran_anyway = [r["case"] for r in rejected_by_schema if r["default"] != "validation error"]
        self.assertEqual(len(ran_anyway), 7)
        self.assertEqual({r["case"] for r in others if r["default"] != "validation error"}, COERCED)

    def test_strict_rejects_scalar_coercion_but_not_json_text_lists(self):
        rows = {r["case"]: r for r in RECORDED["expected-mcp-2.3.0.json"]["rows"]}
        for name in COERCED - {"items as JSON text"}:
            self.assertEqual(rows[name]["strict"], "validation error", name)
        self.assertEqual(rows["items as JSON text"]["strict"]["items"], ["B-12", "B-14"])
        self.assertIs(rows['notify "off"']["default"]["notify_customer"], False)

    def test_gate_refuses_every_row_the_published_schema_rejects(self):
        for recording in RECORDED.values():
            for row in recording["rows"]:
                if not row["schema_accepts"]:
                    self.assertFalse(row["gate_accepts"], row["case"])
            self.assertEqual([r["case"] for r in recording["rows"] if r["gate_accepts"]], ["typed"])

    def test_schema_accepts_1999_point_0_but_the_gate_does_not(self):
        row = next(r for r in RECORDED["expected-mcp-2.3.0.json"]["rows"] if r["case"] == "amount 1999.0")
        self.assertEqual((row["schema_accepts"], row["gate_accepts"]), (True, False))


@unittest.skipUnless(importlib.util.find_spec("jsonschema"), "pip install -r requirements-mcp-2.3.0.txt")
class Gate(unittest.TestCase):
    def test_typed_call_passes(self):
        self.assertEqual(example.gate(dict(example.BASE), SCHEMA), [])

    def test_message_names_the_argument(self):
        errors = example.gate({**example.BASE, "notify_customer": "yes"}, SCHEMA)
        self.assertEqual(len(errors), 1)
        self.assertTrue(errors[0].startswith("notify_customer:"), errors)

    def test_float_integer_is_rejected(self):
        self.assertEqual(example.gate({**example.BASE, "amount_cents": 1999.0}, SCHEMA),
                         ["amount_cents: expected a JSON integer, received 1999.0"])


@unittest.skipUnless(HAVE_SDK, "install one of the requirements-mcp-*.txt files to run the live SDK probe")
class LiveSdk(unittest.TestCase):
    def test_matches_recording(self):
        out = asyncio.run(example.probe())
        name = f"expected-mcp-{out['mcp']}.json"
        if name not in RECORDED:
            self.skipTest(f"no recording for mcp {out['mcp']}")
        self.assertEqual(json.loads(json.dumps(out)), RECORDED[name])


if __name__ == "__main__":
    unittest.main()
