"""The adapter is tested like the guard: the record it produces has to pass, and a dishonest
trueline record has to fail after the translation rather than be laundered by it."""
import unittest

from basis import cost
from basis.cost_adapters import from_trueline

PRICES = {"format": "trueline-prices/1", "rows": [
    {"sku": "local", "unit": "minute", "usd": 0.0, "per": 1,
     "source": "this repository: the fast path calls no metered service",
     "checked_on": "2026-12-28"},
    {"sku": "tokens", "unit": "tokens", "usd": 2.5, "per": 1000000,
     "source": "a vendor page", "checked_on": "2026-12-01"},
]}


def trueline(dollars=None, review=None, tokens=None, recorded="2026-12-18T16:25:03",
             priced_on="2026-12-18"):
    return {
        "format": "trueline-cost/1",
        "run": {"record": "fixtures/baseline/baseline.json", "recorded_at": recorded,
                "priced_on": priced_on},
        "quantities": {
            "tokens": tokens or {"value": 0, "unit": "tokens", "provenance": "counted",
                                 "basis": "no arm contacts a metered endpoint"},
            "dollars": dollars or {"value": None, "provenance": "not_measured",
                                   "price_row": "local", "price_checked_on": "2026-12-28",
                                   "why": "the record carries no wall time"},
            "review_minutes": review or {"value": None, "provenance": "not_measured",
                                         "why": "no run record can know it"},
        },
        "quality": {"recall": 1.0, "provenance": "counted"},
        "not_measured": [{"ratio": "questions passing per dollar",
                          "why": "the dollars are not measured"}],
    }


class AdapterTest(unittest.TestCase):
    def test_the_unmeasured_record_translates_and_holds(self):
        mapped = from_trueline(trueline(), PRICES)
        self.assertEqual(cost.check(mapped, {}), [])

    def test_the_billed_minutes_record_translates_and_holds(self):
        dollars = {"value": 0.0, "provenance": "estimated", "price_row": "local",
                   "price_checked_on": "2026-12-28", "billed_minutes": 3, "usd_per_minute": 0.0,
                   "why": "the price row was read after the run"}
        mapped = from_trueline(trueline(dollars=dollars), PRICES)
        self.assertEqual(cost.check(mapped, {}), [])

    def test_a_counted_dollar_priced_after_the_run_still_fails_after_translation(self):
        dollars = {"value": 0.0, "provenance": "counted", "price_row": "local",
                   "price_checked_on": "2026-12-28", "billed_minutes": 3, "usd_per_minute": 0.0}
        mapped = from_trueline(trueline(dollars=dollars), PRICES)
        rules = [rule for rule, _ in cost.check(mapped, {})]
        self.assertIn("table-date", rules)

    def test_a_world_count_is_not_laundered_into_a_run_count(self):
        # the adapter marks trueline's token count as about the run because that is what it claims;
        # if a record ever says the count came from a provider, the adapter cannot make it true
        mapped = from_trueline(trueline(), PRICES)
        self.assertEqual(mapped["quantities"]["tokens"]["about"], "run")
        self.assertEqual(mapped["quantities"]["tokens"]["in_record"], "quantities.tokens.value")

    def test_the_adapter_refuses_a_format_it_does_not_read(self):
        with self.assertRaises(ValueError):
            from_trueline({"format": "trueline-cost/2"}, PRICES)


if __name__ == "__main__":
    unittest.main()
