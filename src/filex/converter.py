"""Core converter abstractions and registry."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, ClassVar

from .exceptions import ConverterNotFoundError


class BaseConverter(ABC):
    """Common interface for all converters."""

    input_format: ClassVar[str]
    output_format: ClassVar[str]

    @abstractmethod
    def convert(
        self,
        input_path: Path,
        output_path: Path,
        on_progress: Callable[[int, int], None] | None = None,
    ) -> None:
        """Convert one file into another."""


@dataclass(slots=True)
class ConverterRegistry:
    """Simple plugin-style converter registry."""

    _converters: dict[tuple[str, str], type[BaseConverter]]

    def __init__(self) -> None:
        self._converters = {}

    def register(self, converter_cls: type[BaseConverter]) -> type[BaseConverter]:
        key = (converter_cls.input_format.lower(), converter_cls.output_format.lower())
        self._converters[key] = converter_cls
        return converter_cls

    def get(self, input_format: str, output_format: str) -> type[BaseConverter]:
        key = (input_format.lower(), output_format.lower())
        try:
            return self._converters[key]
        except KeyError as exc:
            raise ConverterNotFoundError(
                f"No converter registered for {input_format!r} -> {output_format!r}"
            ) from exc

    def available(self) -> list[tuple[str, str]]:
        return sorted(self._converters)


registry = ConverterRegistry()


def register_converter(converter_cls: type[BaseConverter]) -> type[BaseConverter]:
    return registry.register(converter_cls)


def convert(
    input_path: Path,
    output_path: Path,
    input_format: str,
    output_format: str,
    on_progress: Callable[[int, int], None] | None = None,
) -> None:
    converter_cls = registry.get(input_format, output_format)
    converter_cls().convert(input_path, output_path, on_progress=on_progress)
