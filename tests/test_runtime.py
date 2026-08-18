import tempfile
import unittest
from pathlib import Path

from runtime import StateStore, atomic_json_write, needs_handoff, split_text


class RuntimeTests(unittest.TestCase):
    def test_dedup_peer_pause_and_resume(self):
        with tempfile.TemporaryDirectory() as directory:
            store = StateStore(Path(directory) / "state.sqlite3")
            self.assertTrue(store.claim_event("event-1"))
            self.assertFalse(store.claim_event("event-1"))
            store.record_peer("thread", "user", "customer", "Customer")
            self.assertEqual(store.peers()[0][2], "customer")
            store.pause("thread", "customer", seconds=60)
            self.assertTrue(store.is_paused("thread", "customer"))
            store.resume("thread", "customer")
            self.assertFalse(store.is_paused("thread", "customer"))
            store.close()

    def test_json_write_and_text_helpers(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "credentials.json"
            atomic_json_write(target, {"cookie": ["redacted"]})
            self.assertTrue(target.exists())
        self.assertTrue(needs_handoff("Tôi muốn hoàn tiền"))
        self.assertFalse(needs_handoff("Sản phẩm có gì?"))
        self.assertTrue(all(len(chunk) <= 120 for chunk in split_text("xin chào " * 500, 120)))
