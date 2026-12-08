import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from workledger.journal import create_journal, advance_journal, inspect_journal

MODELS = ("qwen/qwen3.5-9b", "deepseek/deepseek-v3.2", "anthropic/claude-haiku-5.5")
ENV = {"OPENROUTER_API_KEY": "dummy", "OWL_ALLOW_LIVE_SYNTHETIC": "YES"}

def transport(body, key):
    return {"model": body["model"], "choices": [{"message": {"content": "Synthetic ACK " + body["model"]}}], "usage": {"cost": 0.001, "total_tokens": 12}}

class JournalTests(unittest.TestCase):
    def test_init_cannot_erase_existing_progress(self):
        with tempfile.TemporaryDirectory() as td, patch.dict(os.environ, ENV):
            path = Path(td) / "journal.owlpack"
            create_journal(path, MODELS)
            advance_journal(path, execute=True, transport=transport)
            before = path.read_bytes()
            with self.assertRaises(FileExistsError):
                create_journal(path, MODELS)
            self.assertEqual(path.read_bytes(), before)

    def test_resume_between_separate_loads(self):
        with tempfile.TemporaryDirectory() as td, patch.dict(os.environ, ENV):
            path = Path(td) / "journal.owlpack"
            create_journal(path, MODELS)
            self.assertEqual(advance_journal(path, execute=True, transport=transport)["completed"], 1)
            self.assertEqual(inspect_journal(path)["next_index"], 1)
            self.assertEqual(advance_journal(path, execute=True, transport=transport)["completed"], 2)
            self.assertEqual(advance_journal(path, execute=True, transport=transport)["status"], "done")
            self.assertEqual(len(inspect_journal(path)["steps"]), 3)
            with self.assertRaises(RuntimeError):
                advance_journal(path, execute=True, transport=transport)

    def test_failed_provider_is_not_retried(self):
        with tempfile.TemporaryDirectory() as td, patch.dict(os.environ, ENV):
            path = Path(td) / "journal.owlpack"
            create_journal(path, MODELS)
            with self.assertRaises(ConnectionError):
                advance_journal(path, execute=True, transport=lambda b, k: (_ for _ in ()).throw(ConnectionError("simulated outage")))
            self.assertEqual(inspect_journal(path)["phase"], "blocked")
            with self.assertRaises(RuntimeError):
                advance_journal(path, execute=True, transport=transport)

    def test_abrupt_interrupt_remains_uncertain(self):
        with tempfile.TemporaryDirectory() as td, patch.dict(os.environ, ENV):
            path = Path(td) / "journal.owlpack"
            create_journal(path, MODELS)
            with self.assertRaises(KeyboardInterrupt):
                advance_journal(path, execute=True, transport=lambda b,k: (_ for _ in ()).throw(KeyboardInterrupt()))
            self.assertEqual(inspect_journal(path)["phase"], "in_flight")
            with self.assertRaises(RuntimeError):
                advance_journal(path, execute=True, transport=transport)

    def test_dry_run_does_not_mutate(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "journal.owlpack"
            create_journal(path, MODELS)
            before = path.read_bytes()
            self.assertEqual(advance_journal(path)["status"], "dry_run")
            self.assertEqual(path.read_bytes(), before)

    def test_budget_failure_blocks(self):
        with tempfile.TemporaryDirectory() as td, patch.dict(os.environ, ENV):
            path = Path(td) / "journal.owlpack"
            create_journal(path, MODELS)
            expensive = lambda b,k: {"choices":[{"message":{"content":"ACK"}}],"usage":{"cost":0.10}}
            with self.assertRaises(ValueError):
                advance_journal(path, execute=True, transport=expensive)
            self.assertEqual(inspect_journal(path)["phase"], "blocked")

if __name__ == "__main__":
    unittest.main()
