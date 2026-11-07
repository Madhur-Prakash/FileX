"""FileX package."""

from .converter import BaseConverter, ConverterRegistry
from .exceptions import ConvertXError

__all__ = ["BaseConverter", "ConverterRegistry", "ConvertXError"]


def _installed_version() -> str:
    """The version pyproject.toml gave this install, so there is only one place to bump it.
    FileX.exe carries the same metadata (FileX.spec copies it)."""
    from importlib.metadata import PackageNotFoundError, version

    try:
        return version("filex")
    except PackageNotFoundError:  # imported from a source tree that was never installed
        return "0+unknown"


__version__ = _installed_version()
