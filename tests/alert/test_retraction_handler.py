"""Unit tests for alert retraction handling."""

import os
import sys
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from src.alert.retraction_handler import handle_retraction
from src.alert.voevent_parser import parse_alert


class _FakeCursor:
    def __init__(self, exists: bool):
        self.exists = exists
        self.executed = []

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def execute(self, query, params=None):
        self.executed.append((query, params))

    def fetchone(self):
        return (1,) if self.exists else None


class _FakeConn:
    def __init__(self, exists: bool):
        self.cursor_obj = _FakeCursor(exists)
        self.committed = False

    def cursor(self):
        return self.cursor_obj

    def commit(self):
        self.committed = True


class TestRetractionHandler(unittest.TestCase):
    def test_retraction_updates_existing_event(self):
        alert = parse_alert('{"superevent_id": "S230529ay", "alert_type": "RETRACTION"}')
        conn = _FakeConn(exists=True)
        changed = handle_retraction(conn, alert, delete_candidates=True)
        self.assertTrue(changed)
        self.assertTrue(conn.committed)
        queries = " ".join(q for q, _ in conn.cursor_obj.executed)
        self.assertIn("DELETE FROM candidate", queries)
        self.assertIn("UPDATE event SET pipeline_status", queries)

    def test_non_retraction_is_noop(self):
        alert = parse_alert('{"superevent_id": "S230529ay", "alert_type": "INITIAL"}')
        conn = _FakeConn(exists=False)
        self.assertFalse(handle_retraction(conn, alert))


if __name__ == "__main__":
    unittest.main()
