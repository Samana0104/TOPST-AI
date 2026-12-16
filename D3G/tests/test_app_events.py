import unittest
from unittest.mock import patch

from server import app as app_module


class CameraEventStreamTests(unittest.IsolatedAsyncioTestCase):
    async def test_event_stream_registers_and_removes_subscriber(self) -> None:
        with patch.object(app_module.receiver, "dashboard", return_value={"cameras": {}}):
            stream = app_module.camera_events()
            try:
                message = await anext(stream)
                self.assertIn('"cameras":{}', message)
                self.assertEqual(len(app_module.subscribers), 1)
            finally:
                await stream.aclose()

        self.assertEqual(len(app_module.subscribers), 0)


if __name__ == "__main__":
    unittest.main()
