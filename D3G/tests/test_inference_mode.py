import json
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from server import mqtt_receiver
from server.mqtt_receiver import CameraConfig, MqttReceiver


class InferenceModeTests(unittest.TestCase):
    def setUp(self) -> None:
        self.client = Mock()
        self.client.is_connected.return_value = True
        self.client.publish.return_value = SimpleNamespace(rc=mqtt_receiver.mqtt.MQTT_ERR_SUCCESS)
        self.client_patch = patch("server.mqtt_receiver.mqtt.Client", return_value=self.client)
        self.client_patch.start()
        self.addCleanup(self.client_patch.stop)
        self.receiver = MqttReceiver(
            "localhost",
            1883,
            {
                "camera1": CameraConfig(
                    "topst/camera/frame", "topst/ai-g/result", ("helmet", "vest"), frozenset(),
                ),
                "camera2": CameraConfig(
                    "topst/camera2/frame", "topst/ai-g/result", ("helmet", "vest"), frozenset(),
                ),
            },
            "topst/+/result",
        )

    def test_mode_change_is_published_and_reported(self) -> None:
        self.assertTrue(self.receiver.set_inference_mode(False, True))
        self.client.publish.assert_called_once_with(
            "topst/inference/mode", b"fire", qos=1, retain=True,
        )
        state = self.receiver.dashboard()
        self.assertFalse(state["worker_enabled"])
        self.assertTrue(state["fire_enabled"])

    def test_all_toggle_combinations_are_encoded(self) -> None:
        for worker_enabled, fire_enabled, payload in (
            (True, True, b"both"),
            (True, False, b"construction"),
            (False, True, b"fire"),
            (False, False, b"off"),
        ):
            with self.subTest(payload=payload):
                self.assertTrue(self.receiver.set_inference_mode(worker_enabled, fire_enabled))
                self.client.publish.assert_called_with(
                    "topst/inference/mode", payload, qos=1, retain=True,
                )

    def test_mode_change_fails_without_broker_connection(self) -> None:
        self.client.is_connected.return_value = False

        self.assertFalse(self.receiver.set_inference_mode(False, True))
        self.client.publish.assert_not_called()
        state = self.receiver.dashboard()
        self.assertTrue(state["worker_enabled"])
        self.assertTrue(state["fire_enabled"])

    def test_reconnect_republishes_saved_mode(self) -> None:
        self.receiver.set_inference_mode(True, False)
        self.client.publish.reset_mock()

        self.receiver._on_connect(
            self.client, None, None, SimpleNamespace(is_failure=False), None,
        )

        self.client.publish.assert_called_once_with(
            "topst/inference/mode", b"construction", qos=1, retain=True,
        )

    def test_worker_and_fire_results_route_by_frame_topic(self) -> None:
        for camera, frame_topic in (
            ("camera1", "topst/camera/frame"),
            ("camera2", "topst/camera2/frame"),
        ):
            worker_result = {
                "frame_topic": frame_topic,
                "width": 640,
                "height": 480,
                "infer_ms": 12.5,
                "detections": [{"cls": 1, "score": 0.9, "box": [1, 2, 3, 4]}],
            }
            fire_result = {
                **worker_result,
                "infer_ms": 18.0,
                "detections": [{"cls": 0, "score": 0.8, "box": [5, 6, 7, 8]}],
            }
            self.receiver._on_result_message(
                self.client, None,
                SimpleNamespace(topic="topst/ai-g/result", payload=json.dumps(worker_result).encode()),
            )
            self.receiver._on_result_message(
                self.client, None,
                SimpleNamespace(topic="topst/ai-g-fire/result", payload=json.dumps(fire_result).encode()),
            )

            camera_state = self.receiver.dashboard()["cameras"][camera]
            self.assertEqual(camera_state["result"]["detections"][0]["cls"], 1)
            self.assertEqual(camera_state["fire_result"]["detections"][0]["cls"], 0)


if __name__ == "__main__":
    unittest.main()
