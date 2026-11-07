"""What "Automatic" means for each number in the Advanced settings, worked out from the mode
the way the engine will: the CRF per codec, the image quality, the audio bitrate and the
quality-check limits. The Compress dialog shows these next to "Automatic", and the CLI shows
them in ``filex compress --help`` and ``filex encoders``, so both explain the same numbers
the engine uses.

Each ``automatic_*`` function returns ``(text, value)``: ``text`` finishes "Automatic: …",
and ``value`` is the number to start from when the user switches to a custom one (None when
the setting isn't used in that mode).
"""

from __future__ import annotations

from .models import Audio, CompressionSettings, Hardware, Mode, VideoCodec
from .video_engine import _BY_NAME, crf_for, default_audio_kbps

FAMILIES = (VideoCodec.H264, VideoCodec.HEVC, VideoCodec.AV1, VideoCodec.VP9)
SHORT = {VideoCodec.H264: "H.264", VideoCodec.HEVC: "HEVC", VideoCodec.AV1: "AV1", VideoCodec.VP9: "VP9"}
# The encoder whose measured values stand for each codec (SVT-AV1 shares libaom's).
_CPU = {VideoCodec.H264: "libx264", VideoCodec.HEVC: "libx265", VideoCodec.AV1: "libaom-av1",
        VideoCodec.VP9: "libvpx-vp9"}
_GPU = {VideoCodec.H264: "h264_nvenc", VideoCodec.HEVC: "hevc_nvenc", VideoCodec.AV1: "av1_nvenc"}
PRESETS = ((Mode.HIGH, "High"), (Mode.BALANCED, "Balanced"), (Mode.MAXIMUM, "Maximum"))

CRF_SCALE = "Lower is better quality and a bigger file: 0-51 for H.264 and HEVC, 0-63 for AV1 and VP9."
QUALITY_HINT = "10 (smallest) to 100 (best), the same scale for every format. PNG at 80 or more stays lossless."
_MODE_NAMES = {Mode.HIGH: "High quality", Mode.BALANCED: "Balanced", Mode.MAXIMUM: "Maximum compression",
               Mode.TARGET: "Fit under", Mode.LOSSLESS: "Lossless"}


def mode_name(settings: CompressionSettings) -> str:
    if settings.mode is Mode.CUSTOM:
        return f"Custom quality {settings.quality_scale()}"
    return _MODE_NAMES[settings.mode]


def crf_range(codec: VideoCodec) -> tuple[int, int]:
    return (0, 51) if codec in (VideoCodec.H264, VideoCodec.HEVC) else (0, 63)


def cpu_crf(codec: VideoCodec, scale: int) -> int:
    return crf_for(_BY_NAME[_CPU[codec]], scale)


def gpu_crf(codec: VideoCodec, scale: int) -> int | None:
    return crf_for(_BY_NAME[_GPU[codec]], scale) if codec in _GPU else None


def _unused(settings: CompressionSettings, fit_under: str) -> str | None:
    if settings.mode is Mode.TARGET:
        return fit_under
    if settings.mode is Mode.LOSSLESS:
        return "not used for Lossless"
    return None


def automatic_crf(settings: CompressionSettings, codec: VideoCodec, hardware: Hardware,
                  gpu_works: bool) -> tuple[str, str, int | None]:
    """(short, detail, value): 'CRF 27', 'Balanced uses CRF 27 with x265, ...', 27."""
    why = _unused(settings, "Fit under works out the bitrate itself")
    if why:
        return "not used", f"{why[0].upper()}{why[1:]}, so no CRF is set.", None
    if codec is VideoCodec.COPY:
        return "not used", "Keep original doesn't re-encode the video, so no CRF is set.", None
    scale, name = settings.quality_scale(), mode_name(settings)
    gpu = gpu_works or hardware is Hardware.NVIDIA
    if codec is VideoCodec.AUTO:
        cpu_values = ", ".join(f"{SHORT[f]} {cpu_crf(f, scale)}" for f in FAMILIES)
        gpu_values = ", ".join(f"{SHORT[f]} {gpu_crf(f, scale)}" for f in _GPU)
        if hardware is Hardware.NVIDIA:
            detail = f"{name} uses CQ {gpu_values} on the NVIDIA GPU (VP9 {cpu_crf(VideoCodec.VP9, scale)} on the CPU)."
        elif hardware is Hardware.CPU or not gpu:
            detail = f"{name} uses CRF {cpu_values}, depending on each video's codec."
        else:
            detail = f"{name} uses CRF {cpu_values}, depending on each video's codec; on the NVIDIA GPU, CQ {gpu_values}."
        return "by codec, see below", f"{detail} {CRF_SCALE}", None
    if hardware is Hardware.NVIDIA and codec in _GPU:
        value = gpu_crf(codec, scale)
        return f"CQ {value}", f"{name} uses CQ {value} on the NVIDIA GPU. {CRF_SCALE}", value
    value = cpu_crf(codec, scale)
    detail = f"{name} uses CRF {value}"
    if hardware is Hardware.AUTO and gpu and codec in _GPU:
        detail += f", or CQ {gpu_crf(codec, scale)} when it runs on the NVIDIA GPU"
    return f"CRF {value}", f"{detail}. {CRF_SCALE}", value


def automatic_image_quality(settings: CompressionSettings) -> tuple[str, int | None]:
    why = _unused(settings, "Fit under searches for the best that fits")
    if why:
        return why, None
    q = settings.quality_scale()
    return f"{q}", q


def automatic_audio_kbps(settings: CompressionSettings, audio: Audio) -> tuple[str, int | None]:
    if audio is Audio.REMOVE:
        return "no audio", None
    scale = settings.quality_scale()
    aac, opus = default_audio_kbps(scale, Audio.AAC), default_audio_kbps(scale, Audio.OPUS)
    if audio is Audio.AAC:
        return f"{aac} kbps", aac
    if audio is Audio.OPUS:
        return f"{opus} kbps", opus
    return f"AAC {aac} / Opus {opus} kbps", aac  # used only when the original can't be copied


def automatic_min_ssim(settings: CompressionSettings) -> tuple[str, float]:
    value = settings.min_ssim()
    return f"{value:.3f}", value


def automatic_min_vmaf(settings: CompressionSettings) -> tuple[str, int]:
    value = round(settings.min_vmaf())
    return f"{value}", value


# --- per-mode summaries for the CLI's help ---------------------------------------------------


def per_mode(value) -> str:
    """'High 0.980, Balanced 0.950, Maximum 0.900' from a function of the settings."""
    return ", ".join(f"{name} {value(CompressionSettings(mode=mode))}" for mode, name in PRESETS)


def crf_table(gpu: bool = False) -> str:
    """'H.264 20/24/28, HEVC 22/27/31, ...' for High/Balanced/Maximum."""
    rows = []
    for family in FAMILIES:
        if gpu and family not in _GPU:
            continue
        values = [(gpu_crf if gpu else cpu_crf)(family, CompressionSettings(mode=mode).quality_scale())
                  for mode, _ in PRESETS]
        rows.append(f"{SHORT[family]} {'/'.join(str(v) for v in values)}")
    return ", ".join(rows)
