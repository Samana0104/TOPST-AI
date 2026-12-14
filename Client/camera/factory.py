"""source 값으로 카메라 종류를 고른다."""
from camera.camera import Camera
from camera.virtual_camera import VirtualCamera
from camera.web_camera import WebCamera
from config import CameraConfig


def create_camera(cfg: CameraConfig) -> Camera:
    """번호(0, 1 ...)나 /dev/ 장치면 웹캠, 그 밖은 영상 파일."""
    if cfg.source.isdecimal() or cfg.source.startswith("/dev/"):
        return WebCamera(cfg)
    return VirtualCamera(cfg)
