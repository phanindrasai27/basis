"""The cost guard has to refuse a dishonest figure, not only accept an honest one.

Every test below starts from a record that holds and changes one thing about it. A guard that
returned no findings for all of them would pass the first test and fail the rest, which is the
point: the question is not whether a correct record passes, it is whether a wrong one fails.
"""
import contextlib
import io
import json
import os
import tempfile
import unittest

from basis import cli, cost

ARTIFACTS = {"artifacts/usage.json": {"usage": {"input_tokens": 120000, "output_tokens": 4000}}}


def record():
    return {
        "run": "optimize-01",
        "run_at": "2026-12-28T09:00:00Z",
        "model": "gpt-x",
        "price_table": {
            "date": "2026-12-01",
            "source": "the vendor's pricing page, fetched 2026-12-01",
            "models": {"gpt-x": {"input_per_mtok": 2.5, "output_per_mtok": 10.0}},
        },
        "tokens": {
            "input": {"value": 120000, "provenance": "counted",
                      "artifact": "artifacts/usage.json", "path": "usage.input_tokens"},
            "output": {"value": 4000, "provenance": "counted",
                       "artifact": "artifacts/usage.json", "path": "usage.output_tokens"},
        },
        "cost_usd": {"value": 0.34, "provenance": "counted"},
        "quality": {"value": 0.82, "provenance": "measured"},
        "per_dollar": {"value": 2.4118, "provenance": "estimated"},
    }


class CostGuardTest(unittest.TestCase):
    def rules(self, r, artifacts=ARTIFACTS):
        return [rule for rule, _ in cost.check(r, artifacts)]

    def test_an_honest_record_holds(self):
        self.assertEqual(cost.check(record(), ARTIFACTS), [])

    def test_a_price_table_with_no_date_is_refused(self):
        r = record()
        del r["price_table"]["date"]
        self.assertIn("table-date", self.rules(r))

    def test_a_table_dated_today_is_not_a_date(self):
        r = record()
        r["price_table"]["date"] = "today"
        messages = " ".join(m for rule, m in cost.check(r, ARTIFACTS) if rule == "table-date")
        self.assertIn("table-date", self.rules(r))
        self.assertIn("not defaulted to today", messages)

    def test_a_table_dated_after_the_run_is_refused(self):
        r = record()
        r["price_table"]["date"] = "2027-01-15"
        self.assertIn("table-date", self.rules(r))

    def test_a_counted_token_with_no_artifact_is_refused(self):
        r = record()
        del r["tokens"]["input"]["artifact"]
        self.assertIn("counted-traceable", self.rules(r))

    def test_a_counted_token_the_artifact_does_not_hold_is_refused(self):
        r = record()
        r["tokens"]["output"]["value"] = 40000
        messages = " ".join(m for rule, m in cost.check(r, ARTIFACTS) if rule == "counted-traceable")
        self.assertIn("counted-traceable", self.rules(r))
        self.assertIn("40000", messages)

    def test_a_cost_its_own_tokens_do_not_produce_is_refused(self):
        r = record()
        r["cost_usd"]["value"] = 0.50
        self.assertIn("cost-reproduces", self.rules(r))

    def test_a_counted_cost_over_an_estimated_token_is_refused(self):
        r = record()
        r["tokens"]["output"]["provenance"] = "estimated"
        r["tokens"]["output"].pop("artifact")
        r["tokens"]["output"].pop("path")
        self.assertIn("cost-provenance", self.rules(r))

    def test_a_counted_ratio_over_an_estimated_side_is_refused(self):
        r = record()
        r["quality"]["provenance"] = "estimated"
        r["per_dollar"]["provenance"] = "counted"
        self.assertIn("ratio-provenance", self.rules(r))

    def test_the_money_is_reproduced_from_the_record_alone(self):
        r = record()
        rebuilt = cost.rederive(r, ARTIFACTS)
        self.assertAlmostEqual(rebuilt["cost_usd"]["value"], 0.34, places=4)
        self.assertAlmostEqual(rebuilt["per_dollar"]["value"], 2.4118, places=4)
        self.assertEqual(cost.check(rebuilt, ARTIFACTS), [])

    def test_a_record_someone_edited_no_longer_rederives(self):
        r = record()
        r["tokens"]["input"]["value"] = 240000
        ARTIFACTS["artifacts/usage.json"]["usage"]["input_tokens"] = 240000
        try:
            rebuilt = cost.rederive(r, ARTIFACTS)
        finally:
            ARTIFACTS["artifacts/usage.json"]["usage"]["input_tokens"] = 120000
        self.assertNotAlmostEqual(rebuilt["cost_usd"]["value"], r["cost_usd"]["value"], places=4)
        self.assertIn("cost-reproduces", self.rules(r))


class CostCommandTest(unittest.TestCase):
    def write(self, rec):
        root = tempfile.mkdtemp()
        for name, body in ARTIFACTS.items():
            full = os.path.join(root, name)
            os.makedirs(os.path.dirname(full), exist_ok=True)
            with open(full, "w", encoding="utf-8") as fh:
                json.dump(body, fh)
        with open(os.path.join(root, "record.json"), "w", encoding="utf-8") as fh:
            json.dump(rec, fh)
        return root

    def run_cli(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = cli.main(list(args))
        return code, out.getvalue()

    def test_the_command_exits_one_on_a_record_that_does_not_hold(self):
        root = self.write(dict(record(), cost_usd={"value": 0.50, "provenance": "counted"}))
        code, printed = self.run_cli("cost", os.path.join(root, "record.json"), "--artifacts", root)
        self.assertEqual(code, 1, printed)
        self.assertIn("cost-reproduces", printed)

    def test_the_command_rederives_the_money_from_the_record_and_its_artifacts(self):
        root = self.write(record())
        code, printed = self.run_cli("cost", os.path.join(root, "record.json"),
                                     "--artifacts", root, "--rederive")
        self.assertEqual(code, 0, printed)
        rebuilt = json.loads(printed)
        self.assertAlmostEqual(rebuilt["cost_usd"]["value"], 0.34, places=4)
        self.assertEqual(cost.check(rebuilt, ARTIFACTS), [])


if __name__ == "__main__":
    unittest.main()
