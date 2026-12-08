"""Public-facing importer and response lineage security regressions."""
import copy
import unittest

from tests.test_chatgpt_import import ChatGPTImportTests
from workledger.chatgpt_import import audit_conversation, import_conversation
from workledger.vendor_requests import (
    GOAL_PREFIX, append_supplied_response, build_request,
)
from workledger.provider_response_projection import append_with_declared_loss


class PublicCoreSecurityTests(unittest.TestCase):
    def test_reject_tool_directed_chatgpt_turns_without_flattening(self):
        for location in ("message", "author"):
            for field, value in (("recipient", "python"), ("name", "python"),
                                 ("to", "browser")):
                if field == "name" and location == "message":
                    continue
                with self.subTest(location=location, field=field):
                    data = ChatGPTImportTests().fixture()
                    msg = data[0]["mapping"]["b"]["message"]
                    msg if location == "message" else msg["author"]
                    target = msg if location == "message" else msg["author"]
                    target[field] = value
                    report = audit_conversation(data, "conv-1")
                    if field == "to" and location == "author":
                        # Unknown author keys are handled only by the audit;
                        # not every exported metadata field is semantic.
                        continue
                    self.assertFalse(report["selected_text_importable"])
                    with self.assertRaises(ValueError):
                        import_conversation(data, "conv-1", "Continue")

    def test_missing_selected_branch_parent_or_message_is_refused(self):
        for name in ("parent", "message"):
            with self.subTest(name=name):
                data = ChatGPTImportTests().fixture()
                del data[0]["mapping"]["a"][name]
                with self.assertRaisesRegex(ValueError, "incomplete"):
                    audit_conversation(data, "conv-1")
                with self.assertRaises(ValueError):
                    import_conversation(data, "conv-1", "Continue")

    def test_oversized_chatgpt_turn_does_not_pass_audit(self):
        data = ChatGPTImportTests().fixture(parts=["x" * 100001])
        report = audit_conversation(data, "conv-1")
        self.assertEqual(report["rejected_selected_messages"], 1)
        self.assertFalse(report["selected_text_importable"])
        with self.assertRaises(ValueError):
            import_conversation(data, "conv-1", "Continue")

    def test_provider_answer_records_transmitted_goal_on_last_user_turn(self):
        for provider in ("openai", "openrouter"):
            with self.subTest(provider=provider):
                source = {
                    "schema": "owl-context-envelope-1",
                    "source": "synthetic-public-contract",
                    "goal": "Name an invariant.",
                    "messages": [{"role": "user", "content": "Review tasks"}],
                    "tool_events": [], "attachments": [],
                }
                before = copy.deepcopy(source)
                sent = build_request(source, provider, "synthetic-model")
                response = {
                    "choices": [{"finish_reason": "stop",
                                 "message": {"role": "assistant",
                                             "content": "Identifiers stay stable."}}]
                }
                result = append_supplied_response(source, provider, response)
                self.assertEqual(source, before)
                saved = result["envelope"]
                self.assertEqual(saved["messages"][-2],
                                 sent["body"]["messages"][-1])
                self.assertEqual(saved["messages"][-1]["role"], "assistant")
                self.assertEqual(len(saved["messages"]), 2)
                following = build_request(saved, provider, "synthetic-model")
                self.assertEqual(following["body"]["messages"][-3],
                                 sent["body"]["messages"][-1])

    def test_loss_audit_projection_also_persists_goal(self):
        source = {
            "schema": "owl-context-envelope-1",
            "source": "synthetic-public-contract",
            "goal": "Continue safely.",
            "messages": [{"role": "user", "content": "Please review"}],
            "tool_events": [], "attachments": [],
        }
        supplied = {
            "choices": [{"finish_reason": "stop", "message": {
                "role": "assistant", "content": "Review complete",
                "reasoning_details": [{"type": "reasoning.text", "text": "private"}],
            }}]
        }
        updated, receipt = append_with_declared_loss(
            source, "openrouter", supplied, allow_reasoning_loss=True)
        self.assertEqual(updated["messages"][-2]["content"],
                         "Please review\n\n" + GOAL_PREFIX + "Continue safely.")
        self.assertEqual(receipt["hidden_reasoning_field_names_dropped"],
                         ["reasoning_details"])


if __name__ == "__main__":
    unittest.main()
