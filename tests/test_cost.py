"""The cost guard has to refuse a dishonest figure, not only accept an honest one.

Every test starts from a record that holds and changes one thing about it. A guard that returned
no findings for all of them would pass the first test and fail the rest, which is the point: the
question is not whether a correct record passes, it is whether a wrong one fails.

The record shape here is the one a real emitter produced (`trueline-cost/1`, December 2026), which
is why there are three provenances, quantities keyed by name and unit, and a date on each price row.
"""
import contextlib
import io
import json
import os
import tempfile
import unittest

from basis import cli, cost

ARTIFACTS = {"artifacts/usage.json": {"billing": {"tokens": 120000, "minutes": 3}}}


def record():
    return {
        "run": "optimize-01",
        "run_at": "2026-12-18T16:25:03",
        "priced_on": "2026-12-18",
        "price_table": {"rows": [
            {"sku": "runner-minute", "unit": "minute", "usd": 0.006, "per": 1,
             "source": "https://example/pricing", "checked_on": "2026-12-01"},
            {"sku": "tokens", "unit": "tokens", "usd": 2.5, "per": 1000000,
             "source": "https://example/pricing", "checked_on": "2026-12-01"},
        ]},
        "quantities": {
            "wall_minutes": {"value": 3, "unit": "minute", "sku": "runner-minute",
                             "provenance": "counted", "about": "run",
                             "in_record": "latency.wall_minutes"},
            "tokens": {"value": 120000, "unit": "tokens", "sku": "tokens",
                       "provenance": "counted", "about": "world",
                       "artifact": "artifacts/usage.json", "path": "billing.tokens"},
            "dollars": {"value": 0.318, "provenance": "counted"},
            "review_minutes": {"value": None, "provenance": "not_measured",
                               "why": "no run record can know the minutes a person spent reading it"},
        },
        "latency": {"wall_minutes": 3},
        "quality": {"value": 0.82, "provenance": "counted"},
        "ratios": {"per_dollar": {"value": 2.5786, "provenance": "counted",
                                  "inputs": ["quality", "dollars"]}},
    }


class CostGuardTest(unittest.TestCase):
    def rules(self, r, artifacts=ARTIFACTS):
        return [rule for rule, _ in cost.check(r, artifacts)]

    def messages(self, r, rule, artifacts=ARTIFACTS):
        return " ".join(m for name, m in cost.check(r, artifacts) if name == rule)

    def test_an_honest_record_holds(self):
        self.assertEqual(cost.check(record(), ARTIFACTS), [])

    def test_a_price_row_with_no_date_is_refused(self):
        r = record()
        del r["price_table"]["rows"][0]["checked_on"]
        self.assertIn("table-date", self.rules(r))

    def test_a_record_that_does_not_say_which_day_it_priced_is_refused(self):
        r = record()
        del r["priced_on"]
        self.assertIn("table-date", self.rules(r))
        self.assertIn("not defaulted to today", self.messages(r, "table-date"))

    def test_a_row_checked_after_the_run_is_refused(self):
        r = record()
        r["price_table"]["rows"][0]["checked_on"] = "2026-12-28"
        r["priced_on"] = "2026-12-28"
        self.assertIn("table-date", self.rules(r))
        self.assertIn("after the run", self.messages(r, "table-date"))

    def test_a_row_checked_after_the_run_holds_when_the_dollars_say_estimated(self):
        # trueline's own mirror rule: a price row read after the run makes the dollars an estimate
        # for that run, with the reason kept. The guard asked for that, so it has to accept it.
        r = record()
        r["price_table"]["rows"][0]["checked_on"] = "2026-12-28"
        r["priced_on"] = "2026-12-28"
        r["quantities"]["wall_minutes"]["provenance"] = "estimated"
        r["quantities"]["wall_minutes"]["why"] = "timed by a person"
        r["quantities"]["dollars"] = {"value": 0.318, "provenance": "estimated",
                                      "why": "the price row was read after the run"}
        r["ratios"]["per_dollar"]["provenance"] = "estimated"
        self.assertEqual(cost.check(r, ARTIFACTS), [])

    def test_a_row_checked_after_the_pricing_day_holds_when_the_dollars_say_estimated(self):
        # the record priced the run by the run's own day and read the row later, which it says:
        # the estimate is the flag, and refusing it would refuse the record for being honest
        r = record()
        r["price_table"]["rows"][0]["checked_on"] = "2026-12-28"
        r["quantities"]["wall_minutes"]["provenance"] = "estimated"
        r["quantities"]["wall_minutes"]["why"] = "timed by a person"
        r["quantities"]["dollars"] = {"value": 0.318, "provenance": "estimated",
                                      "why": "the price row was read after the run"}
        r["ratios"]["per_dollar"]["provenance"] = "estimated"
        self.assertEqual(cost.check(r, ARTIFACTS), [])

    def test_a_row_checked_after_the_run_and_counted_dollars_are_refused(self):
        r = record()
        r["price_table"]["rows"][0]["checked_on"] = "2026-12-28"
        r["priced_on"] = "2026-12-28"
        self.assertIn("table-date", self.rules(r))
        self.assertIn("marked counted", self.messages(r, "table-date"))

    def test_a_row_checked_after_the_pricing_day_is_refused(self):
        r = record()
        r["price_table"]["rows"][0]["checked_on"] = "2026-12-19"
        self.assertIn("table-date", self.rules(r))

    def test_a_world_count_traced_to_the_record_is_refused(self):
        r = record()
        r["quantities"]["tokens"].pop("artifact")
        r["quantities"]["tokens"].pop("path")
        r["quantities"]["tokens"]["in_record"] = "quantities.tokens.value"
        self.assertIn("counted-traceable", self.rules(r))
        self.assertIn("outside this run", self.messages(r, "counted-traceable"))

    def test_a_world_count_with_no_artifact_is_refused(self):
        r = record()
        del r["quantities"]["tokens"]["artifact"]
        self.assertIn("counted-traceable", self.rules(r))

    def test_a_world_count_the_artifact_contradicts_is_refused(self):
        r = record()
        r["quantities"]["tokens"]["value"] = 240000
        self.assertIn("counted-traceable", self.rules(r))

    def test_a_count_traced_to_itself_is_refused(self):
        # the emitter's review minutes pointed at quantities.review_minutes.value: change the
        # number and the evidence changes with it, which is not evidence
        r = record()
        r["quantities"]["wall_minutes"]["in_record"] = "quantities.wall_minutes.value"
        self.assertIn("counted-traceable", self.rules(r))
        self.assertIn("its own evidence", self.messages(r, "counted-traceable"))

    def test_a_run_count_the_record_contradicts_is_refused(self):
        r = record()
        r["latency"]["wall_minutes"] = 5
        self.assertIn("counted-traceable", self.rules(r))

    def test_a_count_that_says_nothing_about_what_it_is_about_is_refused(self):
        r = record()
        del r["quantities"]["wall_minutes"]["about"]
        self.assertIn("counted-traceable", self.rules(r))

    def test_counted_dollars_over_an_estimated_quantity_are_refused(self):
        r = record()
        r["quantities"]["wall_minutes"]["provenance"] = "estimated"
        r["quantities"]["wall_minutes"]["why"] = "the run was timed by a person"
        self.assertIn("cost-provenance", self.rules(r))

    def unmeasured(self, r):
        """A record whose priced quantities are unknown, which is when not_measured is honest."""
        r["latency"]["wall_minutes"] = None
        r["quantities"]["wall_minutes"].update({"value": None, "provenance": "not_measured",
                                                "why": "the record carries no wall time"})
        r["quantities"]["wall_minutes"].pop("in_record")
        r["quantities"]["tokens"].update({"value": None, "provenance": "not_measured",
                                          "why": "the record carries no metered-call count"})
        r["quantities"]["tokens"].pop("artifact")
        r["quantities"]["tokens"].pop("path")
        return r

    def test_unmeasured_dollars_need_a_reason_and_are_not_an_error(self):
        r = self.unmeasured(record())
        r["quantities"]["dollars"] = {"value": None, "provenance": "not_measured"}
        r["ratios"] = {"per_dollar": {"value": None, "provenance": "not_measured",
                                      "why": "the dollars are not measured"}}
        self.assertEqual(self.rules(r), ["cost-provenance"])
        self.assertIn("does not say why", self.messages(r, "cost-provenance"))

    def test_unmeasured_dollars_with_a_reason_hold_and_are_not_called_a_number(self):
        r = self.unmeasured(record())
        r["quantities"]["dollars"] = {"value": None, "provenance": "not_measured",
                                      "why": "the record carries no wall time"}
        r["ratios"] = {"per_dollar": {"value": None, "provenance": "not_measured",
                                      "why": "the dollars are not measured"}}
        self.assertEqual(cost.check(r, ARTIFACTS), [])

    def test_dollars_its_own_quantities_do_not_produce_are_refused(self):
        r = record()
        r["quantities"]["dollars"]["value"] = 0.50
        self.assertIn("cost-reproduces", self.rules(r))

    def test_dollars_marked_not_measured_over_counted_quantities_are_refused(self):
        r = record()
        r["quantities"]["dollars"] = {"value": None, "provenance": "not_measured",
                                      "why": "nobody wrote it down"}
        rules = self.rules(r)
        self.assertIn("cost-provenance", rules)
        self.assertIn("under-claiming", self.messages(r, "cost-provenance"))

    def test_a_refused_table_does_not_hide_an_unmeasured_dollar(self):
        r = self.unmeasured(record())
        del r["price_table"]["rows"][0]["checked_on"]
        r["quantities"]["dollars"] = {"value": None, "provenance": "not_measured",
                                      "why": "the record carries no wall time"}
        rules = self.rules(r)
        self.assertIn("table-date", rules)
        self.assertIn("cost-reproduces", rules)

    def test_a_refused_table_does_not_hide_a_dollar_claim(self):
        r = record()
        del r["price_table"]["rows"][0]["checked_on"]
        rules = self.rules(r)
        self.assertIn("table-date", rules)
        self.assertIn("cost-reproduces", rules)

    def test_a_counted_ratio_over_an_estimated_side_is_refused(self):
        r = record()
        r["quantities"]["wall_minutes"]["provenance"] = "estimated"
        r["quantities"]["wall_minutes"]["why"] = "timed by a person"
        r["quantities"]["dollars"]["provenance"] = "estimated"
        self.assertIn("ratio-provenance", self.rules(r))

    def test_a_ratio_that_does_not_say_what_is_under_it_is_refused(self):
        r = record()
        del r["ratios"]["per_dollar"]["inputs"]
        self.assertIn("ratio-provenance", self.rules(r))

    def test_the_money_is_reproduced_from_the_record_alone(self):
        rebuilt = cost.rederive(record(), ARTIFACTS)
        self.assertAlmostEqual(rebuilt["quantities"]["dollars"]["value"], 0.318, places=4)
        self.assertEqual(rebuilt["quantities"]["dollars"]["provenance"], "counted")
        self.assertAlmostEqual(rebuilt["ratios"]["per_dollar"]["value"], 2.5786, places=4)
        self.assertEqual(cost.check(rebuilt, ARTIFACTS), [])

    def test_a_record_someone_edited_no_longer_rederives(self):
        r = record()
        r["quantities"]["wall_minutes"]["value"] = 30
        r["latency"]["wall_minutes"] = 30
        rebuilt = cost.rederive(r, ARTIFACTS)
        self.assertNotAlmostEqual(rebuilt["quantities"]["dollars"]["value"],
                                  r["quantities"]["dollars"]["value"], places=4)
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
        r = record()
        r["quantities"]["dollars"]["value"] = 0.50
        root = self.write(r)
        code, printed = self.run_cli("cost", os.path.join(root, "record.json"), "--artifacts", root)
        self.assertEqual(code, 1, printed)
        self.assertIn("cost-reproduces", printed)

    def test_the_command_rederives_the_money_from_the_record_and_its_artifacts(self):
        root = self.write(record())
        code, printed = self.run_cli("cost", os.path.join(root, "record.json"),
                                     "--artifacts", root, "--rederive")
        self.assertEqual(code, 0, printed)
        rebuilt = json.loads(printed)
        self.assertAlmostEqual(rebuilt["quantities"]["dollars"]["value"], 0.318, places=4)


if __name__ == "__main__":
    unittest.main()
