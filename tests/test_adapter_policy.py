import importlib.util
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = "zalo_personal_test"
SPEC = importlib.util.spec_from_file_location(PACKAGE, ROOT / "__init__.py", submodule_search_locations=[str(ROOT)])
MODULE = importlib.util.module_from_spec(SPEC)
sys.modules[PACKAGE] = MODULE
assert SPEC.loader is not None
SPEC.loader.exec_module(MODULE)
ADAPTER = sys.modules[f"{PACKAGE}.adapter"].ZaloPersonalAdapter


class AdapterPolicyTests(unittest.TestCase):
    def setUp(self):
        self.adapter = ADAPTER.__new__(ADAPTER)
        self.adapter.own_id = "bot-id"
        self.adapter.extra = {
            "allowed_users": ["dm-ok"],
            "allowed_groups": {"group-ok": {"enabled": True, "require_mention": True}},
        }

    def test_dm_allowlist_is_fail_closed(self):
        self.assertTrue(self.adapter._allowed({"threadType": "user", "senderId": "dm-ok"}))
        self.assertFalse(self.adapter._allowed({"threadType": "user", "senderId": "unknown"}))

    def test_group_requires_allowlist_and_mention(self):
        event = {"threadType": "group", "threadId": "group-ok", "mentions": ["bot-id"]}
        self.assertTrue(self.adapter._allowed(event))
        self.assertFalse(self.adapter._allowed({**event, "mentions": []}))
        self.assertFalse(self.adapter._allowed({**event, "threadId": "group-denied"}))
