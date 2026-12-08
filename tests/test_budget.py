import unittest
from workledger.budget import cost_usd, enforce_budget

class BudgetTests(unittest.TestCase):
    def test_cost(self):
        self.assertEqual(str(cost_usd({"cost": 0.003})), "0.003")

    def test_missing_cost_fails_closed(self):
        with self.assertRaises(ValueError):
            cost_usd({"total_tokens": 9})

    def test_budget_exceeded(self):
        with self.assertRaises(ValueError):
            enforce_budget([{"status": "inferred", "usage": {"cost": 0.051}}])

    def test_budget_allowed(self):
        self.assertEqual(enforce_budget([{"status": "inferred", "usage": {"cost": 0.002}}]), "0.002")

if __name__ == "__main__":
    unittest.main()
