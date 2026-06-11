"""Custom exceptions for ConvertX."""


class ConvertXError(Exception):
    """Base class for all ConvertX errors."""


class InputNotFoundError(ConvertXError):
    """Raised when the requested input file does not exist."""


class UnsupportedFormatError(ConvertXError):
    """Raised when no converter exists for a requested format."""


class ConverterNotFoundError(ConvertXError):
    """Raised when a converter cannot be resolved."""


class ConversionFailedError(ConvertXError):
    """Raised when a converter fails during execution."""
