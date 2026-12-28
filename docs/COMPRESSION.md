# Compression guide

[← README](../README.md) · [Installation](INSTALLATION.md) · [Dependencies](DEPENDENCIES.md) · [Desktop app](DESKTOP_APP.md) · [CLI](CLI.md) · **Compression** · [Upload Worker](../filex-upload/README.md) · [Security](../SECURITY.md) · [Changelog](../CHANGELOG.md) · [License](../LICENSE.md)

Everything about `filex compress`: the modes, every flag, and how images, videos, PDFs, Word documents and ZIP archives are compressed.

> The desktop app's [Compress dialog](DESKTOP_APP.md#compressing-images-and-videos) and the [interactive menu](CLI.md#compress-file-flow) offer the same choices.

## Contents

- [Basic usage](#basic-usage)
- [Flags](#flags)
  - [How much to compress](#how-much-to-compress)
  - [Image flags](#image-flags)
  - [Video flags](#video-flags)
  - [Quality check flags](#quality-check-flags)
- [More examples](#more-examples)
- [How images are compressed](#how-images-are-compressed)
- [How videos are compressed](#how-videos-are-compressed)
- [Optional encoders](#optional-encoders)
- [PDF, DOCX and ZIP](#pdf-docx-and-zip)

---

## Basic usage

`filex compress` (alias `filex cmp`) supports:

- **PDF** and **DOCX**
- **Images:** JPEG, PNG, WebP, AVIF, HEIC, GIF, TIFF, BMP, ICO
- **Video:** MP4, MOV, MKV, WebM, AVI…
- **ZIP** archives

Images and videos go through FileX's compression engine, the same one the desktop app uses.

```bash
filex compress report.pdf -o report_compressed.pdf

# Images
filex compress photo.jpg -o photo_compressed.jpg
filex compress screenshot.png --mode lossless -o screenshot_small.png
filex compress photo.heic --format avif -o photo.avif

# Video (requires ffmpeg)
filex compress clip.mp4 -o clip_compressed.mp4
filex compress IMG_0001.mov --mode maximum -o IMG_0001_small.mov
filex compress recording.mkv --video-codec av1 -o recording_av1.mkv

# Word document and ZIP archive
filex compress document.docx -o document_compressed.docx
filex compress project.zip -o project_compressed.zip
```

A progress bar shows while it works. The result gives the measured sizes, the format and codec, and the quality FileX measured, as the desktop app's results window does:

```
Compressed IMG_0001.mov: 48.2 MB → 14.9 MB (69% smaller; MOV, H.265 / HEVC (x265))
  Quality: VMAF 94.2, SSIM 0.982, PSNR 41.3 dB
File saved to IMG_0001_small.mov
```

## Flags

- **Every choice in the desktop app's [Compress dialog](DESKTOP_APP.md#compressing-images-and-videos) has a flag**, so the CLI and the app compress alike.
- **`filex compress --help` lists them all**, with what each one gives in each mode when you leave it out. These are the numbers the dialog shows as *Automatic*.
- **Flags you leave out** mean the same defaults as the dialog.
- **The output's extension counts.** For an image or video, an `-o` with a different extension chooses the format or container, unless `--format` or `--container` says otherwise. `-o photo.webp` makes a WebP, and `-o clip.mkv` makes an MKV.

### How much to compress

Choose one, or none for `--quality 85`.

| Flag | In the app | What it does |
|------|------------|--------------|
| `--mode balanced\|maximum\|high\|lossless` | Balanced, Maximum compression, High quality, Lossless | One of the presets. |
| `--quality N` | Custom quality | Your own quality from 1 to 100: the image's own quality, and for video the codec's calibrated CRF for that quality ([below](#how-videos-are-compressed)). `100` means lossless. |
| `--target-size MB` | Fit under | The best quality that fits within that size, checked on the file actually written. |
| `--allow-resize` | *Keep the original resolution* off, *Fit under may lower the resolution* on | With `--target-size`, images and videos may be scaled down to reach the size. |

### Image flags

Ignored for other files.

| Flag | In the app | What it does |
|------|------------|--------------|
| `--format auto\|original\|jpeg\|webp\|avif\|jxl\|png` | Output format | `auto` keeps the format, except BMP, which has no compression of its own. `jxl` needs [cjxl](DEPENDENCIES.md#optional-image-encoders). |
| `--image-compression auto\|lossy\|lossless` | Compression | Lossy or lossless; `auto` follows the mode. |
| `--image-quality 10-100` | Quality | The encoder's quality, instead of the mode's (High 90, Balanced 70, Maximum 45, or your `--quality`). One scale for every format. |
| `--effort auto\|fast\|balanced\|maximum` | Effort | How hard to work: `maximum` is slowest and smallest. |
| `--no-keep-exif` | Keep EXIF details | Removes camera, date and location details. |
| `--no-keep-color-profile` | Keep the colour profile | Removes the colour profile. |
| `--no-keep-transparency` | Keep transparency | Puts transparent areas on white, for example to make a JPEG. |
| `--no-keep-orientation` | Keep orientation | Doesn't keep the rotation flag. |

All four are kept by default. `--keep-exif`, `--keep-color-profile`, `--keep-transparency` and `--keep-orientation` say so explicitly, for example to override a script's earlier flag.

### Video flags

Ignored for other files.

| Flag | In the app | What it does |
|------|------------|--------------|
| `--video-codec auto\|copy\|h264\|hevc\|av1\|vp9` | Codec | `auto` keeps the source's codec family; `copy` doesn't re-encode. |
| `--container original\|mp4\|mkv\|webm\|mov` | Container | The file type to write. |
| `--crf 0-63` | Quality (CRF) | The encoder's own CRF (CQ on NVIDIA), instead of the [calibrated one](#how-videos-are-compressed). Lower is better quality and a bigger file: 0-51 for H.264 and HEVC, 0-63 for AV1 and VP9. |
| `--speed auto\|faster\|balanced\|slower` | Speed | `slower` makes smaller files. |
| `--resolution 4k\|1440\|1080\|720\|N` | Resolution | The short side, from 144 to 4320 (`1080p` works too). Never scaled up. |
| `--fps 1-240` | Frame rate | Never raised. |
| `--audio keep\|aac\|opus\|remove` | Audio | Keep the original stream, re-encode it, or remove it. |
| `--audio-bitrate 32-320` | Audio bitrate | In kbps, when re-encoding audio, instead of the mode's (AAC 192, 128 or 96 for High, Balanced or Maximum; Opus three quarters of that). |
| `--hardware auto\|cpu\|nvidia` | Hardware | `auto` uses an NVIDIA GPU for long or large videos. |

### Quality check flags

For images and videos.

| Flag | In the app | What it does |
|------|------------|--------------|
| `--no-quality-check` | Check the result's quality | Keeps the result without measuring it. |
| `--min-ssim 0.5-1.0` | Minimum similarity (SSIM) | The lowest similarity a result may have, instead of the mode's (High 0.980, Balanced 0.950, Maximum 0.900, Fit under 0.850). |
| `--min-vmaf 40-99` | Minimum VMAF | Videos: the lowest VMAF a result may have, when ffmpeg has libvmaf, instead of the mode's (High 94, Balanced 90, Maximum 82, Fit under 70). |

## More examples

```bash
# A phone video to share: 1080p H.264 with AAC audio, in an MP4
filex compress IMG_0001.mov --video-codec h264 --resolution 1080 --audio aac -o IMG_0001_share.mp4

# A screen recording under 25 MB, allowed to drop to a lower resolution if it must
filex compress recording.mp4 --target-size 25 --allow-resize -o recording_small.mp4

# A photo for the web: WebP, without location and camera details
filex compress IMG_0002.jpg --format webp --no-keep-exif -o IMG_0002.webp

# A PNG compressed losslessly, as hard as possible
filex compress diagram.png --mode lossless --effort maximum -o diagram_small.png
```

`filex encoders` (alias `filex enc`) lists the image and video encoders this computer has, the same list the dialog shows. See [Checking that FileX found them](DEPENDENCIES.md#checking-that-filex-found-them).

## How images are compressed

Each format has its own encoder. EXIF details (including the rotation flag phone photos rely on), the colour profile and XMP are kept, as is every frame of an animation.

| Format | Encoder |
|--------|---------|
| JPEG | libjpeg-turbo (Pillow); lossless optimisation by jpegtran when installed |
| PNG | OxiPNG for lossless. Below quality 80, at most 256 colours, dithered, kept only if it still looks the same; by pngquant when you've installed it |
| WebP / AVIF / HEIC | libwebp / libavif / libheif |
| JPEG XL | libjxl's `cjxl` when installed, including lossless JPEG recompression: the original JPEG can be rebuilt exactly from the .jxl |
| GIF | FFmpeg palettes for lossy, Pillow for lossless |
| TIFF | Deflate (lossless), or JPEG inside TIFF |
| ICO | every size stored as an optimised PNG |
| BMP | no compression of its own: saved as PNG or JPEG |

- **Fit under:** a binary search for the highest quality that fits, about seven encodes at most, each measured. It may scale the picture down only if you allow it.
- **Never bigger:** if the result isn't smaller than the original, the original is kept, unless you asked for another format.

## How videos are compressed

- **Quality is set by `CRF`** (or `CQ` on NVIDIA), the way encoders are meant to be driven, not by a share of the original bitrate.
- **Each encoder has its own table**, because the same `CRF` means different quality on different encoders.
- **The result is alike everywhere:** on a real clip, these give about the same `VMAF` on every encoder (High ≈ 96, Balanced ≈ 94, Maximum ≈ 90).

| Encoder | High | Balanced | Maximum |
|---------|------|----------|---------|
| x264 (H.264) | 20 | 24 | 28 |
| x265 (HEVC) | 22 | 27 | 31 |
| libaom / SVT-AV1 (AV1) | 35 | 43 | 53 |
| libvpx (VP9) | 36 | 42 | 49 |
| NVENC H.264 / HEVC / AV1 | 32 / 31 / 42 | 36 / 36 / 47 | 39 / 40 / 53 |

- **The codec follows the source.** H.264 stays H.264. HEVC (iPhones and most phones) stays 10-bit HEVC, tagged so Apple devices play it. An AV1 video isn't re-encoded at all, since nothing would be gained.
- **Rotation and frame rate:** rotation is applied so the copy plays upright. Resolution and frame rate are only changed if you ask, and resolutions name the short side, so 1080p portrait video is 1080×1920.
- **Audio, subtitles and metadata:** audio is copied when the container can hold it. Subtitles are kept in MKV. Metadata and chapters are kept.
- **HDR:** HDR stays HDR with HEVC and AV1. With H.264, HDR video is tone-mapped to standard range.
- **Hardware:** Automatic uses your NVIDIA GPU for long or large videos, and the CPU otherwise, since the CPU packs tighter. If the GPU encoder fails, the CPU takes over. GPU encoders are only offered after they've been tried on this machine.
- **Fit under:**
  1. FileX works out the bitrate the size allows, after audio and the container's overhead.
  2. It encodes in two passes where the encoder supports it.
  3. It measures the file, and encodes again aiming lower if it came out too big.
  4. If the size is too small for the length at acceptable quality, FileX says how big it needs to be. Allow a lower resolution, and it scales down to fit instead.
- **Safe writing:** every copy is written to a temporary file and renamed into place only when complete. A cancelled or failed job leaves nothing behind, and the original is never touched.

## Optional encoders

- **`cjxl` / `djxl`** (JPEG XL), **`jpegtran`** (lossless JPEG) and **`pngquant`** (better PNG palettes) are used when FileX finds them. See [Optional image encoders](DEPENDENCIES.md#optional-image-encoders).
- **An ffmpeg *full* build** adds `SVT-AV1`, a much faster AV1 encoder.
- **The installer bundles** `ffmpeg` and `ffprobe`, and the libjxl and `jpegtran` tools when the machine that builds it has them.
- **`pngquant` is GPL**, so it is never bundled.

## PDF, DOCX and ZIP

`--quality` (default **85**) sets how hard they're compressed:

| Quality | Effect |
|---------|--------|
| `100` | Structure-only - removes unreferenced fonts, resources, and old revision data; recompresses streams; images untouched |
| `95` | Near-lossless - barely any visual difference |
| `85` | Default - good balance of size and quality |
| `65` | Noticeable reduction - smaller file, slight quality loss |
| `40` | Aggressive - smallest file, visible quality loss |

- **PDF:** embedded images are re-encoded as JPEG at the given quality, then all streams are deflate-compressed and duplicate objects are removed.
- **DOCX:** embedded media in `word/media/` is re-encoded and the ZIP container is repacked at maximum compression.

For **ZIP**, the archive is repacked entry by entry:

- **Each entry is deflated only when that is worth doing.**
  - Formats already held compressed (images, video, audio, nested archives) are stored as-is.
  - Entries the source archive already measured keep its verdict.
  - Any remaining entry over 4 MB is probed by deflating a 256 KB sample first.
  - So gigabytes of incompressible data (model weights, encrypted blobs, media) are copied at I/O speed instead of being recompressed for nothing.
- **Below quality `100`, the media *inside* the archive is also re-encoded:**
  - images and videos through the compression engine;
  - PDFs through the PDF compressor;
  - nested `.zip` / `.docx` / `.xlsx` / `.pptx` files by recursing into them, up to 3 levels deep.
- **No entry can grow.** Every replacement is kept only when it is actually smaller than the entry it replaces.
- **Nothing is renamed, reordered, or dropped.** Unpacking the output gives the same files.
- **Missing tools are skipped safely.** Entries whose nested compressor is unavailable (for example a video when `ffmpeg` is not installed) are copied across untouched.

With `--target-size`:

- **PDF and DOCX** step through quality levels `85 → 70 → 55 → 40 → 25 → 10`, stopping as soon as the output fits.
- **ZIP** starts from the reduction actually needed (`target ÷ original`) and runs at most **three** passes.
- **A file that already fits** is copied as-is.

---

[← README](../README.md) · [Installation](INSTALLATION.md) · [Dependencies](DEPENDENCIES.md) · [Desktop app](DESKTOP_APP.md) · [CLI](CLI.md) · **Compression** · [Upload Worker](../filex-upload/README.md) · [Security](../SECURITY.md) · [Changelog](../CHANGELOG.md) · [License](../LICENSE.md)
