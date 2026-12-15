"""Permission status checks, prompts, and System Settings deep links."""

import ctypes
import subprocess

import Quartz
from AVFoundation import AVCaptureDevice, AVMediaTypeAudio

_PANE = "x-apple.systempreferences:com.apple.preference.security?Privacy_"
_SETTINGS = {
    "microphone": _PANE + "Microphone",
    "input_monitoring": _PANE + "ListenEvent",
    "accessibility": _PANE + "Accessibility",
}

_APPSERVICES = ctypes.CDLL(
    "/System/Library/Frameworks/ApplicationServices.framework/ApplicationServices"
)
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
        AVMediaTypeAudio, lambda ok: None
    )


def open_settings(which: str) -> None:
    subprocess.Popen(["/usr/bin/open", _SETTINGS[which]])
