import unittest

from workledger.adapters import export_handoff, import_handoff


class AdapterSafetyTests(unittest.TestCase):
    def test_extensions_are_not_silently_discarded(self):
        messages = [{"role": "user", "content": "hello", "extensions": {"vendor": {"token": "opaque"}}}]
        with self.assertRaises(ValueError):
            export_handoff(messages, "task", "openai", "anthropic")

    def test_developer_role_is_not_merged_into_system(self):
        messages = [{"role": "developer", "content": "distinct higher priority instruction"},
                    {"role": "user", "content": "task"}]
        for target in ("anthropic", "google"):
            with self.subTest(target=target):
                handoff = export_handoff(messages, "task", "openai", target)
                with self.assertRaisesRegex(ValueError, "lossy conversion"):
                    import_handoff(handoff, target)

    def test_multiple_system_messages_rejected(self):
        messages = [{"role": "system", "content": "one"}, {"role": "system", "content": "two"},
                    {"role": "user", "content": "go"}]
        for target in ("anthropic", "google"):
            with self.subTest(target=target):
                handoff = export_handoff(messages, "task", "openai", target)
                with self.assertRaises(ValueError):
                    import_handoff(handoff, target)

    def test_google_same_role_turns_rejected(self):
        messages = [{"role": "user", "content": "first"}, {"role": "user", "content": "second"}]
        handoff = export_handoff(messages, "task", "openai", "google")
        with self.assertRaises(ValueError):
            import_handoff(handoff, "google")

    def test_simple_turns_still_supported(self):
        messages = [{"role": "system", "content": "policy"}, {"role": "user", "content": "hello"},
                    {"role": "assistant", "content": "world"}]
        for target in ("anthropic", "google", "openrouter"):
            with self.subTest(target=target):
                handoff = export_handoff(messages, "task", "openai", target)
                self.assertIsInstance(import_handoff(handoff, target), dict)


if __name__ == "__main__":
    unittest.main()
