"""The independent checker accepts live appends but rejects prior-text loss."""
import unittest
from qa.rc_review.large_codex_history_oracle import assert_snapshot_bounds


class LargeHistoryOracleTests(unittest.TestCase):
    def test_source_exact_append_between_reference_captures_is_valid(self):
        assert_snapshot_bounds(['a','b'],['a','b','c'],['a','b','c','d'])
        assert_snapshot_bounds([],[],[])

    def test_loss_reordering_fabrication_and_future_records_are_rejected(self):
        for actual in (['a'],['b','a'],['a','b','forged'],['a','b','c','future']):
            with self.assertRaises(AssertionError):
                assert_snapshot_bounds(['a','b'],actual,['a','b','c'])


if __name__=='__main__':unittest.main()
