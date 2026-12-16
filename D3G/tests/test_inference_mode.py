import json
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch
from pathlib import Path

from server import mqtt_receiver
from server.event_store import EventStore
from server.mqtt_receiver import MqttReceiver

JPEG = b"\xff\xd8test"


class InferenceModeTests(unittest.TestCase):
    def setUp(self) -> None:
        self.client = Mock()
        self.client.is_connected.return_value = True
        self.client.publish.return_value = SimpleNamespace(rc=mqtt_receiver.mqtt.MQTT_ERR_SUCCESS)
        self.client_patch = patch("server.mqtt_receiver.mqtt.Client", return_value=self.client)
        self.client_patch.start()
        self.addCleanup(self.client_patch.stop)
        self.receiver = MqttReceiver("localhost", 1883, "topst/+/result")

    def send_frame(self, topic: str) -> None:
        self.receiver._on_frame(self.client, None, SimpleNamespace(topic=topic, payload=JPEG))

    def test_camera_modes_are_independent_and_republished(self) -> None:
        first, second = "topst/camera/frame", "topst/camera2/frame"
        self.send_frame(first)
        self.send_frame(second)
        self.receiver.set_inference_mode(True, False, first)
        self.receiver.set_inference_mode(False, True, second)
        self.send_frame("topst/camera3/frame")
        self.receiver._on_connect(self.client, None, None, SimpleNamespace(is_failure=False), None)
        self.assertEqual(json.loads(self.client.publish.call_args.args[1]), {
            "default": "both", "cameras": {first: "construction", second: "fire"},
        })
        cameras = self.receiver.dashboard()["cameras"]
        self.assertFalse(cameras[first]["fire_enabled"])
        self.assertFalse(cameras[second]["worker_enabled"])
        self.assertTrue(cameras["topst/camera3/frame"]["worker_enabled"])
        self.assertTrue(cameras["topst/camera3/frame"]["fire_enabled"])
        self.receiver.set_inference_mode(False, False)
        for camera in self.receiver.dashboard()["cameras"].values():
            self.assertFalse(camera["worker_enabled"] or camera["fire_enabled"])

    def test_fire_disable_clears_only_target_and_ignores_late_results(self) -> None:
        first, second = "topst/camera/frame", "topst/camera2/frame"
        for topic in (first, second):
            self.send_frame(topic)
            result = {
                "frame_topic": topic, "width": 10, "height": 10, "infer_ms": 1,
                "labels": ["fire"], "alert_labels": ["fire"],
                "detections": [{"cls": 0, "score": 0.9, "box": [1, 2, 3, 4]}],
            }
            msg = SimpleNamespace(topic=mqtt_receiver.FIRE_RESULT_TOPIC, payload=json.dumps(result).encode())
            self.receiver._on_result_message(self.client, None, msg)
        self.receiver.set_inference_mode(True, False, second)
        self.receiver._on_result_message(self.client, None, msg)
        topic, payload = self.client.publish.call_args.args
        self.assertEqual(topic, f"{second}/alert")
        self.assertEqual(json.loads(payload)["type"], "clear")
        cameras = self.receiver.dashboard()["cameras"]
        self.assertTrue(cameras[first]["fire_result_live"])
        self.assertIsNone(cameras[second]["fire_result"])
        self.assertEqual(cameras[second]["fire_results"], 1)

    def test_unknown_camera_and_publish_failure_do_not_change_modes(self) -> None:
        self.send_frame("a/frame")
        with self.assertRaises(KeyError):
            self.receiver.set_inference_mode(False, False, "missing")
        self.client.publish.assert_not_called()
        self.client.publish.return_value = SimpleNamespace(rc=mqtt_receiver.mqtt.MQTT_ERR_NO_CONN)
        self.assertFalse(self.receiver.set_inference_mode(False, False, "a/frame"))
        camera = self.receiver.dashboard()["cameras"]["a/frame"]
        self.assertTrue(camera["worker_enabled"] and camera["fire_enabled"])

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
        for frame_topic in ("topst/camera/frame", "topst/camera2/frame"):
            self.send_frame(frame_topic)
            worker_result = {
                "frame_topic": frame_topic,
                "labels": ["helmet", "vest"],
                "alert_labels": ["vest"],
                "width": 640,
                "height": 480,
                "infer_ms": 12.5,
                "detections": [{"cls": 1, "score": 0.9, "box": [1, 2, 3, 4]}],
            }
            fire_result = {
                **worker_result,
                "infer_ms": 18.0,
                "labels": ["fire", "smoke"],
                "alert_labels": ["fire", "smoke"],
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

            camera_state = self.receiver.dashboard()["cameras"][frame_topic]
            self.assertEqual(camera_state["result"]["detections"][0]["cls"], 1)
            self.assertEqual(camera_state["fire_result"]["detections"][0]["cls"], 0)
            self.assertEqual(camera_state["result"]["labels"], ["helmet", "vest"])
            self.assertEqual(camera_state["fire_result"]["labels"], ["fire", "smoke"])
            self.assertIsNotNone(camera_state["last_alert_at"])        # cls 1 = vest = 경고 라벨
            self.assertIsNotNone(camera_state["fire_last_alert_at"])   # cls 0 = fire = 경고 라벨

    def test_alert_detections_are_saved_for_matching_classes(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            event_store = EventStore(root / "events.sqlite3", root / "images")
            event_store.initialize()
            receiver = MqttReceiver("localhost", 1883, "topst/+/result", event_store=event_store)
            receiver._on_frame(
                self.client, None, SimpleNamespace(topic="topst/camera2/frame", payload=JPEG),
            )
            result = {
                "frame_topic": "topst/camera2/frame",
                "labels": ["fire", "smoke", "no-helmet", "no-vest", "helmet", "person"],
                "alert_labels": [],
                "width": 640,
                "height": 480,
                "infer_ms": 10,
                "detections": [
                    {"cls": class_id, "score": 0.9, "box": [class_id * 20, 0, class_id * 20 + 10, 10]}
                    for class_id in range(6)
                ],
            }
            receiver._on_result_message(
                self.client, None, SimpleNamespace(
                    topic="topst/ai-g/result", payload=json.dumps(result).encode(),
                ),
            )

            events = event_store.list_events(10, 0)["events"]
            self.assertEqual({event["label"] for event in events}, {
                "fire", "smoke", "no-helmet", "no-vest",
            })
            self.assertTrue(all(event["camera_id"] == "camera2" for event in events))
            self.assertTrue(all(event["image_url"] for event in events))

    def test_result_without_labels_has_no_alert_and_bad_labels_are_rejected(self) -> None:
        self.send_frame("a/frame")
        result = {"frame_topic": "a/frame", "width": 1, "height": 1, "infer_ms": 1,
                  "detections": [{"cls": 0, "score": 0.9, "box": [0, 0, 1, 1]}]}
        for extra in ({}, {"labels": "bad"}, {"labels": [1, 2]}):
            self.receiver._on_result_message(self.client, None, SimpleNamespace(
                topic="topst/ai-g/result", payload=json.dumps({**result, **extra}).encode()))
        camera_state = self.receiver.dashboard()["cameras"]["a/frame"]
        self.assertEqual(camera_state["results"], 1)        # 라벨 형식이 틀린 두 결과는 버린다
        self.assertEqual(camera_state["result"]["labels"], [])
        self.assertIsNone(camera_state["last_alert_at"])

    def test_cameras_are_added_by_frame_and_dropped_when_stale(self) -> None:
        self.assertEqual(self.receiver.dashboard()["cameras"], {})
        result = {"frame_topic": "a/frame", "width": 1, "height": 1, "infer_ms": 1, "detections": []}
        message = SimpleNamespace(topic="topst/ai-g/result", payload=json.dumps(result).encode())
        self.receiver._on_result_message(self.client, None, message)   # 영상 전 결과는 버린다
        self.assertEqual(self.receiver.dashboard()["cameras"], {})

        self.send_frame("a/frame")
        self.receiver._on_frame(self.client, None, SimpleNamespace(topic="text", payload=b"hello"))
        self.receiver._on_result_message(self.client, None, message)
        self.assertEqual(list(self.receiver.dashboard()["cameras"]), ["a/frame"])
        self.assertEqual(self.receiver.dashboard()["cameras"]["a/frame"]["results"], 1)

        self.receiver.set_inference_mode(False, False, "a/frame")
        self.receiver._states["a/frame"].frame_at -= mqtt_receiver.CAMERA_TTL_S + 1
        self.assertEqual(self.receiver.dashboard()["cameras"], {})
        self.client.publish.assert_called_with("topst/inference/mode", b"both", qos=1, retain=True)


if __name__ == "__main__":
    unittest.main()
