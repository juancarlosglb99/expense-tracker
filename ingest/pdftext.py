"""Positional text extraction on top of pdfplumber.

Words are grouped into visual lines (by top coordinate), preserving x positions so
parsers can classify numbers into columns (DEPOSITOS vs RETIROS vs SALDO) by
proximity to the column header centers.
"""
from __future__ import annotations

from dataclasses import dataclass

import pdfplumber


@dataclass
class Word:
    text: str
    x0: float
    x1: float
    top: float

    @property
    def center(self) -> float:
        return (self.x0 + self.x1) / 2


@dataclass
class Line:
    words: list[Word]
    page_index: int

    @property
    def text(self) -> str:
        return " ".join(w.text for w in self.words)


def extract_lines(path: str) -> list[Line]:
    """All lines of the document, page order, top-to-bottom, words left-to-right."""
    lines: list[Line] = []
    with pdfplumber.open(path) as pdf:
        for page_index, page in enumerate(pdf.pages):
            words = page.extract_words(x_tolerance=1.5, y_tolerance=2.0)
            words.sort(key=lambda w: (w["top"], w["x0"]))
            current: list[Word] = []
            current_top: float | None = None
            for w in words:
                word = Word(text=w["text"], x0=w["x0"], x1=w["x1"], top=w["top"])
                if current_top is not None and abs(word.top - current_top) <= 2.5:
                    current.append(word)
                else:
                    if current:
                        current.sort(key=lambda x: x.x0)
                        lines.append(Line(words=current, page_index=page_index))
                    current = [word]
                    current_top = word.top
            if current:
                current.sort(key=lambda x: x.x0)
                lines.append(Line(words=current, page_index=page_index))
    return lines


def full_text(lines: list[Line]) -> str:
    return "\n".join(line.text for line in lines)


def nearest_column(x_center: float, columns: dict[str, float]) -> str:
    """Name of the column whose header center is closest to x_center."""
    return min(columns.items(), key=lambda kv: abs(kv[1] - x_center))[0]
