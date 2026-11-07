"""The Compress dialog: six modes, and Advanced settings for images, videos and the quality
check. It only builds a ``CompressionSettings``; all the encoding lives in
``services.compression``. The last choices are remembered."""

from __future__ import annotations

import json
from pathlib import Path

from PySide6.QtCore import QSettings, Qt, QTimer
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox,
                               QFormLayout, QHBoxLayout, QLabel, QRadioButton, QScrollArea, QSlider, QSpinBox,
                               QToolButton, QVBoxLayout, QWidget)

from ..services.compression import encoder_registry, explain
from ..services.compression.engine import kind_of
from ..services.compression.models import (Audio, CompressionSettings, Container, Effort, Hardware, ImageFormat, Kind,
                                           Mode, VideoCodec)
from ..utils import human_size
from . import shell, theme

_KEY = "compression/settings"
_OPEN_KEY = "compression/advanced_open"

MODES = [
    (Mode.BALANCED, "Balanced (recommended)", "Much smaller, with no loss you'd notice."),
    (Mode.MAXIMUM, "Maximum compression", "The smallest files. Slower, and some fine detail may go."),
    (Mode.HIGH, "High quality", "Keeps nearly every detail; saves less."),
    (Mode.LOSSLESS, "Lossless", "Nothing is lost. Files may not get smaller: most are already compressed."),
    (Mode.CUSTOM, "Custom quality", "Your own quality, from 10 (smallest) to 100 (best)."),
    (Mode.TARGET, "Fit under", "The best quality that fits; FileX says so if it can't be done."),
]


def _combo(items: list[tuple[str, object]], current: object, disabled: dict[object, str] | None = None) -> QComboBox:
    box = QComboBox()
    for label, value in items:
        box.addItem(label, value)
        if disabled and value in disabled:
            index = box.count() - 1
            box.model().item(index).setEnabled(False)
            box.setItemData(index, disabled[value], Qt.ItemDataRole.ToolTipRole)
    # Qt hands back a str-based enum (VideoCodec.HEVC) as a plain 'hevc', which no `is` check
    # matches: keep the real values, and read them with _data().
    box.values = [value for _, value in items]
    index = box.values.index(current) if current in box.values else 0
    box.setCurrentIndex(index)
    return box


def _data(box: QComboBox):
    """The selected item's value as it was given, enums included (see _combo)."""
    return box.values[box.currentIndex()]


class AutoValue(QWidget):
    """A number the mode normally picks: a drop-down saying what Automatic gives right now
    ("Automatic: CRF 27"), or Custom with a number box that starts from that value."""

    def __init__(self, low: float, high: float, value: float | None, suffix: str = "", decimals: int = 0,
                 step: float = 1) -> None:
        super().__init__()
        self.combo = QComboBox()
        # Long "Automatic: …" texts mustn't widen the dialog; a hint under the field has the detail.
        self.combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.combo.setMinimumContentsLength(18)
        self.combo.addItem("Automatic")
        self.combo.addItem("Custom")
        if decimals:
            self.spin = QDoubleSpinBox()
            self.spin.setDecimals(decimals)
            self.spin.setSingleStep(step)
        else:
            self.spin = QSpinBox()
        self.spin.setRange(low, high)
        self.spin.setSuffix(suffix)
        self.spin.setMinimumWidth(90)
        self.automatic: float | None = None  # what Automatic gives now; where Custom starts
        self._custom_seen = value is not None
        if value is not None:
            self.spin.setValue(value)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.combo, 1)
        layout.addWidget(self.spin)
        self.combo.setCurrentIndex(1 if value is not None else 0)
        self.spin.setVisible(value is not None)
        self.combo.currentIndexChanged.connect(self._switched)

    def _switched(self, index: int) -> None:
        custom = index == 1
        if custom and not self._custom_seen and self.automatic is not None:
            self.spin.setValue(self.automatic)  # start from what Automatic would have used
        self._custom_seen = self._custom_seen or custom
        self.spin.setVisible(custom)

    def set_automatic(self, text: str, value: float | None, usable: bool = True) -> None:
        """Show what Automatic means now; ``usable`` False when the mode doesn't use it."""
        self.combo.setItemText(0, f"Automatic: {text}")
        self.automatic = value
        self.setEnabled(usable)
        self.setToolTip("" if usable else f"Not used: {text}.")

    def set_range(self, low: float, high: float) -> None:
        self.spin.setRange(low, high)

    def value(self) -> float | None:
        # Kept even when the mode doesn't use it, so it's still there when you switch back.
        return self.spin.value() if self.combo.currentIndex() == 1 else None


def _int(value: float | None) -> int | None:
    return None if value is None else int(value)


def _section(text: str) -> QLabel:
    label = QLabel(text.upper())
    label.setObjectName("Section")
    return label


def _hint(text: str) -> QLabel:
    label = QLabel(text)
    label.setObjectName("Subtle")
    label.setWordWrap(True)
    return label


class CompressDialog(QDialog):
    def __init__(self, paths: list[Path], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.paths = paths
        self.setWindowTitle("Compress")
        self.setWindowIcon(theme.app_icon())
        self.setMinimumWidth(500)
        self._store = QSettings("FileX", "FileX")
        try:
            saved = json.loads(self._store.value(_KEY, "", str) or "{}")
        except ValueError:
            saved = {}
        settings = CompressionSettings.from_dict(saved)
        self.caps = encoder_registry.capabilities()
        kinds = {kind_of(path) for path in paths}
        self.has_images, self.has_videos = "image" in kinds, "video" in kinds
        self.total_bytes = sum(path.stat().st_size for path in paths if path.is_file())

        heading = QLabel("Compress")
        heading.setObjectName("Title")
        names = paths[0].name if len(paths) == 1 else f"{len(paths)} files"
        intro = _hint(f"How should {names} ({human_size(self.total_bytes)} now) be compressed?")

        # --- the modes --------------------------------------------------------------------
        modes = QVBoxLayout()
        modes.setSpacing(2)
        self.group = QButtonGroup(self)
        self.buttons: dict[Mode, QRadioButton] = {}
        for mode, label, hint in MODES:
            if mode is Mode.TARGET and len(paths) > 1:
                label = "Fit each file under"
            button = QRadioButton(label)
            self.group.addButton(button)
            self.buttons[mode] = button
            row = QHBoxLayout()
            row.addWidget(button)
            if mode is Mode.CUSTOM:
                self.custom = QSlider(Qt.Orientation.Horizontal)
                self.custom.setRange(10, 100)
                self.custom.setValue(settings.custom_quality)
                self.custom_label = QLabel()
                self.custom_label.setMinimumWidth(30)
                self.custom.valueChanged.connect(
                    lambda v, b=button: (self.custom_label.setText(str(v)), b.setChecked(True)))
                self.custom_label.setText(str(self.custom.value()))
                row.addWidget(self.custom, 1)
                row.addWidget(self.custom_label)
            elif mode is Mode.TARGET:
                self.target = self._target_box(settings.target_bytes)
                self.target.valueChanged.connect(lambda _, b=button: b.setChecked(True))
                row.addWidget(self.target)
                row.addStretch()
            else:
                row.addStretch()
            modes.addLayout(row)
            note = _hint(hint)
            note.setContentsMargins(26, 0, 0, 6)
            modes.addWidget(note)
        self.buttons.get(settings.mode, self.buttons[Mode.BALANCED]).setChecked(True)

        # --- advanced ------------------------------------------------------------------------
        self.toggle = QToolButton()
        self.toggle.setText("Advanced settings")
        self.toggle.setCheckable(True)
        self.toggle.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.toggle.setArrowType(Qt.ArrowType.RightArrow)
        self.advanced = self._advanced(settings)
        scroll = QScrollArea()
        scroll.setWidget(self.advanced)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        scroll.setMinimumHeight(330)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll = scroll
        self.toggle.toggled.connect(self._show_advanced)

        self.warning = _hint("")
        self.warning.setStyleSheet(f"color: {theme.WARNING.name()};")
        self.warning.hide()

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        ok = buttons.button(QDialogButtonBox.StandardButton.Ok)
        ok.setText("Compress")
        ok.setObjectName("Primary")
        buttons.accepted.connect(self._accept)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 18, 22, 18)
        layout.setSpacing(10)
        layout.addWidget(heading)
        layout.addWidget(intro)
        layout.addLayout(modes)
        layout.addWidget(self.toggle, 0, Qt.AlignmentFlag.AlignLeft)
        layout.addWidget(scroll)
        layout.addWidget(self.warning)
        layout.addWidget(buttons)
        open_ = self._store.value(_OPEN_KEY, False, bool)
        scroll.setVisible(open_)
        self.toggle.setChecked(open_)
        self._check()
        self._wire_automatic()
        QTimer.singleShot(0, self._fit_height)

    def _fit_height(self) -> None:
        """Exactly as tall as the content at this width: wrapped hints only know their height
        once the width is known, and adjustSize guesses taller, leaving gaps."""
        layout = self.layout()
        height = layout.heightForWidth(self.width()) if layout.hasHeightForWidth() else self.sizeHint().height()
        self.resize(self.width(), max(height, layout.minimumSize().height()))

    # --- pieces ----------------------------------------------------------------------------

    def _target_box(self, saved: int | None) -> QDoubleSpinBox:
        # Small files get their target in KB: "0.07 MB" means nothing to most people.
        self.unit = 1024 if self.total_bytes < 1024 * 1024 else 1024 * 1024
        box = QDoubleSpinBox()
        box.setDecimals(0 if self.unit == 1024 else 2)
        box.setRange(5 if self.unit == 1024 else 0.05, 100_000_000 if self.unit == 1024 else 100_000)
        box.setSuffix(" KB" if self.unit == 1024 else " MB")
        half = round(self.total_bytes / self.unit / 2, box.decimals()) if self.total_bytes else 1.0
        box.setValue(max(box.minimum(), half))
        return box

    def _advanced(self, s: CompressionSettings) -> QWidget:
        caps = self.caps
        panel = QWidget()
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(0, 0, 8, 0)
        layout.setSpacing(8)
        if self.has_images:
            layout.addWidget(_section("Images"))
            form = QFormLayout()
            missing = {}
            if not caps.avif:
                missing[ImageFormat.AVIF] = "This Pillow build can't write AVIF."
            if not caps.jxl:
                missing[ImageFormat.JXL] = "Needs cjxl (libjxl) on the PATH."
            self.i_format = _combo([("Automatic (recommended)", ImageFormat.AUTO), ("Same as the original",
                                    ImageFormat.ORIGINAL), ("JPEG", ImageFormat.JPEG), ("WebP", ImageFormat.WEBP),
                                    ("AVIF", ImageFormat.AVIF), ("JPEG XL", ImageFormat.JXL), ("PNG", ImageFormat.PNG)],
                                   s.image.output_format, missing)
            self.i_format.setToolTip("Automatic keeps each image's format, except BMP (no compression of its own), "
                                     "which becomes PNG or JPEG.")
            self.i_kind = _combo([("Automatic", Kind.AUTO), ("Lossy", Kind.LOSSY), ("Lossless", Kind.LOSSLESS)],
                                 s.image.kind)
            self.i_quality = AutoValue(10, 100, s.image.quality)
            self.i_quality.combo.setToolTip(explain.QUALITY_HINT)
            self.i_effort = _combo([("Automatic", Effort.AUTO), ("Fast", Effort.FAST), ("Balanced", Effort.BALANCED),
                                    ("Maximum (slowest, smallest)", Effort.MAXIMUM)], s.image.effort)
            form.addRow("Output format", self.i_format)
            form.addRow("Compression", self.i_kind)
            form.addRow("Quality", self.i_quality)
            form.addRow("", _hint(explain.QUALITY_HINT))
            form.addRow("Effort", self.i_effort)
            layout.addLayout(form)
            self.i_exif = QCheckBox("Keep EXIF details (camera, date, location)")
            self.i_icc = QCheckBox("Keep the colour profile")
            self.i_alpha = QCheckBox("Keep transparency")
            self.i_orient = QCheckBox("Keep orientation (portrait photos stay upright)")
            self.i_res = QCheckBox("Keep the original resolution (Fit under won't scale down)")
            for box, on in ((self.i_exif, s.image.keep_exif), (self.i_icc, s.image.keep_icc),
                            (self.i_alpha, s.image.keep_transparency), (self.i_orient, s.image.keep_orientation),
                            (self.i_res, s.image.keep_resolution)):
                box.setChecked(on)
                box.toggled.connect(self._check)
                layout.addWidget(box)
            self.i_format.currentIndexChanged.connect(self._check)
            self.i_kind.currentIndexChanged.connect(self._check)
            found = ["OxiPNG" if caps.oxipng else "Pillow PNG", "AVIF" if caps.avif else None,
                     "HEIC" if caps.heif else None, "JPEG XL" if caps.jxl else None,
                     "jpegtran" if caps.jpegtran else None, "pngquant" if caps.pngquant else None]
            layout.addWidget(_hint("Image encoders found: " + ", ".join(f for f in found if f) + "."))
        if self.has_videos:
            layout.addWidget(_section("Videos"))
            form = QFormLayout()
            names = {VideoCodec.H264: ("libx264", "h264_nvenc"), VideoCodec.HEVC: ("libx265", "hevc_nvenc"),
                     VideoCodec.AV1: ("libsvtav1", "libaom-av1", "av1_nvenc"), VideoCodec.VP9: ("libvpx-vp9",)}
            missing = {codec: "Not in this ffmpeg." for codec, encoders in names.items()
                       if not any(caps.has(e) for e in encoders)}
            self.v_codec = _combo([("Automatic (keeps the source's codec)", VideoCodec.AUTO),
                                   ("Keep original (no re-encoding)", VideoCodec.COPY), ("H.264", VideoCodec.H264),
                                   ("H.265 / HEVC", VideoCodec.HEVC), ("AV1", VideoCodec.AV1), ("VP9", VideoCodec.VP9)],
                                  s.video.codec, missing)
            self.v_container = _combo([("Same as the original", Container.ORIGINAL), ("MP4", Container.MP4),
                                       ("MKV", Container.MKV), ("WebM", Container.WEBM), ("MOV", Container.MOV)],
                                      s.video.container)
            self.v_quality = AutoValue(0, 63, s.video.quality)
            self.v_quality.combo.setToolTip(explain.CRF_SCALE)
            self.v_crf_hint = _hint(explain.CRF_SCALE)
            self.v_preset = _combo([("Automatic", Effort.AUTO), ("Faster", Effort.FAST), ("Balanced", Effort.BALANCED),
                                    ("Slower (smaller files)", Effort.MAXIMUM)], s.video.preset)
            self.v_res = _combo([("Original", None), ("4K (2160p)", 2160), ("1440p", 1440), ("1080p", 1080),
                                 ("720p", 720), ("Custom…", -1)],
                                s.video.height if s.video.height in (None, 2160, 1440, 1080, 720) else -1)
            self.v_height = QSpinBox()
            self.v_height.setRange(144, 4320)
            self.v_height.setSuffix(" p")
            self.v_height.setValue(s.video.height or 1080)
            self.v_res.currentIndexChanged.connect(lambda _: self.v_height.setVisible(_data(self.v_res) == -1))
            self.v_height.setVisible(_data(self.v_res) == -1)
            res = QHBoxLayout()
            res.addWidget(self.v_res, 1)
            res.addWidget(self.v_height)
            self.v_fps = _combo([("Original", None), ("60", 60.0), ("30", 30.0), ("24", 24.0), ("Custom…", -1.0)],
                                s.video.fps if s.video.fps in (None, 60.0, 30.0, 24.0) else -1.0)
            self.v_fps_value = QDoubleSpinBox()
            self.v_fps_value.setRange(1, 240)
            self.v_fps_value.setSuffix(" fps")
            self.v_fps_value.setValue(s.video.fps or 30)
            self.v_fps.currentIndexChanged.connect(
                lambda _: self.v_fps_value.setVisible(_data(self.v_fps) == -1.0))
            self.v_fps_value.setVisible(_data(self.v_fps) == -1.0)
            fps = QHBoxLayout()
            fps.addWidget(self.v_fps, 1)
            fps.addWidget(self.v_fps_value)
            self.v_audio = _combo([("Keep original", Audio.KEEP), ("AAC", Audio.AAC), ("Opus", Audio.OPUS),
                                   ("Remove audio", Audio.REMOVE)], s.video.audio)
            self.v_kbps = AutoValue(32, 320, s.video.audio_kbps, " kbps")
            gpu = caps.gpu or "NVIDIA GPU"
            self.v_hw = _combo([("Automatic", Hardware.AUTO), ("CPU only", Hardware.CPU), (f"NVIDIA: {gpu}",
                                Hardware.NVIDIA)], s.video.hardware,
                               {} if caps.gpu_encoders else {Hardware.NVIDIA: "No working NVIDIA encoder was found."})
            form.addRow("Codec", self.v_codec)
            form.addRow("Container", self.v_container)
            form.addRow("Quality (CRF)", self.v_quality)
            form.addRow("", self.v_crf_hint)
            form.addRow("Speed", self.v_preset)
            form.addRow("Resolution", res)
            form.addRow("Frame rate", fps)
            form.addRow("Audio", self.v_audio)
            form.addRow("Audio bitrate", self.v_kbps)
            form.addRow("Hardware", self.v_hw)
            layout.addLayout(form)
            self.v_resize = QCheckBox("Fit under may lower the resolution to reach the size")
            self.v_resize.setChecked(s.video.allow_resize)
            layout.addWidget(self.v_resize)
            for box in (self.v_codec, self.v_container):
                box.currentIndexChanged.connect(self._check)
            found = sorted(e for e in caps.video_encoders if e in ("libx264", "libx265", "libsvtav1", "libaom-av1",
                                                                     "libvpx-vp9"))
            gpus = sorted(caps.gpu_encoders)
            layout.addWidget(_hint("Video encoders found: " + ", ".join(found + gpus) + "."
                                   if caps.ffmpeg else "ffmpeg wasn't found, so videos can't be compressed."))
        layout.addWidget(_section("Quality check"))
        self.q_on = QCheckBox("Check the result's quality, and keep it only if it passes")
        self.q_on.setChecked(s.check.enabled)
        layout.addWidget(self.q_on)
        form = QFormLayout()
        self.q_ssim = AutoValue(0.5, 1.0, s.check.min_ssim, decimals=3, step=0.005)
        form.addRow("Minimum similarity (SSIM)", self.q_ssim)
        if self.has_videos:
            self.q_vmaf = AutoValue(40, 99, round(s.check.min_vmaf) if s.check.min_vmaf is not None else None)
            form.addRow("Minimum VMAF (videos)", self.q_vmaf)
        layout.addLayout(form)
        layout.addWidget(_hint("Automatic uses each mode's own limit. SSIM 1.000 and VMAF 100 mean identical."
                               + ("" if caps.vmaf or not self.has_videos else
                                  " This ffmpeg has no VMAF, so videos are checked by SSIM.")))
        layout.addStretch()
        return panel

    # --- behaviour -----------------------------------------------------------------------

    def _wire_automatic(self) -> None:
        """Keep each "Automatic: …" saying what the current choices give."""
        for button in self.buttons.values():
            button.toggled.connect(self._refresh_automatic)
        self.custom.valueChanged.connect(self._refresh_automatic)
        self.q_on.toggled.connect(self._refresh_automatic)
        if self.has_videos:
            for box in (self.v_codec, self.v_hw, self.v_audio):
                box.currentIndexChanged.connect(self._refresh_automatic)
        self._refresh_automatic()

    def _current(self) -> CompressionSettings:
        mode = next((mode for mode, button in self.buttons.items() if button.isChecked()), Mode.BALANCED)
        return CompressionSettings(mode=mode, custom_quality=self.custom.value())

    def _refresh_automatic(self) -> None:
        s, checking = self._current(), self.q_on.isChecked()
        if self.has_images:
            text, value = explain.automatic_image_quality(s)
            self.i_quality.set_automatic(text, value, value is not None)
        if self.has_videos:
            codec, hardware = _data(self.v_codec), _data(self.v_hw)
            short, detail, value = explain.automatic_crf(s, codec, hardware, bool(self.caps.gpu_encoders))
            used = s.mode not in (Mode.TARGET, Mode.LOSSLESS) and codec is not VideoCodec.COPY
            self.v_quality.set_automatic(short, value, used)
            self.v_quality.set_range(*explain.crf_range(codec))
            self.v_crf_hint.setText(detail)
            audio = _data(self.v_audio)
            text, value = explain.automatic_audio_kbps(s, audio)
            self.v_kbps.set_automatic(text, value, audio is not Audio.REMOVE)
            text, value = explain.automatic_min_vmaf(s)
            self.q_vmaf.set_automatic(text, value, checking and self.caps.vmaf)
        text, value = explain.automatic_min_ssim(s)
        self.q_ssim.set_automatic(text, value, checking)


    def _show_advanced(self, on: bool) -> None:
        self.toggle.setArrowType(Qt.ArrowType.DownArrow if on else Qt.ArrowType.RightArrow)
        self.scroll.setVisible(on)
        QTimer.singleShot(0, self._fit_height)  # grow for the settings, shrink back without them

    def _image_traits(self) -> list[tuple[Path, bool, bool]]:
        """(path, has transparency, animated) for the first images, read once (headers only)."""
        if not hasattr(self, "_traits"):
            from PIL import Image

            self._traits = []
            for path in [p for p in self.paths if kind_of(p) == "image"][:60]:
                try:
                    with Image.open(path) as image:
                        alpha = image.mode in ("RGBA", "LA", "PA") or "transparency" in image.info
                        animated = getattr(image, "n_frames", 1) > 1 and image.format in ("GIF", "PNG", "WEBP")
                except Exception:
                    continue
                self._traits.append((path, alpha, animated))
        return self._traits

    def _check(self) -> None:
        """Explain choices that won't work for some of the files, before they are tried."""
        problems = []
        if self.has_images:
            fmt = _data(self.i_format)
            for path, alpha, animated in self._image_traits():
                if fmt is ImageFormat.JPEG and alpha and self.i_alpha.isChecked():
                    problems.append(f"{path.name} has transparency, which JPEG can't keep. Turn off Keep transparency "
                                    "to put it on white, or choose WebP, AVIF or PNG.")
                if fmt is ImageFormat.JPEG and animated:
                    problems.append(f"{path.name} is animated, which JPEG can't hold.")
                if len(problems) >= 3:
                    break
            if _data(self.i_kind) is Kind.LOSSLESS and fmt is ImageFormat.AVIF:
                problems.append("AVIF can't be saved losslessly here; choose PNG, WebP or JPEG XL.")
        if self.has_videos:
            codec, box = _data(self.v_codec), _data(self.v_container)
            if box is Container.WEBM and codec in (VideoCodec.H264, VideoCodec.HEVC):
                problems.append("WebM can't hold H.264 or H.265; choose VP9 or AV1, or another container.")
        self.warning.setText("\n".join(problems))
        self.warning.setVisible(bool(problems))

    def settings(self) -> CompressionSettings:
        s = CompressionSettings()
        s.mode = next(mode for mode, button in self.buttons.items() if button.isChecked())
        s.custom_quality = self.custom.value()
        s.target_bytes = int(self.target.value() * self.unit) if s.mode is Mode.TARGET else None
        if self.has_images:
            s.image.output_format = _data(self.i_format)
            s.image.kind = _data(self.i_kind)
            s.image.quality = _int(self.i_quality.value())
            s.image.effort = _data(self.i_effort)
            s.image.keep_exif = self.i_exif.isChecked()
            s.image.keep_icc = self.i_icc.isChecked()
            s.image.keep_transparency = self.i_alpha.isChecked()
            s.image.keep_orientation = self.i_orient.isChecked()
            s.image.keep_resolution = self.i_res.isChecked()
        if self.has_videos:
            s.video.codec = _data(self.v_codec)
            s.video.container = _data(self.v_container)
            s.video.quality = _int(self.v_quality.value())
            s.video.preset = _data(self.v_preset)
            height = _data(self.v_res)
            s.video.height = self.v_height.value() if height == -1 else height
            fps = _data(self.v_fps)
            s.video.fps = self.v_fps_value.value() if fps == -1.0 else fps
            s.video.audio = _data(self.v_audio)
            s.video.audio_kbps = _int(self.v_kbps.value())
            s.video.hardware = _data(self.v_hw)
            s.video.allow_resize = self.v_resize.isChecked()
            vmaf = self.q_vmaf.value()
            s.check.min_vmaf = float(vmaf) if vmaf is not None else None
        s.check.enabled = self.q_on.isChecked()
        ssim = self.q_ssim.value()
        s.check.min_ssim = round(ssim, 3) if ssim is not None else None
        return s

    def _accept(self) -> None:
        settings = self.settings()
        # remember everything, merging with what was saved for the kinds not shown this time
        try:
            saved = json.loads(self._store.value(_KEY, "", str) or "{}")
        except ValueError:
            saved = {}
        data = settings.to_dict()
        if not self.has_images and "image" in saved:
            data["image"] = saved["image"]
        if not self.has_videos and "video" in saved:
            data["video"] = saved["video"]
        self._store.setValue(_KEY, json.dumps(data))
        self._store.setValue(_OPEN_KEY, self.toggle.isChecked())
        self.accept()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        # Opened right after a drop, while Explorer is still the program in use.
        QTimer.singleShot(0, lambda: shell.bring_to_front(self))


def ask_compress(paths: list[Path], parent: QWidget | None = None) -> dict | None:
    dialog = CompressDialog(paths, parent)
    if dialog.exec() != QDialog.DialogCode.Accepted:
        return None
    return {"settings": dialog.settings().to_dict()}
