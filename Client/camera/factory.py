"""camera.type 으로 카메라 종류를 고른다."""
from camera.camera import Camera
from camera.virtual_camera import VirtualCamera
from camera.web_camera import WebCamera
from config import CameraConfig, CameraType

CAMERA_CLASSES: dict[CameraType, type[Camera]] = {
    CameraType.WEB: WebCamera,
    CameraType.VIRTUAL: VirtualCamera,
}


def create_camera(cfg: CameraConfig) -> Camera:
    return CAMERA_CLASSES[cfg.type](cfg)
