"""Permission status checks, prompts, and System Settings deep links."""
import ctypes
import subprocess

import Quartz
from AVFoundation import AVCaptureDevice, AVMediaTypeAudio

_SETTINGS = {
    "microphone": "x-apple.systempreferences:com.apple.preference.security?Privacy_Microphone",
    "input_monitoring": "x-apple.systempreferences:com.apple.preference.security?Privacy_ListenEvent",
    "accessibility": "x-apple.systempreferences:com.apple.preference.security?Privacy_Accessibility",
}

_APPSERVICES = ctypes.CDLL(
    "/System/Library/Frameworks/ApplicationServices.framework/ApplicationServices")
_APPSERVICES.AXIsProcessTrusted.restype = ctypes.c_bool


def microphone_granted() -> bool:
    # 3 == AVAuthorizationStatusAuthorized
    return AVCaptureDevice.authorizationStatusForMediaType_(AVMediaTypeAudio) == 3


def accessibility_granted() -> bool:
    return bool(_APPSERVICES.AXIsProcessTrusted())


def input_monitoring_granted() -> bool:
    """True listen-event access as the window server sees it (tap-create
    probes lie when a grant references a stale code signature)."""
    return bool(Quartz.CGPreflightListenEventAccess())


def request_input_monitoring() -> None:
    """Prompt + register a fresh listen-event grant bound to the current binary."""
    Quartz.CGRequestListenEventAccess()


def status() -> dict[str, bool]:
    return {
        "microphone": microphone_granted(),
        "input_monitoring": input_monitoring_granted(),
        "accessibility": accessibility_granted(),
    }


def all_granted() -> bool:
    return all(status().values())


def request_microphone() -> None:
    AVCaptureDevice.requestAccessForMediaType_completionHandler_(
        AVMediaTypeAudio, lambda ok: None)


def open_settings(which: str) -> None:
    subprocess.Popen(["open", _SETTINGS[which]])
