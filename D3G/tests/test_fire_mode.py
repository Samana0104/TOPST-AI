import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from server import mqtt_receiver
from server.mqtt_receiver import CameraConfig, MqttReceiver


class FireModeTests(unittest.TestCase):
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
            {"camera2": CameraConfig("frames", "results", ("Fire",), frozenset({"Fire"}))},
            "topst/+/result",
            "topst/ai-g-fire/control",
        )

    def test_mode_change_is_published_and_reported(self) -> None:
        self.assertTrue(self.receiver.set_fire_mode(False))
        self.client.publish.assert_called_once_with(
            "topst/ai-g-fire/control", b"off", qos=1, retain=True,
        )
        self.assertFalse(self.receiver.dashboard()["fire_mode_enabled"])

    def test_mode_change_fails_without_broker_connection(self) -> None:
        self.client.is_connected.return_value = False

        self.assertFalse(self.receiver.set_fire_mode(False))
        self.client.publish.assert_not_called()
        self.assertTrue(self.receiver.dashboard()["fire_mode_enabled"])

    def test_reconnect_republishes_saved_mode(self) -> None:
        self.receiver.set_fire_mode(False)
        self.client.publish.reset_mock()

        self.receiver._on_connect(
            self.client, None, None, SimpleNamespace(is_failure=False), None,
        )

        self.client.publish.assert_called_once_with(
            "topst/ai-g-fire/control", b"off", qos=1, retain=True,
        )


if __name__ == "__main__":
    unittest.main()
