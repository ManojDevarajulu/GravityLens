"""Consumer loop and GCN credential handling. The broker is the only thing faked."""

import os
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from src.alert import kafka_consumer


class _Message:
    def __init__(self, value):
        self._value = value

    def error(self):
        return None

    def value(self):
        return self._value


class _Broker:
    def __init__(self, values):
        self.messages = [_Message(v) for v in values]
        self.closed = False

    def subscribe(self, topics):
        self.topics = topics

    def poll(self, timeout):
        return self.messages.pop(0)

    def close(self):
        self.closed = True


class TestKafkaLoop(unittest.TestCase):
    def test_malformed_alert_does_not_stop_the_loop(self):
        ignored = b'{"superevent_id": "S2", "alert_type": "INITIAL", "event": {"classification": {"BBH": 1}}}'
        broker = _Broker([b"not an alert", ignored])
        released = []
        with self.assertLogs(kafka_consumer.logger, "ERROR") as logs:
            kafka_consumer.run_kafka_loop(
                consumer=broker, acquire=object, release=released.append, max_messages=2
            )
        self.assertEqual(len(released), 2)
        self.assertEqual(len(logs.records), 1)
        self.assertEqual(broker.topics, ["igwn.gwalert"])
        self.assertTrue(broker.closed)

    def test_missing_gcn_credentials_raise_a_clear_error(self):
        with patch.dict(os.environ, {"GCN_CLIENT_ID": "", "GCN_CLIENT_SECRET": ""}):
            with self.assertRaisesRegex(RuntimeError, "GCN_CLIENT_ID"):
                kafka_consumer.build_gcn_consumer()


if __name__ == "__main__":
    unittest.main()
