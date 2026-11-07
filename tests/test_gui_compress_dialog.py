"""The Compress dialog's Advanced numbers say what Automatic gives, and the mouse wheel
scrolls without changing any setting."""

import os
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PIL import Image  # noqa: E402
from PySide6.QtCore import QPoint, QPointF, Qt  # noqa: E402
from PySide6.QtGui import QWheelEvent  # noqa: E402
from PySide6.QtWidgets import (QApplication, QComboBox, QScrollArea, QSlider, QSpinBox, QVBoxLayout,  # noqa: E402
                               QWidget)

from filex.gui import theme  # noqa: E402
from filex.services.compression import explain  # noqa: E402
from filex.services.compression.models import (Audio, CompressionSettings, Hardware, Mode,  # noqa: E402
                                               VideoCodec)

_app = QApplication.instance() or QApplication([])
theme.apply(_app)


def wheel(widget, steps: int = -1) -> None:
    centre = QPointF(widget.rect().center())
    event = QWheelEvent(centre, QPointF(widget.mapToGlobal(QPoint(0, 0))), QPoint(), QPoint(0, 120 * steps),
                        Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier, Qt.ScrollPhase.NoScrollPhase,
                        False)
    QApplication.sendEvent(widget, event)


class WheelTests(unittest.TestCase):
    def test_the_wheel_scrolls_the_page_but_changes_no_setting(self) -> None:
        area = QScrollArea()
        page = QWidget()
        layout = QVBoxLayout(page)
        combo, spin, slider = QComboBox(), QSpinBox(), QSlider(Qt.Orientation.Horizontal)
        combo.addItems(["one", "two", "three"])
        spin.setValue(5)
        slider.setValue(50)
        for widget in (combo, spin, slider):
            layout.addWidget(widget)
        layout.addSpacing(2000)
        area.setWidget(page)
        area.setWidgetResizable(True)
        area.resize(300, 200)
        area.show()
        QApplication.processEvents()
        for widget in (combo, spin, slider):
            before = area.verticalScrollBar().value()
            wheel(widget)
            self.assertEqual(area.verticalScrollBar().value() > before, True, type(widget).__name__)
        self.assertEqual((combo.currentIndex(), spin.value(), slider.value()), (0, 5, 50))
        area.close()

    def test_outside_a_scroll_area_the_wheel_is_dropped(self) -> None:
        combo = QComboBox()
        combo.addItems(["one", "two"])
        combo.show()
        wheel(combo)
        self.assertEqual(combo.currentIndex(), 0)
        combo.close()


class AutomaticTests(unittest.TestCase):
    def test_the_crf_follows_the_mode_codec_and_hardware(self) -> None:
        balanced = CompressionSettings()
        short, detail, value = explain.automatic_crf(balanced, VideoCodec.HEVC, Hardware.CPU, False)
        self.assertEqual((short, value), ("CRF 27", 27))
        self.assertIn("Balanced uses CRF 27", detail)
        short, _, value = explain.automatic_crf(balanced, VideoCodec.HEVC, Hardware.NVIDIA, True)
        self.assertEqual((short, value), ("CQ 36", 36))
        _, detail, value = explain.automatic_crf(balanced, VideoCodec.AUTO, Hardware.CPU, False)
        self.assertIsNone(value)
        self.assertIn("H.264 24, HEVC 27, AV1 43, VP9 42", detail)
        high = CompressionSettings(mode=Mode.HIGH)
        self.assertEqual(explain.automatic_crf(high, VideoCodec.H264, Hardware.CPU, False)[2], 20)
        for mode in (Mode.TARGET, Mode.LOSSLESS):
            self.assertIsNone(explain.automatic_crf(CompressionSettings(mode=mode), VideoCodec.H264,
                                                    Hardware.CPU, False)[2])

    def test_the_other_automatic_numbers(self) -> None:
        s = CompressionSettings(mode=Mode.CUSTOM, custom_quality=55)
        self.assertEqual(explain.automatic_image_quality(s), ("55", 55))
        self.assertEqual(explain.automatic_audio_kbps(CompressionSettings(mode=Mode.HIGH), Audio.AAC), ("192 kbps", 192))
        self.assertEqual(explain.automatic_audio_kbps(CompressionSettings(), Audio.OPUS), ("96 kbps", 96))
        self.assertEqual(explain.automatic_min_ssim(CompressionSettings())[0], "0.950")


class DialogTests(unittest.TestCase):
    def setUp(self) -> None:
        self._dir = tempfile.TemporaryDirectory()
        self.photo = Path(self._dir.name) / "photo.jpg"
        Image.new("RGB", (64, 48), "white").save(self.photo)
        self.video = Path(self._dir.name) / "clip.mp4"
        self.video.write_bytes(b"0" * 1000)  # the dialog only looks at the name and size

    def tearDown(self) -> None:
        self._dir.cleanup()

    def test_automatic_says_what_the_mode_gives_and_custom_starts_there(self) -> None:
        from filex.gui.compress_dialog import CompressDialog

        dialog = CompressDialog([self.photo, self.video])
        dialog.buttons[Mode.BALANCED].setChecked(True)
        dialog.v_codec.setCurrentIndex(dialog.v_codec.findData(VideoCodec.HEVC))
        dialog.v_hw.setCurrentIndex(dialog.v_hw.findData(Hardware.CPU))
        self.assertEqual(dialog.v_quality.combo.itemText(0), "Automatic: CRF 27")
        self.assertIn("Balanced uses CRF 27", dialog.v_crf_hint.text())
        self.assertEqual(dialog.i_quality.combo.itemText(0), "Automatic: 70")
        dialog.buttons[Mode.HIGH].setChecked(True)
        self.assertEqual(dialog.v_quality.combo.itemText(0), "Automatic: CRF 22")
        dialog.v_quality.combo.setCurrentIndex(1)  # Custom starts from what Automatic gave
        self.assertEqual(dialog.v_quality.value(), 22)
        self.assertEqual(dialog.settings().video.quality, 22)
        dialog.buttons[Mode.TARGET].setChecked(True)
        self.assertFalse(dialog.v_quality.isEnabled())
        dialog.close()

    def test_choices_come_back_as_their_enums_so_warnings_show(self) -> None:
        from filex.gui.compress_dialog import CompressDialog, _data
        from filex.services.compression.models import Container

        dialog = CompressDialog([self.video])
        dialog.v_codec.setCurrentIndex(dialog.v_codec.values.index(VideoCodec.H264))
        dialog.v_container.setCurrentIndex(dialog.v_container.values.index(Container.WEBM))
        self.assertIs(_data(dialog.v_codec), VideoCodec.H264)
        self.assertIs(dialog.settings().video.container, Container.WEBM)
        self.assertIn("WebM can't hold H.264", dialog.warning.text())
        dialog.close()


if __name__ == "__main__":
    unittest.main()
