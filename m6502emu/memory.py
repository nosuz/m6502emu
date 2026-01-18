from __future__ import annotations

from dataclasses import dataclass


@dataclass
class Memory:
    size: int = 0x10000

    def __post_init__(self) -> None:
        self.data = bytearray(self.size)
        self.loaded = bytearray(self.size)
        self.read_override = None

    def load_rom(self, addr: int, blob: bytes) -> None:
        addr &= 0xFFFF
        end = addr + len(blob)
        if end > self.size:
            raise ValueError("ROM image exceeds memory size")
        self.data[addr:end] = blob
        self.loaded[addr:end] = b"\x01" * len(blob)

    def read8(self, addr: int) -> int:
        masked = addr & 0xFFFF
        if self.read_override is not None:
            value = self.read_override(masked)
            if value is not None:
                return value & 0xFF
        return self.data[masked]

    def is_loaded(self, addr: int) -> bool:
        return self.loaded[addr & 0xFFFF] != 0

    def write8(self, addr: int, value: int) -> None:
        self.data[addr & 0xFFFF] = value & 0xFF
