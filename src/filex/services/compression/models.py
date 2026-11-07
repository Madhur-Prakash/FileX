"""Compression settings and results: plain data, free of any UI toolkit.

A ``CompressionSettings`` says what the user asked for: a mode (Balanced, Maximum
compression, High quality, Lossless, Custom quality on a 10-100 scale, or Fit under a size),
and optional advanced choices for
images and videos. Every advanced choice can be left on "auto", which means "what the mode
implies". A ``CompressionResult`` says what actually happened to one file, measured, never
estimated.
"""

from __future__ import annotations

import enum
import threading
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path
from typing import Any, Callable


class Mode(str, enum.Enum):
    BALANCED = "balanced"
    MAXIMUM = "maximum"
    HIGH = "high"
    LOSSLESS = "lossless"
    CUSTOM = "custom"  # the user's own 10-100 quality, for images and videos alike
    TARGET = "target"


class Effort(str, enum.Enum):
    AUTO = "auto"
    FAST = "fast"
    BALANCED = "balanced"
    MAXIMUM = "maximum"


class Kind(str, enum.Enum):
    """Lossy or lossless compression."""
    AUTO = "auto"
    LOSSY = "lossy"
    LOSSLESS = "lossless"


class ImageFormat(str, enum.Enum):
    AUTO = "auto"
    ORIGINAL = "original"
    JPEG = "jpeg"
    WEBP = "webp"
    AVIF = "avif"
    JXL = "jxl"
    PNG = "png"


class VideoCodec(str, enum.Enum):
    AUTO = "auto"
    COPY = "copy"  # keep the video stream as it is (no re-encoding)
    H264 = "h264"
    HEVC = "hevc"
    AV1 = "av1"
    VP9 = "vp9"


class Container(str, enum.Enum):
    ORIGINAL = "original"
    MP4 = "mp4"
    MKV = "mkv"
    WEBM = "webm"
    MOV = "mov"


class Audio(str, enum.Enum):
    KEEP = "keep"  # copy the original stream when the container can hold it
    AAC = "aac"
    OPUS = "opus"
    REMOVE = "remove"


class Hardware(str, enum.Enum):
    AUTO = "auto"
    CPU = "cpu"
    NVIDIA = "nvidia"


@dataclass
class ImageSettings:
    output_format: ImageFormat = ImageFormat.AUTO
    quality: int | None = None  # 10-100; None: from the mode
    effort: Effort = Effort.AUTO
    kind: Kind = Kind.AUTO
    keep_exif: bool = True
    keep_icc: bool = True
    keep_transparency: bool = True
    keep_orientation: bool = True
    keep_resolution: bool = True  # Fit under may scale down only when this is off


@dataclass
class VideoSettings:
    codec: VideoCodec = VideoCodec.AUTO
    container: Container = Container.ORIGINAL
    quality: int | None = None  # CRF / CQ of the chosen encoder; None: from the mode
    preset: Effort = Effort.AUTO
    height: int | None = None  # None: original resolution (never scaled up)
    fps: float | None = None  # None: original frame rate (never raised)
    audio: Audio = Audio.KEEP
    audio_kbps: int | None = None  # None: from the mode
    hardware: Hardware = Hardware.AUTO
    allow_resize: bool = False  # Fit under may lower the resolution to reach the size


@dataclass
class QualityCheck:
    enabled: bool = True
    min_ssim: float | None = None  # None: from the mode
    min_vmaf: float | None = None  # None: from the mode (only when ffmpeg has libvmaf)


@dataclass
class CompressionSettings:
    mode: Mode = Mode.BALANCED
    target_bytes: int | None = None  # with Mode.TARGET
    custom_quality: int = 70  # with Mode.CUSTOM, 10-100
    image: ImageSettings = field(default_factory=ImageSettings)
    video: VideoSettings = field(default_factory=VideoSettings)
    check: QualityCheck = field(default_factory=QualityCheck)

    # --- the quality floor each mode accepts, unless the user set one ----------------

    def quality_scale(self) -> int:
        """Where the mode sits on the shared 10-100 quality scale (Lossless is 100)."""
        if self.mode is Mode.CUSTOM:
            return max(10, min(100, int(self.custom_quality)))
        return {Mode.HIGH: 90, Mode.BALANCED: 70, Mode.MAXIMUM: 45, Mode.TARGET: 70, Mode.LOSSLESS: 100}[self.mode]

    def min_ssim(self) -> float:
        if self.check.min_ssim is not None:
            return self.check.min_ssim
        if self.mode is Mode.TARGET:
            return 0.85
        if self.mode is Mode.LOSSLESS:
            return 1.0
        q = self.quality_scale()  # 45 -> 0.90, 70 -> 0.95, 90 -> 0.98
        return round(min(0.99, max(0.80, 0.90 + (q - 45) * 0.002 if q < 70 else 0.95 + (q - 70) * 0.0015)), 3)

    def min_vmaf(self) -> float:
        if self.check.min_vmaf is not None:
            return self.check.min_vmaf
        if self.mode is Mode.TARGET:
            return 70.0
        if self.mode is Mode.LOSSLESS:
            return 100.0
        q = self.quality_scale()  # 45 -> 82, 70 -> 90, 90 -> 94
        return round(min(97.0, max(60.0, 82 + (q - 45) * 0.32 if q < 70 else 90 + (q - 70) * 0.2)), 1)

    # --- storage (settings file, job options) -------------------------------------------

    def to_dict(self) -> dict[str, Any]:
        def plain(value: Any) -> Any:
            return value.value if isinstance(value, enum.Enum) else value

        data = asdict(self)
        return {key: ({k: plain(v) for k, v in value.items()} if isinstance(value, dict) else plain(value))
                for key, value in data.items()}

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> CompressionSettings:
        """Rebuild from ``to_dict`` output; unknown or invalid values fall back to defaults,
        so settings saved by another version never break the dialog."""
        data = data or {}
        settings = cls()
        settings.mode = _enum(Mode, data.get("mode"), settings.mode)
        target = data.get("target_bytes")
        settings.target_bytes = int(target) if isinstance(target, (int, float)) and target > 0 else None
        custom = data.get("custom_quality")
        if isinstance(custom, (int, float)):
            settings.custom_quality = max(10, min(100, int(custom)))
        for name, part in (("image", settings.image), ("video", settings.video), ("check", settings.check)):
            values = data.get(name) or {}
            for item in fields(part):
                if item.name in values:
                    current = getattr(part, item.name)
                    setattr(part, item.name, _coerce(current, item.type, values[item.name]))
        return settings

    @classmethod
    def from_quality(cls, quality: int) -> CompressionSettings:
        """The pre-2.0 ``quality`` number (1-100, the CLI's --quality): Custom quality at that
        number; 100 means lossless, as before (images untouched by lossy re-encoding)."""
        quality = max(1, min(100, int(quality)))
        if quality >= 100:
            return cls(mode=Mode.LOSSLESS)
        return cls(mode=Mode.CUSTOM, custom_quality=max(10, quality))


def _enum(kind: type[enum.Enum], value: Any, default: enum.Enum) -> Any:
    try:
        return kind(value)
    except ValueError:
        return default


def _coerce(current: Any, annotation: str, value: Any) -> Any:
    if isinstance(current, enum.Enum):
        return _enum(type(current), value, current)
    if isinstance(current, bool):
        return bool(value)
    if value is None:
        return None if "None" in str(annotation) else current
    try:
        if "float" in str(annotation):
            return float(value)
        if "int" in str(annotation):
            return int(value)
    except (TypeError, ValueError):
        return current
    return value


@dataclass
class CompressionResult:
    source: Path
    original_size: int
    status: str = "compressed"  # compressed, kept, failed, cancelled, skipped
    output: Path | None = None  # None when nothing was written
    output_size: int | None = None
    message: str = ""
    output_format: str = ""
    codec: str = ""
    seconds: float = 0.0
    metadata_kept: bool | None = None  # None: not applicable or not requested
    quality: dict[str, float] = field(default_factory=dict)  # measured: ssim, psnr, vmaf
    target_met: bool | None = None
    notes: list[str] = field(default_factory=list)

    @property
    def saved(self) -> int:
        return self.original_size - self.output_size if self.output_size is not None else 0

    @property
    def percent(self) -> int:
        return round(self.saved * 100 / self.original_size) if self.original_size and self.output_size is not None else 0


class NotPossible(Exception):
    """What was asked can't be done for this file; the message says why, for the user.
    ``kept``: nothing is wrong, the original is simply the best there is (already AV1, a
    lossless copy that can't be smaller, BMP in its own format)."""

    def __init__(self, message: str, kept: bool = False) -> None:
        super().__init__(message)
        self.kept = kept


class Cancelled(Exception):
    """The user cancelled the whole batch."""


class Skipped(Exception):
    """The user skipped the file being worked on."""


class CancelToken:
    """Shared between the UI (which sets it) and the engine (which checks it often)."""

    def __init__(self) -> None:
        self._cancel = threading.Event()
        self._skip = threading.Event()

    def cancel(self) -> None:
        self._cancel.set()

    def skip(self) -> None:
        self._skip.set()

    @property
    def cancelled(self) -> bool:
        return self._cancel.is_set()

    def check(self) -> None:
        if self._cancel.is_set():
            raise Cancelled()
        if self._skip.is_set():
            raise Skipped()

    def next_file(self) -> None:
        """A skip only applies to the file it was pressed for."""
        self._skip.clear()


Progress = Callable[[int, int], None]
Status = Callable[[str], None]
