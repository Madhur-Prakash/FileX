"""How alike the compressed copy is to the original.

Images: SSIM (structural similarity, 1.0 = identical) and PSNR on the luminance, computed
here with numpy. Videos: ffmpeg's ssim and psnr filters, and VMAF (Netflix's perceptual
score, 0-100) when ffmpeg was built with libvmaf; on a sample of frames spread over the
whole video, so a long film is checked in seconds rather than hours.
"""

from __future__ import annotations

import re
import subprocess

import numpy as np
from PIL import Image

from ...utils import NO_WINDOW

_SIDE = 1024  # images are compared at most this large: plenty for SSIM, and fast


def _luma(image: Image.Image, size: tuple[int, int]) -> np.ndarray:
    if image.mode in ("RGBA", "LA", "PA") or (image.mode == "P" and "transparency" in image.info):
        flat = Image.new("RGB", image.size, (255, 255, 255))
        flat.paste(image.convert("RGBA"), mask=image.convert("RGBA").getchannel("A"))
        image = flat
    grey = image.convert("L")
    if grey.size != size:
        grey = grey.resize(size, Image.Resampling.LANCZOS)
    return np.asarray(grey, np.float64)


def _blur(a: np.ndarray, sigma: float = 1.5) -> np.ndarray:
    radius = int(3 * sigma)
    x = np.arange(-radius, radius + 1)
    kernel = np.exp(-x ** 2 / (2 * sigma ** 2))
    kernel /= kernel.sum()
    padded = np.pad(a, radius, mode="reflect")
    h, w = a.shape
    rows = sum(kernel[i] * padded[:, i:i + w] for i in range(len(kernel)))  # separable: across, then down
    return sum(kernel[i] * rows[i:i + h, :] for i in range(len(kernel)))


def image_similarity(original: Image.Image, compressed: Image.Image, smooth: bool = False) -> dict[str, float]:
    """{"ssim": 0..1, "psnr": dB} of compressed against original, on what a viewer sees.
    ``smooth`` (for dithered palettes): both slightly blurred first, since the eye averages
    dithering's grain while SSIM would count every dot."""
    w, h = original.size
    scale = min(1.0, _SIDE / max(w, h))
    size = (max(8, round(w * scale)), max(8, round(h * scale)))
    a, b = _luma(original, size), _luma(compressed, size)
    if smooth:
        a, b = _blur(a, 1.0), _blur(b, 1.0)
    mse = float(((a - b) ** 2).mean())
    psnr = 99.0 if mse == 0 else 10 * float(np.log10(255 ** 2 / mse))
    c1, c2 = (0.01 * 255) ** 2, (0.03 * 255) ** 2
    mu_a, mu_b = _blur(a), _blur(b)
    var_a = _blur(a * a) - mu_a ** 2
    var_b = _blur(b * b) - mu_b ** 2
    cov = _blur(a * b) - mu_a * mu_b
    ssim_map = ((2 * mu_a * mu_b + c1) * (2 * cov + c2)) / ((mu_a ** 2 + mu_b ** 2 + c1) * (var_a + var_b + c2))
    return {"ssim": round(float(ssim_map.mean()), 4), "psnr": round(psnr, 2)}


def video_similarity(ffmpeg: str, original: str, compressed: str, info, out_size: tuple[int, int] | None,
                     out_fps: float | None, use_vmaf: bool, frames: int = 120, timeout: float = 900) -> dict[str, float]:
    """Compare the compressed video with the original on about ``frames`` frames. A copy made
    smaller on purpose is judged at its own size (the original scaled down to it), so the
    score measures the compression, not the resize that was asked for; the original is
    resampled to the copy's frame rate. {} when it cannot be measured."""
    rate = out_fps or info.fps or 30
    step = max(1, int(info.duration * rate) // frames)
    # both on the same clock first (phones record variable frame rates), then the same frames
    pick = f"fps={rate:.6g},select='not(mod(n\\,{step}))',setpts=N/TB"
    w, h = info.display_size
    if out_size and out_size[0] * out_size[1] < w * h:
        ow, oh = out_size
        ref = f"[1:v]scale={ow}:{oh}:flags=lanczos,{pick},format=yuv420p[ref]"
        dist = f"[0:v]{pick},format=yuv420p[dist]"
    else:
        ref = f"[1:v]{pick},format=yuv420p[ref]"
        dist = f"[0:v]scale={w}:{h}:flags=bicubic,{pick},format=yuv420p[dist]"
    metrics = ["ssim", "psnr"] + (["libvmaf=n_threads=8"] if use_vmaf else [])
    count = len(metrics)
    graph = (f"{dist};{ref};[dist]split={count}{''.join(f'[d{i}]' for i in range(count))};"
             f"[ref]split={count}{''.join(f'[r{i}]' for i in range(count))};"
             + ";".join(f"[d{i}][r{i}]{name}" for i, name in enumerate(metrics)))
    try:
        result = subprocess.run([ffmpeg, "-hide_banner", "-nostats", "-i", compressed, "-i", original,
                                 "-lavfi", graph, "-f", "null", "-"], capture_output=True, text=True,
                                timeout=timeout, creationflags=NO_WINDOW, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return {}
    err = result.stderr
    found: dict[str, float] = {}
    m = re.search(r"SSIM .*All:([\d.]+)", err)
    if m:
        found["ssim"] = round(float(m.group(1)), 4)
    m = re.search(r"PSNR .*average:([\d.]+|inf)", err)
    if m:
        found["psnr"] = 99.0 if m.group(1) == "inf" else round(float(m.group(1)), 2)
    m = re.search(r"VMAF score:\s*([\d.]+)", err)
    if m:
        found["vmaf"] = round(float(m.group(1)), 2)
    return found


def passes(measured: dict[str, float], min_ssim: float, min_vmaf: float) -> bool:
    """VMAF decides when it was measured (it tracks what people see best); else SSIM."""
    if "vmaf" in measured:
        return measured["vmaf"] >= min_vmaf
    if "ssim" in measured:
        return measured["ssim"] >= min_ssim
    return True
