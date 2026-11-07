"""Fitting a size: the search for images and the bitrate arithmetic for videos.

Nothing here guesses at the result: every candidate is encoded and its real size compared
with the target; for video the budget is only a starting point, corrected by what the
encoder actually produced.
"""

from __future__ import annotations

from typing import Callable

CONTAINER_SHARE = 0.03  # what a container spends on its own bookkeeping, roughly


def highest_fitting(encode: Callable[[int], bytes], target: int, check: Callable[[], None],
                    status: Callable[[str], None], where: str = "", lo: int = 10, hi: int = 95) -> list[tuple[int, bytes]]:
    """Binary search for the highest quality whose encoding fits ``target`` bytes. Returns
    every (quality, bytes) tried (the caller picks the best that fits and passes the
    quality check). At most about seven encodes."""
    status(f"Trying quality {hi}{where}")
    tried = [(hi, encode(hi))]
    if len(tried[-1][1]) <= target:
        return tried
    check()
    status(f"Trying quality {lo}{where}")
    tried.append((lo, encode(lo)))
    if len(tried[-1][1]) > target:
        return tried
    while hi - lo > 2:
        check()
        mid = (lo + hi) // 2
        status(f"Trying quality {mid}{where}")
        data = encode(mid)
        tried.append((mid, data))
        lo, hi = (mid, hi) if len(data) <= target else (lo, mid)
    return tried


def first_fitting(encode: Callable[[int], bytes], steps: tuple[int, ...], target: int, check: Callable[[], None],
                  status: Callable[[str], None], where: str = "") -> list[tuple[int, bytes]]:
    """For encoders with a few meaningful levels (palettes): best level first, stop at the
    first that fits."""
    tried = []
    for q in steps:
        check()
        status(f"Trying {q}{where}")
        data = encode(q)
        tried.append((q, data))
        if len(data) <= target:
            break
    return tried


def video_bitrate(target_bytes: int, duration: float, audio_bps: int) -> float:
    """Bits per second left for the picture once audio and the container are paid for."""
    return (target_bytes * 8 * (1 - CONTAINER_SHARE) - audio_bps * duration) / duration


def least_bitrate(bits_per_pixel: float, width: float, height: float, fps: float) -> float:
    """Below this the picture falls apart, whatever the encoder."""
    return bits_per_pixel * width * height * fps


def least_size(bits_per_pixel: float, width: float, height: float, fps: float, duration: float, audio_bps: int) -> int:
    video = least_bitrate(bits_per_pixel, width, height, fps) * duration
    return int((video + audio_bps * duration) / 8 / (1 - CONTAINER_SHARE))


def corrected(bitrate: float, target: int, actual: int) -> float:
    """The next bitrate to try after a file came out ``actual`` bytes for a ``target``."""
    return bitrate * target / actual * 0.97
