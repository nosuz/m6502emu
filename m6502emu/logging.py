from __future__ import annotations

from dataclasses import dataclass
from typing import TextIO


@dataclass
class TraceLogger:
    fp: TextIO

    def log(self, pc: int, mnemonic: str) -> None:
        self.fp.write(f"{pc:04X} {mnemonic}\n")
        self.fp.flush()
