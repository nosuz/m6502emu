from __future__ import annotations

from dataclasses import dataclass


@dataclass
class Memory:
    size: int = 0x10000

    def __post_init__(self) -> None:
        self.data = bytearray(self.size)
        self.loaded = bytearray(self.size)
        self.read_override = None
        self.write_hook = None
        self.read_only_ranges: list[tuple[int, int]] = []

    def add_read_only_range(self, start: int, end: int) -> None:
        start &= 0xFFFF
        if end <= 0:
            return
        if end > self.size:
            end = self.size
        if start >= end:
            return
        self.read_only_ranges.append((start, end))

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
        masked = addr & 0xFFFF
        for start, end in self.read_only_ranges:
            if start <= masked < end:
                return
        self.data[masked] = value & 0xFF
        if self.write_hook is not None:
            self.write_hook(masked, value & 0xFF)
