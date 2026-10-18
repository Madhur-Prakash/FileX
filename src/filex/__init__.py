"""FileX package."""

from .converter import BaseConverter, ConverterRegistry
from .exceptions import ConvertXError

__all__ = ["BaseConverter", "ConverterRegistry", "ConvertXError"]
__version__ = "1.0.0"
