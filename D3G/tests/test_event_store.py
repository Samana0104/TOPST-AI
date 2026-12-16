import tempfile
import time
import unittest
from pathlib import Path

from server.event_store import EventStore


class EventStoreTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary_directory = tempfile.TemporaryDirectory()
        root = Path(self.temporary_directory.name)
        self.store = EventStore(root / "events.sqlite3", root / "images")
        self.store.initialize()

    def tearDown(self) -> None:
        self.temporary_directory.cleanup()

    def test_similar_boxes_are_throttled_for_ten_seconds(self) -> None:
        first_box = [0, 0, 100, 100]
        similar_box = [10, 10, 110, 110]
        now = time.time()

        self.assertEqual(self.store.record_detections(
            "topst/camera/frame", "fire-model", [("fire", first_box)], b"jpeg", occurred_at=now,
        ), 1)
        self.assertEqual(self.store.record_detections(
            "topst/camera/frame", "fire-model", [("fire", similar_box)], b"jpeg", occurred_at=now + 5,
        ), 0)
        self.assertEqual(self.store.record_detections(
            "topst/camera/frame", "fire-model", [("fire", similar_box)], b"jpeg", occurred_at=now + 10,
        ), 1)
        self.assertEqual(self.store.list_events(10, 0)["total"], 2)

    def test_distinct_boxes_are_throttled_for_one_second(self) -> None:
        now = time.time()
        self.assertEqual(self.store.record_detections(
            "topst/camera/frame", "fire-model", [("smoke", [0, 0, 10, 10])],
            b"jpeg", occurred_at=now,
        ), 1)
        self.assertEqual(self.store.record_detections(
            "topst/camera/frame", "fire-model", [("smoke", [20, 20, 30, 30])],
            b"jpeg", occurred_at=now + 0.5,
        ), 0)
        self.assertEqual(self.store.record_detections(
            "topst/camera/frame", "fire-model", [("smoke", [20, 20, 30, 30])],
            b"jpeg", occurred_at=now + 1,
        ), 1)

    def test_coordinate_difference_of_ten_pixels_is_same_position(self) -> None:
        now = time.time()
        self.store.record_detections(
            "topst/camera/frame", "worker-model", [("no-helmet", [0, 0, 10, 10])],
            b"jpeg", occurred_at=now,
        )

        self.assertEqual(self.store.record_detections(
            "topst/camera/frame", "worker-model", [("no-helmet", [10, 10, 20, 20])],
            b"jpeg", occurred_at=now + 5,
        ), 0)
        self.assertEqual(self.store.list_events(10, 0)["total"], 1)

    def test_image_toggle_keeps_metadata_and_controls_image_files(self) -> None:
        now = time.time()
        self.assertEqual(self.store.record_detections(
            "topst/camera2/frame", "worker-model", [("no-helmet", [0, 0, 10, 10])],
            b"jpeg", occurred_at=now,
        ), 1)
        saved = self.store.list_events(10, 0)["events"][0]
        self.assertEqual(saved["camera_id"], "camera2")
        self.assertIsNotNone(self.store.image_path(saved["id"]))

        self.assertFalse(self.store.set_image_saving(False))
        self.assertEqual(self.store.record_detections(
            "topst/camera2/frame", "worker-model", [("no-helmet", [0, 0, 10, 10])],
            b"jpeg", occurred_at=now + 11,
        ), 1)
        events = self.store.list_events(10, 0)
        self.assertFalse(events["image_saving"])
        self.assertEqual(events["total"], 2)
        self.assertIsNone(events["events"][0]["image_url"])
        self.assertIsNone(self.store.image_path(events["events"][0]["id"]))


if __name__ == "__main__":
    unittest.main()
