"""SQLite 감지 기록과 이벤트 이미지 저장."""
import json
import sqlite3
import threading
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from uuid import uuid4

ALERT_LABELS = frozenset({"fire", "smoke", "no-helmet", "no-vest"})
POSITION_TOLERANCE_PX = 10.0
SIMILAR_INTERVAL_S = 10.0
DISTINCT_INTERVAL_S = 1.0


@dataclass
class DetectionTrack:
    box: list[float]
    last_saved_at: float | None


class EventStore:
    def __init__(self, database_path: Path, image_directory: Path) -> None:
        self.database_path = database_path
        self.image_directory = image_directory
        self._lock = threading.Lock()
        self._tracks: dict[tuple[str, str, str], list[DetectionTrack]] = {}
        self._last_saved_at: dict[tuple[str, str, str], float] = {}

    def initialize(self) -> None:
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        self.image_directory.mkdir(parents=True, exist_ok=True)
        with self._lock:
            connection = sqlite3.connect(self.database_path)
            try:
                connection.execute("PRAGMA journal_mode=WAL")
                connection.execute(
                    """
                    CREATE TABLE IF NOT EXISTS detection_events (
                        id INTEGER PRIMARY KEY,
                        camera_topic TEXT NOT NULL,
                        label TEXT NOT NULL,
                        detected_at REAL NOT NULL,
                        box_json TEXT NOT NULL,
                        image_filename TEXT
                    )
                    """
                )
                connection.execute(
                    """
                    CREATE INDEX IF NOT EXISTS detection_events_camera_label_time
                    ON detection_events (camera_topic, label, detected_at DESC)
                    """
                )
                connection.execute(
                    """
                    CREATE TABLE IF NOT EXISTS settings (
                        key TEXT PRIMARY KEY,
                        value TEXT NOT NULL
                    )
                    """
                )
                connection.execute(
                    "INSERT OR IGNORE INTO settings (key, value) VALUES ('image_saving', '1')"
                )
                connection.commit()
            finally:
                connection.close()

    def image_saving(self) -> bool:
        with self._lock:
            connection = sqlite3.connect(self.database_path)
            try:
                row = connection.execute(
                    "SELECT value FROM settings WHERE key = 'image_saving'"
                ).fetchone()
                if row is None:
                    raise RuntimeError("이미지 저장 설정이 초기화되지 않음")
                return row[0] == "1"
            finally:
                connection.close()

    def set_image_saving(self, enabled: bool) -> bool:
        value = "1" if enabled else "0"
        with self._lock:
            connection = sqlite3.connect(self.database_path)
            try:
                connection.execute(
                    "UPDATE settings SET value = ? WHERE key = 'image_saving'",
                    (value,),
                )
                connection.commit()
            finally:
                connection.close()
        return enabled

    def record_detections(
        self,
        camera_topic: str,
        source: str,
        detections: list[tuple[str, list[float]]],
        image: bytes | None,
        occurred_at: float | None = None,
    ) -> int:
        timestamp = time.time() if occurred_at is None else occurred_at
        grouped: dict[str, list[list[float]]] = {}
        for label, box in detections:
            grouped.setdefault(label, []).append(box)

        with self._lock:
            connection = sqlite3.connect(self.database_path)
            saved_images: list[Path] = []
            try:
                setting = connection.execute(
                    "SELECT value FROM settings WHERE key = 'image_saving'"
                ).fetchone()
                if setting is None:
                    raise RuntimeError("이미지 저장 설정이 초기화되지 않음")
                current_labels = set(grouped)
                next_tracks = {
                    key: tracks
                    for key, tracks in self._tracks.items()
                    if key[0] != camera_topic or key[1] != source or key[2] in current_labels
                }
                next_last_saved_at = dict(self._last_saved_at)
                saved_count = 0

                for label, boxes in grouped.items():
                    key = (camera_topic, source, label)
                    previous_tracks = self._tracks.get(key, [])
                    used_tracks: set[int] = set()
                    current_tracks: list[DetectionTrack] = []

                    for box in boxes:
                        matched_index = next((
                            index for index, track in enumerate(previous_tracks)
                            if index not in used_tracks and coordinates_close(box, track.box)
                        ), None)
                        if matched_index is None:
                            last_saved_at = None
                        else:
                            used_tracks.add(matched_index)
                            last_saved_at = previous_tracks[matched_index].last_saved_at

                        should_save = (
                            timestamp - last_saved_at >= SIMILAR_INTERVAL_S
                            if last_saved_at is not None
                            else timestamp - next_last_saved_at.get(key, float("-inf")) >= DISTINCT_INTERVAL_S
                        )
                        if should_save:
                            image_path = self._save_image(image, setting[0] == "1")
                            if image_path is not None:
                                saved_images.append(image_path)
                            connection.execute(
                                """
                                INSERT INTO detection_events
                                    (camera_topic, label, detected_at, box_json, image_filename)
                                VALUES (?, ?, ?, ?, ?)
                                """,
                                (
                                    camera_topic, label, timestamp, json.dumps(box),
                                    image_path.name if image_path is not None else None,
                                ),
                            )
                            next_last_saved_at[key] = timestamp
                            last_saved_at = timestamp
                            saved_count += 1
                        current_tracks.append(DetectionTrack(box, last_saved_at))

                    next_tracks[key] = current_tracks

                connection.commit()
                self._tracks = next_tracks
                self._last_saved_at = next_last_saved_at
                return saved_count
            except sqlite3.Error:
                connection.rollback()
                for image_path in saved_images:
                    try:
                        image_path.unlink(missing_ok=True)
                    except OSError as err:
                        print(f"[events] 저장 실패 이미지 정리 실패: {err}")
                raise
            finally:
                connection.close()

    def _save_image(self, image: bytes | None, enabled: bool) -> Path | None:
        if not enabled or not image:
            return None
        image_path = self.image_directory / f"{uuid4().hex}.jpg"
        temporary_path = image_path.with_suffix(".tmp")
        try:
            temporary_path.write_bytes(image)
            temporary_path.replace(image_path)
            return image_path
        except OSError as err:
            print(f"[events] 이미지 저장 실패: {err}")
            try:
                temporary_path.unlink(missing_ok=True)
            except OSError as cleanup_err:
                print(f"[events] 임시 이미지 정리 실패: {cleanup_err}")
            return None

    def list_events(self, limit: int, offset: int) -> dict:
        with self._lock:
            connection = sqlite3.connect(self.database_path)
            try:
                total = connection.execute(
                    "SELECT COUNT(*) FROM detection_events"
                ).fetchone()[0]
                rows = connection.execute(
                    """
                    SELECT id, camera_topic, label, detected_at, box_json, image_filename
                    FROM detection_events
                    ORDER BY detected_at DESC, id DESC
                    LIMIT ? OFFSET ?
                    """,
                    (limit, offset),
                ).fetchall()
                image_saving = connection.execute(
                    "SELECT value FROM settings WHERE key = 'image_saving'"
                ).fetchone()
                if image_saving is None:
                    raise RuntimeError("이미지 저장 설정이 초기화되지 않음")
            finally:
                connection.close()

        events = []
        for event_id, camera_topic, label, timestamp, box_json, image_filename in rows:
            camera_parts = camera_topic.split("/")
            camera_id = camera_parts[-2] if len(camera_parts) >= 2 else camera_topic
            image_url = None
            if image_filename and (self.image_directory / image_filename).is_file():
                image_url = f"/events/{event_id}/image"
            events.append({
                "id": event_id,
                "camera_id": camera_id,
                "camera_topic": camera_topic,
                "label": label,
                "detected_at": datetime.fromtimestamp(timestamp).astimezone().isoformat(timespec="seconds"),
                "box": json.loads(box_json),
                "image_url": image_url,
            })
        return {"events": events, "total": total, "image_saving": image_saving[0] == "1"}

    def image_path(self, event_id: int) -> Path | None:
        with self._lock:
            connection = sqlite3.connect(self.database_path)
            try:
                row = connection.execute(
                    "SELECT image_filename FROM detection_events WHERE id = ?",
                    (event_id,),
                ).fetchone()
            finally:
                connection.close()
        if row is None or row[0] is None:
            return None
        image_path = (self.image_directory / row[0]).resolve()
        if image_path.parent != self.image_directory.resolve() or not image_path.is_file():
            return None
        return image_path


def coordinates_close(first: list[float], second: list[float]) -> bool:
    return all(
        abs(first_coordinate - second_coordinate) <= POSITION_TOLERANCE_PX
        for first_coordinate, second_coordinate in zip(first, second)
    )
