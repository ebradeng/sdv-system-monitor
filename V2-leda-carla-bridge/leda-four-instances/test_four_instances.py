import importlib
import json
import sys
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import bridge
import receiver


class RoutingTests(unittest.TestCase):
    def setUp(self):
        self.router = bridge.Router({"1": 15556, "2": 15557, "3": 15558, "4": 15559})

    def test_fixed_mapping_and_unavailable_vehicles_are_isolated(self):
        calls = []

        class FakeClient:
            def __init__(self, host, port, **kwargs):
                calls.append((host, port))

            def __enter__(self):
                return self

            def __exit__(self, *args):
                pass

            def set_current_values(self, values, **kwargs):
                calls.append({path: dp.value for path, dp in values.items()})

        self.router.vehicles["1"].ready = True
        self.router.vehicles["3"].ready = True
        with patch.object(bridge, "VSSClient", FakeClient):
            self.assertTrue(self.router.route({"vehicleId": "1", "signals": {"Vehicle.Speed": 10}}))
            self.assertFalse(self.router.route({"vehicleId": "2", "signals": {"Vehicle.Speed": 20}}))
            self.assertTrue(self.router.route({"vehicleId": "3", "signals": {"Vehicle.Speed": 30}}))
        self.assertEqual(calls, [
            ("127.0.0.1", 15556), {"Vehicle.Speed": 10},
            ("127.0.0.1", 15558), {"Vehicle.Speed": 30},
        ])

    def test_health_requires_docker_and_kuksa_and_recovers(self):
        vehicle = self.router.vehicles["2"]
        with patch.object(bridge, "docker_healthy", return_value=False), \
             patch.object(bridge, "probe_kuksa") as probe:
            vehicle.check()
            self.assertFalse(vehicle.ready)
            probe.assert_not_called()
        with patch.object(bridge, "docker_healthy", return_value=True), \
             patch.object(bridge, "probe_kuksa", side_effect=RuntimeError("down")):
            vehicle.check()
            self.assertFalse(vehicle.ready)
        with patch.object(bridge, "docker_healthy", return_value=True), \
             patch.object(bridge, "probe_kuksa") as probe:
            vehicle.check()
            self.assertTrue(vehicle.ready)
            probe.assert_called_once_with(15557)

    def test_invalid_messages_and_duplicate_ports_are_rejected(self):
        bad = [
            {"vehicleId": "5", "signals": {"Vehicle.Speed": 1}},
            {"vehicleId": 1, "signals": {"Vehicle.Speed": 1}},
            {"vehicleId": "1", "signals": {"Vehicle.Speed": float("nan")}},
            {"vehicleId": "1", "signals": {"Bad": 1}},
            {"vehicleId": "1", "signals": {}},
        ]
        for payload in bad:
            with self.subTest(payload=payload), self.assertRaises(ValueError):
                self.router.route(payload)
        with patch.dict("os.environ", {"KUKSA_PORT_2": "15556"}), self.assertRaises(ValueError):
            bridge.configured_ports()

    def test_busy_vehicle_drops_instead_of_waiting(self):
        vehicle = self.router.vehicles["1"]
        vehicle.ready = True
        vehicle.write_lock.acquire()
        try:
            self.assertFalse(vehicle.write({"Vehicle.Speed": 1}))
        finally:
            vehicle.write_lock.release()

    def test_http_endpoint_reports_invalid_and_unavailable_updates(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), bridge.Handler)
        server.router = self.router
        thread = threading.Thread(target=server.serve_forever)
        thread.start()
        try:
            url = f"http://127.0.0.1:{server.server_port}/updates"
            for payload, expected in [
                ({"vehicleId": "2", "signals": {"Vehicle.Speed": 10}}, 503),
                ({"vehicleId": "9", "signals": {"Vehicle.Speed": 10}}, 400),
            ]:
                request = urllib.request.Request(url, data=json.dumps(payload).encode())
                with self.assertRaises(urllib.error.HTTPError) as error:
                    urllib.request.urlopen(request, timeout=2)
                self.assertEqual(error.exception.code, expected)
            with patch.object(self.router.vehicles["3"], "write", return_value=True) as write:
                body = {"vehicleId": "3", "signals": {"Vehicle.Speed": 42.5}}
                request = urllib.request.Request(url, data=json.dumps(body).encode())
                with urllib.request.urlopen(request, timeout=2) as response:
                    self.assertEqual(response.status, 200)
                write.assert_called_once_with({"Vehicle.Speed": 42.5})
        finally:
            server.shutdown()
            thread.join()
            server.server_close()


class ReceiverTests(unittest.TestCase):
    def test_payload_and_timestamp_validation(self):
        valid = {"vehicleId": "4", "signal": "Vehicle.Speed", "value": 2.5,
                 "timestamp": "2026-01-01T00:00:00+00:00"}
        receiver.validate(valid)
        for change in [
            {"vehicleId": "5"}, {"value": float("nan")}, {"timestamp": "2026-01-01T00:00:00"},
            {"signal": "Other.Signal"},
        ]:
            with self.subTest(change=change), self.assertRaises(ValueError):
                receiver.validate(dict(valid, **change))


class CarlaTests(unittest.TestCase):
    def test_four_cars_get_distinct_ids_and_are_destroyed(self):
        fake_carla = SimpleNamespace(Client=MagicMock())
        with patch.dict(sys.modules, {"carla": fake_carla}):
            carla_four = importlib.import_module("carla_four")
        client = fake_carla.Client.return_value
        world = client.get_world.return_value
        world.get_map.return_value.get_spawn_points.return_value = [
            SimpleNamespace(location=i) for i in range(4)
        ]
        blueprint = MagicMock()
        blueprint.has_attribute.return_value = True
        blueprint.get_attribute.return_value = "car"
        world.get_blueprint_library.return_value.filter.return_value = [blueprint]
        cars = [MagicMock(type_id=f"car{i}") for i in range(4)]
        world.try_spawn_actor.side_effect = cars
        world.wait_for_tick.side_effect = [None, KeyboardInterrupt()]
        with patch.object(carla_four, "readings", return_value={"Vehicle.Speed": 10}), \
             patch.object(carla_four, "send") as send:
            carla_four.main()
        self.assertEqual({call.args[0] for call in send.call_args_list}, {"1", "2", "3", "4"})
        for car in cars:
            car.set_autopilot.assert_called_once()
            car.destroy.assert_called_once()


if __name__ == "__main__":
    unittest.main()
