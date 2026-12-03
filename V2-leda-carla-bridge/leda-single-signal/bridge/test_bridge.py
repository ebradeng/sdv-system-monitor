import json
import os
import tempfile
import unittest
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import patch

import kuksa_to_zenoh
import zenoh_to_http

TS = datetime(2026, 1, 1, tzinfo=timezone.utc)


class EncodeUpdateTests(unittest.TestCase):
    def test_value_type_and_timestamp_are_preserved(self):
        payload = kuksa_to_zenoh.encode_update(SimpleNamespace(value=32.5, timestamp=TS))
        self.assertEqual(
            json.loads(payload), {"value": 32.5, "timestamp": "2026-01-01T00:00:00+00:00"}
        )

    def test_unsendable_updates_are_rejected(self):
        for value, timestamp in [(None, TS), (float("nan"), TS), (1, None)]:
            with self.subTest(value=value):
                self.assertIsNone(
                    kuksa_to_zenoh.encode_update(SimpleNamespace(value=value, timestamp=timestamp))
                )


class AllowlistTests(unittest.TestCase):
    def test_parse(self):
        self.assertEqual(kuksa_to_zenoh.parse_allowlist(" A , B,"), {"A", "B"})
        self.assertIsNone(kuksa_to_zenoh.parse_allowlist("*"))

    def test_discover_filters(self):
        entry = SimpleNamespace(entry_type=2)
        metadata = {"Vehicle.Speed": entry, "Vehicle.OBD.EngineLoad": entry}
        client = SimpleNamespace(get_metadata=lambda _: metadata)
        forwarder = kuksa_to_zenoh.Forwarder("h", 1, None, {"Vehicle.Speed"})
        self.assertEqual(forwarder.discover(client), {"Vehicle.Speed"})


class HttpPayloadTests(unittest.TestCase):
    raw = json.dumps({"value": True, "timestamp": "2026-01-01T00:00:00+00:00"})

    def test_contract_fields_and_typed_value(self):
        body = json.loads(zenoh_to_http.make_payload("1", "Vehicle/Speed", self.raw))
        self.assertEqual(
            body,
            {
                "vehicleId": "1",
                "signal": "Vehicle.Speed",
                "value": True,
                "timestamp": "2026-01-01T00:00:00+00:00",
            },
        )

    def test_invalid_updates_are_rejected(self):
        bad = [
            ("", "Vehicle/Speed", self.raw),
            ("1", "Other/Speed", self.raw),
            ("1", "Vehicle/Speed", '{"value": NaN, "timestamp": "2026-01-01T00:00:00+00:00"}'),
            ("1", "Vehicle/Speed", '{"value": 1, "timestamp": "2026-01-01T00:00:00"}'),
            ("1", "Vehicle/Speed", '{"value": 1}'),
        ]
        for args in bad:
            with self.subTest(args=args), self.assertRaises((ValueError, KeyError)):
                zenoh_to_http.make_payload(*args)

    def test_forward_posts_and_drops_invalid_without_raising(self):
        with patch("zenoh_to_http.urllib.request.urlopen") as send:
            send.return_value.__enter__.return_value.status = 200
            zenoh_to_http.forward("1", "Vehicle/Speed", self.raw, "http://example.test")
            zenoh_to_http.forward("1", "Vehicle/Speed", "not json", "http://example.test")
        self.assertEqual(send.call_count, 1)
        self.assertEqual(send.call_args.args[0].full_url, "http://example.test")
        self.assertIsNone(send.call_args.args[0].get_header("X-api-key"))

    def test_api_key_is_sent_as_header_and_read_from_file(self):
        with tempfile.NamedTemporaryFile("w", suffix=".key", delete=False) as key_file:
            key_file.write("secret\n")
        try:
            self.assertEqual(zenoh_to_http.read_api_key(key_file.name), "secret")
        finally:
            os.unlink(key_file.name)
        self.assertIsNone(zenoh_to_http.read_api_key(None))
        with patch("zenoh_to_http.urllib.request.urlopen") as send:
            send.return_value.__enter__.return_value.status = 200
            zenoh_to_http.forward("1", "Vehicle/Speed", self.raw, "https://example.test", "secret")
        self.assertEqual(send.call_args.args[0].get_header("X-api-key"), "secret")


if __name__ == "__main__":
    unittest.main()
