from dataclasses import dataclass
from typing import Dict


@dataclass(frozen=True)
class IOProfile:
    name: str
    chrin_addr: int
    chrout_addr: int


PROFILES: Dict[str, IOProfile] = {
    "pet": IOProfile(name="pet", chrin_addr=0xFFCF, chrout_addr=0xFFD2),
    "apple2": IOProfile(name="apple2", chrin_addr=0xFD0C, chrout_addr=0xFDED),
    "apple1": IOProfile(name="apple1", chrin_addr=0xF001, chrout_addr=0xF004),
}
