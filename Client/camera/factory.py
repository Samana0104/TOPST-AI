"""camera.type 으로 카메라 종류를 고른다."""
from camera.camera import Camera
from camera.virtual_camera import VirtualCamera
from camera.web_camera import WebCamera
from config import CameraConfig, CameraType


def create_camera(cfg: CameraConfig) -> Camera:
    if cfg.type == CameraType.WEB:
        return WebCamera(cfg)
    if cfg.type == CameraType.VIRTUAL:
        return VirtualCamera(cfg)
    raise RuntimeError(f"모르는 카메라 종류: {cfg.type}")
