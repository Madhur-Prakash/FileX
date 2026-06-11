"""Text processing helpers used by document converters."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(slots=True)
class ProcessedPage:
    index: int
    text: str


def normalize_pages(pages: list[str]) -> list[ProcessedPage]:
    return [ProcessedPage(index=index, text=text.strip()) for index, text in enumerate(pages, start=1)]
