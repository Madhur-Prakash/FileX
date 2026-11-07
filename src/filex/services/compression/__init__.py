"""FileX's compression engine for images and videos (2.0).

* ``models``: settings (modes, advanced choices) and measured results;
* ``engine``: compress a file or a batch, safely (temporary file, atomic rename);
* ``image_engine`` / ``video_engine``: the encoders and the decisions for each kind;
* ``encoder_registry`` / ``hardware``: what this machine can encode with;
* ``quality_analyzer``: SSIM, PSNR and VMAF; ``size_optimizer``: fitting a size;
* ``metadata``: EXIF, colour profiles and orientation.

The engine has no UI code; the desktop app and the CLI both drive it.
"""

from .engine import compress_file, compress_files, kind_of, summary
from .models import CancelToken, CompressionResult, CompressionSettings, Mode

__all__ = ["CancelToken", "CompressionResult", "CompressionSettings", "Mode", "compress_file", "compress_files",
           "kind_of", "summary"]
