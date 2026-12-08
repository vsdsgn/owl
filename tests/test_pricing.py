import unittest
from decimal import Decimal
from workledger.pricing import estimate_upper, check_pre_request

class PricingTests(unittest.TestCase):
    def setUp(self):
        self.catalogue = {
            "qwen/qwen3.5-9b": {"pricing": {"prompt": "0.00000017", "completion": "0.00000025"}},
            "deepseek/deepseek-v3.2": {"pricing": {"prompt": "0.00000028", "completion": "0.00000042"}},
            "anthropic/claude-haiku-5.5": {"pricing": {"prompt": "0.0000001", "completion": "0.0000005"}},
        }
        self.messages = [{"role": "user", "content": "synthetic handoff"}]

    def test_priced_quote(self):
        quote = check_pre_request("qwen/qwen3.5-9b", self.messages, [], catalogue=self.catalogue)
        self.assertGreater(Decimal(quote["estimated_upper_usd"]), Decimal("0"))
        self.assertLess(Decimal(quote["estimated_upper_usd"]), Decimal("0.05"))

    def test_missing_model_blocks(self):
        with self.assertRaises(ValueError):
            estimate_upper("qwen/qwen3.5-9b", self.messages, {})

    def test_absent_pricing_blocks(self):
        with self.assertRaises(ValueError):
            estimate_upper("qwen/qwen3.5-9b", self.messages, {"qwen/qwen3.5-9b": {}})

    def test_high_price_blocks(self):
        costly = {"qwen/qwen3.5-9b": {"pricing": {"prompt": "0.1", "completion": "0.1"}}}
        with self.assertRaises(ValueError):
            check_pre_request("qwen/qwen3.5-9b", self.messages, [], catalogue=costly)

    def test_prior_spend_counts(self):
        spent = [{"status": "inferred", "usage": {"cost": 0.049999}}]
        with self.assertRaises(ValueError):
            check_pre_request("qwen/qwen3.5-9b", self.messages, spent, catalogue=self.catalogue)

if __name__ == "__main__":
    unittest.main()
