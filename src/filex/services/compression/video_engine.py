"""Videos: look at the source with ffprobe, decide what to do with it, run ffmpeg.

Quality is set the way encoders are meant to be driven, by CRF (or NVENC's CQ), not by a
share of the original bitrate. The same number means different quality on different
encoders, so each one has its own table, measured: on a real 6-second clip, the values
below give about the same VMAF on every encoder (High ~96, Balanced ~94, Maximum
compression ~90). SVT-AV1 was not in the ffmpeg the tables were measured with; it uses
libaom's scale, which it is built to follow.

Fit under a size uses two-pass encoding where the encoder supports it, measures the file
it made, and tries again with a corrected bitrate if it came out too big.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path

from ...utils import NO_WINDOW
from . import quality_analyzer, size_optimizer
from .encoder_registry import Capabilities
from .models import (Audio, CancelToken, Cancelled, CompressionSettings, Container, Effort, Hardware, Mode, NotPossible,
                     Skipped, VideoCodec)
import itertools


# --- encoders ----------------------------------------------------------------------------


@dataclass(frozen=True)
class Encoder:
    name: str  # ffmpeg's name
    family: VideoCodec
    label: str
    gpu: bool
    anchors: tuple[int, int, int]  # CRF / CQ for High, Balanced, Maximum compression (measured)
    top: int  # the scale's worst value
    presets: tuple[list[str], list[str], list[str]]  # fast, balanced, maximum effort
    lossless: list[str] | None  # arguments for lossless, None if it can't
    ten_bit: bool  # can keep 10-bit (HDR) video
    two_pass: str  # "pass" (-pass 1/2), "x265", "internal" (NVENC multipass), "" (single pass)


ENCODERS = [
    Encoder("libx264", VideoCodec.H264, "H.264 (x264)", False, (20, 24, 28), 51,
            (["-preset", "veryfast"], ["-preset", "medium"], ["-preset", "slower"]), ["-qp", "0"], False, "pass"),
    Encoder("libx265", VideoCodec.HEVC, "H.265 / HEVC (x265)", False, (22, 27, 31), 51,
            (["-preset", "fast"], ["-preset", "medium"], ["-preset", "slow"]), ["lossless"], True, "x265"),
    Encoder("libsvtav1", VideoCodec.AV1, "AV1 (SVT-AV1)", False, (35, 43, 53), 63,
            (["-preset", "10"], ["-preset", "7"], ["-preset", "4"]), None, True, ""),
    Encoder("libaom-av1", VideoCodec.AV1, "AV1 (libaom)", False, (35, 43, 53), 63,
            (["-cpu-used", "8"], ["-cpu-used", "6"], ["-cpu-used", "4"]), ["-lossless", "1"], True, "pass"),
    Encoder("libvpx-vp9", VideoCodec.VP9, "VP9 (libvpx)", False, (36, 42, 49), 63,
            (["-cpu-used", "4"], ["-cpu-used", "2"], ["-cpu-used", "1"]), ["-lossless", "1"], True, "pass"),
    Encoder("h264_nvenc", VideoCodec.H264, "H.264 (NVIDIA NVENC)", True, (32, 36, 39), 51,
            (["-preset", "p3"], ["-preset", "p5"], ["-preset", "p7"]), ["-tune", "lossless"], False, "internal"),
    Encoder("hevc_nvenc", VideoCodec.HEVC, "H.265 / HEVC (NVIDIA NVENC)", True, (31, 36, 40), 51,
            (["-preset", "p3"], ["-preset", "p5"], ["-preset", "p7"]), ["-tune", "lossless"], True, "internal"),
    Encoder("av1_nvenc", VideoCodec.AV1, "AV1 (NVIDIA NVENC)", True, (42, 47, 53), 63,
            (["-preset", "p3"], ["-preset", "p5"], ["-preset", "p7"]), None, True, "internal"),
]
_BY_NAME = {encoder.name: encoder for encoder in ENCODERS}
_CPU_ORDER = {VideoCodec.H264: ["libx264"], VideoCodec.HEVC: ["libx265"], VideoCodec.AV1: ["libsvtav1", "libaom-av1"],
              VideoCodec.VP9: ["libvpx-vp9"]}
_GPU = {VideoCodec.H264: "h264_nvenc", VideoCodec.HEVC: "hevc_nvenc", VideoCodec.AV1: "av1_nvenc"}
_FAMILY_NAME = {VideoCodec.H264: "H.264", VideoCodec.HEVC: "H.265 / HEVC", VideoCodec.AV1: "AV1", VideoCodec.VP9: "VP9"}


def crf_for(encoder: Encoder, scale: int) -> int:
    """The shared 10-100 quality scale on this encoder's own CRF / CQ: through the measured
    anchors (90 High, 70 Balanced, 45 Maximum compression), and beyond them at both ends."""
    high, balanced, maximum = encoder.anchors
    points = [(100, max(0, high - 6)), (90, high), (70, balanced), (45, maximum), (10, min(encoder.top, maximum + 12))]
    scale = max(10, min(100, scale))
    for (q1, c1), (q2, c2) in itertools.pairwise(points):
        if q2 <= scale <= q1:
            return round(c2 + (c1 - c2) * (scale - q2) / (q1 - q2))
    return balanced


# --- the source ------------------------------------------------------------------------------


@dataclass
class AudioStream:
    codec: str
    bitrate: int


@dataclass
class VideoInfo:
    duration: float
    size: int
    container: str
    codec: str
    width: int
    height: int
    fps: float
    pix_fmt: str
    bit_depth: int
    hdr: bool
    rotation: int
    video_bitrate: int
    audio: list[AudioStream] = field(default_factory=list)
    subtitles: int = 0

    @property
    def display_size(self) -> tuple[int, int]:
        return (self.height, self.width) if self.rotation % 180 else (self.width, self.height)


def _ratio(text: str | None) -> float:
    try:
        num, _, den = (text or "0/1").partition("/")
        return float(num) / float(den or 1) if float(den or 1) else 0.0
    except ValueError:
        return 0.0


def probe(path: Path, caps: Capabilities) -> VideoInfo:
    """What the video is: codec, size, frame rate, depth, HDR, rotation, audio. From
    ffprobe; from ffmpeg's own summary when ffprobe is missing."""
    if caps.ffprobe:
        result = subprocess.run([caps.ffprobe, "-v", "error", "-print_format", "json", "-show_format", "-show_streams",
                                 str(path)], capture_output=True, text=True, timeout=120, creationflags=NO_WINDOW,
                                check=False)
        if result.returncode != 0:
            raise NotPossible(f"This video can't be read: {result.stderr.strip()[-300:] or 'unknown error'}")
        data = json.loads(result.stdout or "{}")
        streams, fmt = data.get("streams", []), data.get("format", {})
        video = next((s for s in streams if s.get("codec_type") == "video"
                      and not s.get("disposition", {}).get("attached_pic")), None)
        if video is None:
            raise NotPossible("This file has no video stream.")
        rotation = 0
        for side in video.get("side_data_list", []) or []:
            if "rotation" in side:
                rotation = int(float(side["rotation"]))
        rotation = rotation or int(video.get("tags", {}).get("rotate", 0) or 0)
        pix = video.get("pix_fmt", "")
        depth = int(video.get("bits_per_raw_sample") or (10 if "10" in pix else 12 if "12" in pix else 8))
        audio = [AudioStream(s.get("codec_name", ""), int(s.get("bit_rate") or 0)) for s in streams
                 if s.get("codec_type") == "audio"]
        duration = float(fmt.get("duration") or video.get("duration") or 0)
        return VideoInfo(
            duration=duration, size=int(fmt.get("size") or path.stat().st_size),
            container=fmt.get("format_name", ""), codec=video.get("codec_name", ""),
            width=int(video.get("width") or 0), height=int(video.get("height") or 0),
            fps=_ratio(video.get("avg_frame_rate")) or _ratio(video.get("r_frame_rate")), pix_fmt=pix,
            bit_depth=depth, hdr=video.get("color_transfer") in ("smpte2084", "arib-std-b67"),
            rotation=abs(rotation) % 360, video_bitrate=int(video.get("bit_rate") or 0), audio=audio,
            subtitles=sum(1 for s in streams if s.get("codec_type") == "subtitle"))
    # no ffprobe: what ffmpeg says about the input
    result = subprocess.run([caps.ffmpeg, "-hide_banner", "-i", str(path)], capture_output=True, text=True,
                            timeout=120, creationflags=NO_WINDOW, check=False)
    err = result.stderr
    m = re.search(r"Stream #\S+.*?: Video: (\w+)[^\n]*?, (\w+)[(,][^\n]*?(\d{2,5})x(\d{2,5})", err)
    if not m:
        raise NotPossible("This video can't be read.")
    d = re.search(r"Duration:\s*(\d+):(\d+):(\d+\.?\d*)", err)
    duration = int(d.group(1)) * 3600 + int(d.group(2)) * 60 + float(d.group(3)) if d else 0.0
    fps = re.search(r"([\d.]+) fps", err)
    vbr = re.search(r"Video:.*?(\d+) kb/s", err)
    audio = [AudioStream(a, 0) for a in re.findall(r"Audio: (\w+)", err)]
    return VideoInfo(duration, path.stat().st_size, path.suffix.lstrip("."), m.group(1), int(m.group(3)),
                     int(m.group(4)), float(fps.group(1)) if fps else 30.0, m.group(2), 10 if "10" in m.group(2) else 8,
                     "smpte2084" in err or "arib-std-b67" in err, 0, int(vbr.group(1)) * 1000 if vbr else 0, audio)


# --- the plan ------------------------------------------------------------------------------------

_CONTAINERS = {Container.MP4: ".mp4", Container.MKV: ".mkv", Container.WEBM: ".webm", Container.MOV: ".mov"}
# what ffmpeg's muxers accept (checked: MOV refuses AV1 and VP9, M4V takes only H.264)
_HOLDS_VIDEO = {".mp4": {"h264", "hevc", "av1", "vp9"}, ".m4v": {"h264"}, ".mov": {"h264", "hevc", "prores"},
                ".mkv": None, ".webm": {"vp9", "av1", "vp8"}}  # None: anything
_HOLDS_AUDIO = {".mp4": {"aac", "mp3", "alac", "ac3", "eac3", "opus", "flac"}, ".m4v": {"aac", "mp3", "ac3", "eac3"},
                ".mov": {"aac", "mp3", "alac", "ac3", "eac3", "pcm_s16le", "pcm_s24le"}, ".mkv": None,
                ".webm": {"opus", "vorbis"}}
_FAMILY_CODEC = {VideoCodec.H264: "h264", VideoCodec.HEVC: "hevc", VideoCodec.AV1: "av1", VideoCodec.VP9: "vp9"}


@dataclass
class Plan:
    suffix: str
    encoder: Encoder | None  # None: the video stream is copied
    crf: int | None
    effort: int
    filters: list[str]
    audio: list[str]
    audio_bps: int
    out_height: int  # the short side, as "1080p" means for portrait video too
    out_fps: float | None
    ten_bit: bool
    notes: list[str] = field(default_factory=list)

    @property
    def label(self) -> str:
        return self.encoder.label if self.encoder else "Copied (not re-encoded)"


def _effort(settings: CompressionSettings) -> int:
    effort = settings.video.preset
    if effort is Effort.AUTO:
        effort = Effort.MAXIMUM if settings.mode is Mode.MAXIMUM else Effort.BALANCED
    return {Effort.FAST: 0, Effort.BALANCED: 1, Effort.MAXIMUM: 2}[effort]


def _family(info: VideoInfo, settings: CompressionSettings, reencode_needed: bool) -> VideoCodec:
    chosen = settings.video.codec
    if chosen is not VideoCodec.AUTO:
        return chosen
    if settings.mode is Mode.LOSSLESS and not reencode_needed:
        return VideoCodec.COPY  # nothing beats the original stream itself
    # keep the source's codec family: HEVC (phones) stays HEVC, AV1 stays AV1
    by_codec = {"h264": VideoCodec.H264, "hevc": VideoCodec.HEVC, "av1": VideoCodec.AV1, "vp9": VideoCodec.VP9}
    if info.codec in by_codec:
        return by_codec[info.codec]
    return VideoCodec.HEVC if settings.mode is Mode.MAXIMUM else VideoCodec.H264


def _pick_encoder(family: VideoCodec, info: VideoInfo, settings: CompressionSettings, caps: Capabilities,
                  notes: list[str]) -> Encoder:
    cpu = next((_BY_NAME[n] for n in _CPU_ORDER[family] if caps.has(n)), None)
    gpu = _BY_NAME[_GPU[family]] if family in _GPU and caps.has(_GPU[family]) else None
    hardware = settings.video.hardware
    if hardware is Hardware.NVIDIA:
        if gpu:
            return gpu
        notes.append("No working NVIDIA encoder for this codec was found, so the CPU was used.")
    elif hardware is Hardware.AUTO and gpu:
        # the GPU for long or large jobs, where it saves minutes; the CPU packs tighter, so
        # it does Maximum compression, Lossless, and short clips
        big = info.width * info.height * max(info.duration, 1) > 1920 * 1080 * 120
        if (big and settings.mode not in (Mode.MAXIMUM, Mode.LOSSLESS)) or cpu is None:
            return gpu
    if cpu:
        return cpu
    if gpu:
        return gpu
    raise NotPossible(f"This ffmpeg has no {_FAMILY_NAME[family]} encoder.")


def _container(info: VideoInfo, source: Path, settings: CompressionSettings, codec: str, notes: list[str]) -> str:
    if settings.video.container is not Container.ORIGINAL:
        suffix = _CONTAINERS[settings.video.container]
        holds = _HOLDS_VIDEO[suffix]
        if holds is not None and codec not in holds:
            raise NotPossible(f"{suffix[1:].upper()} can't hold {codec.upper()} video; choose MKV, or another codec.")
        return suffix
    suffix = source.suffix.lower()
    holds = _HOLDS_VIDEO.get(suffix, set())
    if holds is None or codec in holds:
        return suffix
    fallback = ".webm" if codec == "vp9" and suffix == ".webm" else ".mkv" if codec == "vp9" else ".mp4"
    notes.append(f"{suffix[1:].upper() or 'This container'} can't hold {codec.upper()} video, so the copy is "
                 f"{fallback[1:].upper()}.")
    return fallback


def _audio(info: VideoInfo, suffix: str, settings: CompressionSettings, notes: list[str]) -> tuple[list[str], int]:
    """ffmpeg audio arguments, and the bitrate they give (for size budgets)."""
    if not info.audio or settings.video.audio is Audio.REMOVE:
        return ["-an"], 0
    holds = _HOLDS_AUDIO.get(suffix)
    choice = settings.video.audio
    if choice is Audio.KEEP:
        if holds is None or all(stream.codec in holds for stream in info.audio):
            return ["-c:a", "copy"], sum(stream.bitrate or 128_000 for stream in info.audio)
        choice = Audio.OPUS if suffix == ".webm" else Audio.AAC
        notes.append(f"The original audio can't go in {suffix[1:].upper()}, so it was re-encoded as {choice.value.upper()}.")
    if suffix == ".webm" and choice is Audio.AAC:
        choice = Audio.OPUS
        notes.append("WebM can't hold AAC, so the audio is Opus.")
    kbps = settings.video.audio_kbps or default_audio_kbps(settings.quality_scale(), choice)
    codec = "aac" if choice is Audio.AAC else "libopus"
    return ["-c:a", codec, "-b:a", f"{kbps}k"], kbps * 1000 * len(info.audio)


def default_audio_kbps(scale: int, choice: Audio) -> int:
    """The audio bitrate a mode gives when audio is re-encoded: AAC 192 / 128 / 96 kbps for
    High / Balanced / Maximum compression; Opus, being more efficient, three quarters of that."""
    aac = 192 if scale >= 85 else 128 if scale >= 60 else 96
    return aac if choice is Audio.AAC else round(aac * 0.75)


def plan(info: VideoInfo, source: Path, settings: CompressionSettings, caps: Capabilities) -> Plan:
    notes: list[str] = []
    video = settings.video
    src_short = min(info.display_size)
    height = min(video.height, src_short) if video.height else src_short
    fps = video.fps if video.fps and info.fps and video.fps < info.fps - 0.01 else None
    reencode_needed = height < src_short or fps is not None
    family = _family(info, settings, reencode_needed)
    effort = _effort(settings)
    if family is VideoCodec.COPY:
        if reencode_needed:
            raise NotPossible("Changing the resolution or frame rate needs re-encoding; choose a codec other than "
                              "Keep original.")
        suffix = _container(info, source, settings, info.codec, notes)
        audio, audio_bps = _audio(info, suffix, settings, notes)
        return Plan(suffix, None, None, effort, [], audio, audio_bps, src_short, None, False, notes)
    encoder = _pick_encoder(family, info, settings, caps, notes)
    suffix = _container(info, source, settings, _FAMILY_CODEC[family], notes)
    filters = []
    if height < src_short:
        filters.append(_scale(info, height))
    if fps:
        filters.append(f"fps={fps:g}")
    ten_bit = info.bit_depth > 8 and encoder.ten_bit
    if info.hdr and not encoder.ten_bit:
        if caps.tonemap:
            filters.append("zscale=t=linear:npl=100,format=gbrpf32le,zscale=p=bt709,tonemap=tonemap=hable:desat=0,"
                           "zscale=t=bt709:m=bt709:r=tv")
            notes.append(f"The HDR video was converted to standard range, since {encoder.label} can't keep HDR.")
        else:
            notes.append(f"{encoder.label} can't keep HDR, so colours may look washed out; HEVC or AV1 keep it.")
    if settings.mode is Mode.LOSSLESS and encoder.lossless is None:
        raise NotPossible(f"{encoder.label} can't encode losslessly; choose H.264, H.265, VP9 or Keep original.")
    crf = None if settings.mode is Mode.LOSSLESS else (video.quality or crf_for(encoder, settings.quality_scale()))
    audio, audio_bps = _audio(info, suffix, settings, notes)
    if info.subtitles and suffix != ".mkv":
        notes.append("Subtitles were left out: only MKV keeps them as they are.")
    return Plan(suffix, encoder, crf, effort, filters, audio, audio_bps, height, fps, ten_bit, notes)


# --- running ffmpeg --------------------------------------------------------------------------------


def _video_args(p: Plan, bitrate: int | None, pass_no: int | None) -> list[str]:
    e = p.encoder
    if e is None:
        return ["-c:v", "copy"]
    args = ["-c:v", e.name, *e.presets[p.effort]]
    if e.name in ("libaom-av1", "libvpx-vp9"):
        args += ["-row-mt", "1"] + (["-tiles", "2x2"] if e.name == "libaom-av1" else ["-deadline", "good"])
    x265 = ["log-level=error"]
    if bitrate is None and p.crf is None:  # lossless
        if e.lossless == ["lossless"]:
            x265.append("lossless=1")
        else:
            args += e.lossless or []
    elif bitrate is None:
        if e.gpu:
            args += ["-rc", "vbr", "-cq", str(p.crf), "-b:v", "0"]
        else:
            args += ["-crf", str(p.crf)] + (["-b:v", "0"] if e.name in ("libaom-av1", "libvpx-vp9") else [])
    else:
        args += ["-b:v", str(bitrate), "-maxrate", str(int(bitrate * 1.5)), "-bufsize", str(int(bitrate * 2))]
        if e.gpu:
            args += ["-rc", "vbr", "-multipass", "fullres"]
        elif pass_no and e.two_pass == "pass":
            args += ["-pass", str(pass_no), "-passlogfile", "filex2pass"]
        elif pass_no and e.two_pass == "x265":
            x265.append(f"pass={pass_no}:stats=filex2pass.log")
    if e.name == "libx265":
        args += ["-x265-params", ":".join(x265)]
    if e.family is VideoCodec.HEVC and p.suffix in (".mp4", ".mov"):
        args += ["-tag:v", "hvc1"]  # how Apple's players recognise HEVC
    if p.ten_bit:
        args += ["-pix_fmt", "p010le" if e.gpu else "yuv420p10le"]
    else:
        args += ["-pix_fmt", "yuv420p"]  # 8-bit 4:2:0: plays everywhere
    return args


def _command(ffmpeg: str, source: Path, out: str, p: Plan, bitrate: int | None, pass_no: int | None) -> list[str]:
    cmd = [ffmpeg, "-hide_banner", "-nostdin", "-y", "-i", str(source), "-map", "0:V:0"]
    first_pass = pass_no == 1
    if not first_pass:
        cmd += ["-map", "0:a?"]
        if p.suffix == ".mkv":
            cmd += ["-map", "0:s?", "-c:s", "copy"]
        cmd += ["-map_metadata", "0", "-map_chapters", "0"]
    if p.filters:
        cmd += ["-vf", ",".join(p.filters)]
    cmd += _video_args(p, bitrate, pass_no)
    if first_pass:  # the analysis pass writes nothing
        return cmd + ["-an", "-progress", "pipe:1", "-nostats", "-f", "null", "NUL" if os.name == "nt" else "/dev/null"]
    cmd += p.audio
    if p.suffix in (".mp4", ".m4v", ".mov"):
        cmd += ["-movflags", "+faststart"]
    return cmd + ["-progress", "pipe:1", "-nostats", out]


def _run(cmd: list[str], cwd: str, duration: float, progress, cancel: CancelToken, span: tuple[float, float]) -> None:
    """Run ffmpeg, reporting its real position over ``span`` of the bar, stoppable."""
    process = subprocess.Popen(cmd, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                               creationflags=NO_WINDOW)
    errors: list[str] = []
    reader = threading.Thread(target=lambda: errors.extend(process.stderr), daemon=True)
    reader.start()
    start, end = span
    try:
        for line in process.stdout:
            if _stop_requested(cancel):
                process.kill()
                break
            if line.startswith(("out_time_us=", "out_time_ms=")):
                try:
                    seconds = int(line.split("=", 1)[1]) / 1_000_000
                except ValueError:
                    continue
                share = min(1.0, seconds / duration) if duration else 0.0
                progress(int((start + (end - start) * share) * 1000), 1000)
        process.wait()
    finally:
        if process.poll() is None:
            process.kill()
            process.wait()
    reader.join(timeout=2)
    cancel.check()
    if process.returncode != 0:
        tail = "".join(errors).strip().splitlines()[-4:]
        raise RuntimeError("ffmpeg stopped: " + (" ".join(tail)[-400:] or f"exit code {process.returncode}"))


def _stop_requested(cancel: CancelToken) -> bool:
    """Cancel or Skip pressed (the caller raises the right one after killing ffmpeg)."""
    try:
        cancel.check()
    except (Cancelled, Skipped):
        return True
    return False


# --- the work --------------------------------------------------------------------------------------


@dataclass
class VideoOutcome:
    path: Path  # the encoded file (a temporary name beside the final one)
    suffix: str
    codec: str
    container: str
    quality: dict[str, float] = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)
    target_met: bool | None = None
    lossless: bool = False


_MIN_BPP = {VideoCodec.H264: 0.03, VideoCodec.HEVC: 0.02, VideoCodec.VP9: 0.02, VideoCodec.AV1: 0.015}
_HEIGHTS = [2160, 1440, 1080, 720, 540, 480, 360, 240]


def _scale(info: VideoInfo, short: int) -> str:
    """Scale so the short side is ``short`` (after rotation is applied), keeping the shape."""
    short -= short % 2
    w, h = info.display_size
    return f"scale=-2:{short}:flags=lanczos" if w >= h else f"scale={short}:-2:flags=lanczos"


def run_video(source: Path, temp_out: Path, settings: CompressionSettings, caps: Capabilities, progress, status,
              cancel: CancelToken) -> VideoOutcome:
    if not caps.ffmpeg:
        raise NotPossible("Videos need ffmpeg, which wasn't found.")
    info = probe(source, caps)
    if info.duration <= 0:
        raise NotPossible("This video's length can't be read, so it can't be compressed safely.")
    p = plan(info, source, settings, caps)
    temp_out = temp_out.with_suffix(p.suffix)
    if settings.mode is Mode.TARGET and p.encoder is None:
        raise NotPossible("Fitting a size needs re-encoding; choose a codec other than Keep original.")
    if (settings.video.codec is VideoCodec.AUTO and info.codec == "av1" and p.encoder is not None
            and settings.mode not in (Mode.TARGET, Mode.MAXIMUM) and not p.filters):
        raise NotPossible("This video is already AV1, the most efficient codec there is; re-encoding it would "
                          "lose quality for little or no saving.", kept=True)
    work = Path(tempfile.mkdtemp(prefix="filex-video-"))
    try:
        if settings.mode is Mode.TARGET and settings.target_bytes and p.encoder is not None:
            return _to_size(info, source, temp_out, p, settings, caps, progress, status, cancel, work)
        return _at_quality(info, source, temp_out, p, settings, caps, progress, status, cancel, work)
    finally:
        shutil.rmtree(work, ignore_errors=True)


def _encode(info, source, temp_out, p: Plan, caps, progress, status, cancel, work, bitrate=None,
            span=(0.0, 0.9)) -> None:
    """One encode (two passes when aiming at a bitrate with a two-pass encoder). Falls back
    to the CPU if a GPU encoder fails to start."""
    two = bitrate is not None and p.encoder is not None and p.encoder.two_pass in ("pass", "x265")
    try:
        if two:
            status(f"Pass 1 of 2 · {p.label}")
            _run(_command(caps.ffmpeg, source, str(temp_out), p, bitrate, 1), str(work), info.duration, progress,
                 cancel, (span[0], span[0] + (span[1] - span[0]) * 0.4))
            status(f"Pass 2 of 2 · {p.label}")
            _run(_command(caps.ffmpeg, source, str(temp_out), p, bitrate, 2), str(work), info.duration, progress,
                 cancel, (span[0] + (span[1] - span[0]) * 0.4, span[1]))
        else:
            status(f"Encoding · {p.label}")
            _run(_command(caps.ffmpeg, source, str(temp_out), p, bitrate, None), str(work), info.duration, progress,
                 cancel, span)
    except RuntimeError as exc:
        if p.encoder is None or not p.encoder.gpu:
            raise
        cpu = next((_BY_NAME[n] for n in _CPU_ORDER[p.encoder.family] if caps.has(n)), None)
        if cpu is None:
            raise
        p.notes.append(f"The NVIDIA encoder failed ({str(exc)[:120]}), so the CPU was used.")
        if p.crf is not None:  # the same quality, on the CPU encoder's own scale
            p.crf = crf_for(cpu, _scale_of(p.encoder, p.crf))
        p.encoder = cpu
        p.ten_bit = p.ten_bit and cpu.ten_bit
        _encode(info, source, temp_out, p, caps, progress, status, cancel, work, bitrate, span)


def _scale_of(encoder: Encoder, crf: int) -> int:
    """Back from an encoder's CRF to the shared scale (to carry a choice over to another encoder)."""
    return min(range(10, 101), key=lambda q: abs(crf_for(encoder, q) - crf))


def _measure(info, source, out, p: Plan, settings: CompressionSettings, caps, status) -> dict[str, float]:
    if not settings.check.enabled or p.encoder is None:
        return {}
    if info.hdr and not p.ten_bit:
        return {}  # tone-mapped: not comparable with the HDR original
    status("Checking quality" + (" (VMAF)" if caps.vmaf else " (SSIM)"))
    try:
        out_size = probe(out, caps).display_size
    except NotPossible:
        return {}
    return quality_analyzer.video_similarity(caps.ffmpeg, str(source), str(out), info, out_size, p.out_fps,
                                             use_vmaf=caps.vmaf)


def _at_quality(info, source, temp_out, p: Plan, settings, caps, progress, status, cancel, work) -> VideoOutcome:
    lossless = settings.mode is Mode.LOSSLESS
    best = None
    for attempt in range(3):
        _encode(info, source, temp_out, p, caps, progress, status, cancel, work, None, (0.0, 0.88))
        measured = _measure(info, source, temp_out, p, settings, caps, status)
        cancel.check()
        good = quality_analyzer.passes(measured, settings.min_ssim(), settings.min_vmaf()) or lossless
        if good or p.crf is None or attempt == 2 or not measured:
            best = measured
            break
        # under the quality limit: a better quality setting, once or twice
        step = 3 if p.encoder and p.encoder.top == 51 else 5
        score = f"VMAF {measured['vmaf']:.1f}" if "vmaf" in measured else f"SSIM {measured.get('ssim', 0):.3f}"
        p.notes.append(f"Quality {score} was under the limit, so it was encoded again at a higher quality.")
        p.crf = max(0, p.crf - step)
        best = measured
    if best and not lossless and not quality_analyzer.passes(best, settings.min_ssim(), settings.min_vmaf()):
        p.notes.append("The result is still under the quality limit; it was kept, as the closest FileX could get.")
    progress(1000, 1000)
    return VideoOutcome(temp_out, p.suffix, p.label, p.suffix[1:].upper(), best or {}, p.notes, None,
                        lossless and p.encoder is not None)


def _to_size(info, source, temp_out, p: Plan, settings, caps, progress, status, cancel, work) -> VideoOutcome:
    target = settings.target_bytes
    video_bps = size_optimizer.video_bitrate(target, info.duration, p.audio_bps)
    if video_bps <= 0:
        raise NotPossible(f"The audio alone takes more than {_human(target)}; remove the audio or lower its bitrate.")
    family = p.encoder.family
    w, h = info.display_size
    fps = p.out_fps or info.fps or 30
    height = p.out_height

    def needed(short: int) -> float:  # the least bitrate at this short side
        return size_optimizer.least_bitrate(_MIN_BPP[family], w * short / min(w, h), h * short / min(w, h), fps)

    if video_bps < needed(height):
        smaller = [x for x in _HEIGHTS if x < height and video_bps >= needed(x)]
        if settings.video.allow_resize and smaller:
            height = smaller[0]
            p.filters = [f for f in p.filters if not f.startswith("scale=")] + [_scale(info, height)]
            p.out_height = height
            p.notes.append(f"Scaled down to {height}p to fit {_human(target)} with acceptable quality.")
        else:
            least = size_optimizer.least_size(_MIN_BPP[family], w * height / min(w, h), h * height / min(w, h), fps,
                                              info.duration,
                                              p.audio_bps)
            hint = "" if settings.video.allow_resize else " Allow a lower resolution, or choose a larger size."
            raise NotPossible(f"{_human(target)} is too small for {round(info.duration)} s of {height}p video at "
                              f"acceptable quality; it needs about {_human(int(least))}.{hint}")
    size = 0
    for attempt in range(3):
        status(f"Aiming at {_human(target)}" + (f" (try {attempt + 1})" if attempt else ""))
        _encode(info, source, temp_out, p, caps, progress, status, cancel, work, int(video_bps), (0.0, 0.85))
        size = temp_out.stat().st_size
        if size <= target:
            break
        video_bps = size_optimizer.corrected(video_bps, target, size)  # measured too big: aim lower
        p.notes.append(f"Came out at {_human(size)}; encoded again aiming lower.")
    if size > target:
        raise NotPossible(f"Couldn't get under {_human(target)} (the closest was {_human(size)}).")
    measured = _measure(info, source, temp_out, p, settings, caps, status)
    if measured and not quality_analyzer.passes(measured, settings.min_ssim(), settings.min_vmaf()):
        score = f"VMAF {measured['vmaf']:.1f}" if "vmaf" in measured else f"SSIM {measured.get('ssim', 0):.3f}"
        raise NotPossible(f"At {_human(target)} the quality would drop to {score}, under the limit you set. "
                          "Choose a larger size, allow a lower resolution, or lower the limit.")
    progress(1000, 1000)
    return VideoOutcome(temp_out, p.suffix, p.label, p.suffix[1:].upper(), measured, p.notes, True)


def _human(n: int) -> str:
    from ...utils import human_size

    return human_size(n)


def frame_png(ffmpeg: str, path: Path, at: float) -> bytes | None:
    """One frame as PNG bytes, for the before/after preview."""
    try:
        result = subprocess.run([ffmpeg, "-hide_banner", "-v", "error", "-ss", f"{max(0.0, at):.2f}", "-i", str(path),
                                 "-frames:v", "1", "-vf", "scale='min(960,iw)':-2", "-f", "image2pipe", "-vcodec", "png",
                                 "-"], capture_output=True, timeout=60, creationflags=NO_WINDOW, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return result.stdout if result.returncode == 0 and result.stdout else None


def wait_free(path: Path, seconds: float = 2.0) -> None:
    """Windows can hold a file a moment after ffmpeg exits; wait for it before renaming."""
    deadline = time.time() + seconds
    while time.time() < deadline:
        try:
            with open(path, "rb+"):
                return
        except OSError:
            time.sleep(0.1)
