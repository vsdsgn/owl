"""Regression tests: a numeric selection is accepted only if every token is valid.

A mixture such as "1,999" must never silently select the valid subset; the
whole answer is rejected and the user is prompted again (or the wizard gives
up after the retry budget).
"""
import io
import unittest

from workledger.quickstart import _choose

OPTIONS = ["alpha", "beta", "gamma"]


class _Reader:
    """Feeds scripted answers and records how many prompts were shown."""

    def __init__(self, *answers):
        self._answers = list(answers)
        self.prompts = []

    def __call__(self, prompt):
        self.prompts.append(prompt)
        if not self._answers:
            raise AssertionError("_choose prompted more times than scripted")
        return self._answers.pop(0)


def _run(reader, **kwargs):
    out = io.StringIO()
    result = _choose(list(OPTIONS), "Select: ", reader, out, **kwargs)
    return result, out


INVALID_MIXTURES = [
    "1,999",      # out of range alongside a valid choice
    "999,1",      # order must not matter
    "1,0",        # zero is not a listed number
    "1,-1",       # negative is not a listed number
    "1,x",        # non-numeric token
    "1,2x",       # partially numeric token
    "1,,2",       # empty token in the middle
    "1,",         # trailing empty token
    ",1",         # leading empty token
    "1, ,2",      # whitespace-only token
]


class SingleSelectionIntegrityTests(unittest.TestCase):
    def test_mixed_invalid_tokens_reject_whole_answer_and_reprompt(self):
        for bad in INVALID_MIXTURES + ["999", "0", "x", ""]:
            with self.subTest(answer=bad):
                reader = _Reader(bad, "2")
                result, _ = _run(reader)
                self.assertEqual(result, "beta")
                self.assertEqual(len(reader.prompts), 2)

    def test_repeated_invalid_mixture_never_selects_valid_subset(self):
        reader = _Reader("1,999", "1,999", "1,999")
        with self.assertRaisesRegex(ValueError, "invalid selection"):
            _run(reader)
        self.assertEqual(len(reader.prompts), 3)

    def test_valid_number_with_surrounding_whitespace_is_accepted(self):
        reader = _Reader("  3  ")
        result, _ = _run(reader)
        self.assertEqual(result, "gamma")
        self.assertEqual(len(reader.prompts), 1)

    def test_more_than_one_valid_number_is_still_rejected(self):
        reader = _Reader("1,2", "1")
        result, _ = _run(reader)
        self.assertEqual(result, "alpha")
        self.assertEqual(len(reader.prompts), 2)

    def test_cancellation_still_works(self):
        for word in ("q", "Q", "quit", " back "):
            with self.subTest(word=word):
                with self.assertRaisesRegex(ValueError, "cancelled by user"):
                    _run(_Reader(word))

    def test_cancellation_after_rejected_mixture(self):
        reader = _Reader("1,999", "q")
        with self.assertRaisesRegex(ValueError, "cancelled by user"):
            _run(reader)
        self.assertEqual(len(reader.prompts), 2)


class MultipleSelectionIntegrityTests(unittest.TestCase):
    def test_mixed_invalid_tokens_reject_whole_answer_and_reprompt(self):
        for bad in INVALID_MIXTURES + ["1,2,999", "999", "0"]:
            with self.subTest(answer=bad):
                reader = _Reader(bad, "2,3")
                result, _ = _run(reader, multiple=True)
                self.assertEqual(result, ["beta", "gamma"])
                self.assertEqual(len(reader.prompts), 2)

    def test_repeated_invalid_mixture_never_selects_valid_subset(self):
        reader = _Reader("1,999", "2,,3", "3,x")
        with self.assertRaisesRegex(ValueError, "invalid selection"):
            _run(reader, multiple=True)
        self.assertEqual(len(reader.prompts), 3)

    def test_invalid_mixture_is_not_replaced_by_defaults(self):
        reader = _Reader("1,999", "1,999", "1,999")
        with self.assertRaisesRegex(ValueError, "invalid selection"):
            _run(reader, multiple=True, default_all=True)
        reader = _Reader("1,999", "1,999", "1,999")
        with self.assertRaisesRegex(ValueError, "invalid selection"):
            _run(reader, multiple=True, default_items=["gamma"])

    def test_whitespace_around_commas_is_accepted(self):
        for good in ("1,3", "1 ,3", "1, 3", " 1 , 3 ", "\t1,\t3\t"):
            with self.subTest(answer=good):
                reader = _Reader(good)
                result, _ = _run(reader, multiple=True)
                self.assertEqual(result, ["alpha", "gamma"])
                self.assertEqual(len(reader.prompts), 1)

    def test_duplicates_still_rejected(self):
        reader = _Reader("2, 2", "2")
        result, _ = _run(reader, multiple=True)
        self.assertEqual(result, ["beta"])
        self.assertEqual(len(reader.prompts), 2)

    def test_existing_shortcuts_still_work(self):
        self.assertEqual(_run(_Reader("all"), multiple=True)[0], OPTIONS)
        self.assertEqual(
            _run(_Reader(""), multiple=True, default_all=True)[0], OPTIONS)
        self.assertEqual(
            _run(_Reader(""), multiple=True, default_items=["gamma"])[0],
            ["gamma"])

    def test_cancellation_still_works(self):
        for word in ("q", "quit", "BACK"):
            with self.subTest(word=word):
                with self.assertRaisesRegex(ValueError, "cancelled by user"):
                    _run(_Reader(word), multiple=True)

    def test_cancellation_after_rejected_mixture(self):
        reader = _Reader("2,,3", "quit")
        with self.assertRaisesRegex(ValueError, "cancelled by user"):
            _run(reader, multiple=True)
        self.assertEqual(len(reader.prompts), 2)


if __name__ == "__main__":
    unittest.main()
