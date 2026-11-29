"""Editor windows the wheel opens for its interactive tools."""

from __future__ import annotations

from .adjust import AdjustDialog
from .annotate import AnnotateDialog
from .background import BackgroundDialog
from .crop import CropDialog
from .metadata import MetadataDialog
from .pages import PagesDialog
from .pdf_text import PdfTextDialog
from .redact import RedactDialog

EDITORS = {
    "crop": CropDialog,
    "edit": AdjustDialog,
    "annotate": AnnotateDialog,
    "addbg": BackgroundDialog,
    "redact": RedactDialog,
    "metadata": MetadataDialog,
    "pages": PagesDialog,
    "edittext": PdfTextDialog,
}
