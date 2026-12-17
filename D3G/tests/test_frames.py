import unittest
from email import policy
from email.parser import BytesParser
from unittest.mock import patch

from server import app as app_module


class FrameBatchTests(unittest.TestCase):
    def test_changed_frame_keeps_request_index(self) -> None:
        samples = [(2, b"unchanged"), (0, None), (9, b"\xff\xd8\x00\xff\xd9")]
        with patch.object(app_module.receiver, "latest", side_effect=samples):
            response = app_module.frames([("first", 2), ("removed", 5), ("last", 8)])

        header = f"Content-Type: {response.media_type}\r\n\r\n".encode()
        message = BytesParser(policy=policy.default).parsebytes(header + response.body)
        part, = message.iter_parts()
        self.assertEqual(part.get_param("name", header="content-disposition"), "2")
        self.assertEqual(part.get_filename(), "9")
        self.assertEqual(part.get_payload(decode=True), samples[2][1])

    def test_no_new_frame(self) -> None:
        with patch.object(app_module.receiver, "latest", return_value=(4, b"same")):
            self.assertEqual(app_module.frames([("camera", 4)]).status_code, 204)
