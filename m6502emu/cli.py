from __future__ import annotations

import argparse
from pathlib import Path
from typing import Iterable, Tuple

from .cpu import CPU6502
from .devices import StdioConsole
from .io_profiles import PROFILES
from .logging import TraceLogger
from .memory import Memory


def parse_addr(value: str) -> int:
    try:
        return int(value, 0)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"invalid address: {value}") from exc


def parse_rom_arg(raw: str) -> Tuple[Path, int]:
    if ":" not in raw:
        raise argparse.ArgumentTypeError("--rom requires FILE:ADDR")
    path_str, addr_str = raw.rsplit(":", 1)
    if not path_str or not addr_str:
        raise argparse.ArgumentTypeError("--rom requires FILE:ADDR")
    path = Path(path_str)
    addr = parse_addr(addr_str)
    return path, addr


def load_roms(memory: Memory, rom_args: Iterable[str]) -> None:
    for raw in rom_args:
        path, addr = parse_rom_arg(raw)
        blob = path.read_bytes()
        memory.load_rom(addr, blob)


def resolve_start_addr(memory: Memory, start: int | None) -> int:
    if start is not None:
        return start & 0xFFFF
    if not (memory.is_loaded(0xFFFC) and memory.is_loaded(0xFFFD)):
        raise SystemExit("reset vector not available; use --start")
    lo = memory.read8(0xFFFC)
    hi = memory.read8(0xFFFD)
    return (hi << 8) | lo


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="m6502emu")
    parser.add_argument(
        "--rom",
        action="append",
        required=True,
        help="ROM image as FILE:ADDR (ADDR can be hex like 0xC000)",
    )
    parser.add_argument("--start", type=parse_addr, help="execution start address")
    parser.add_argument(
        "--io",
        choices=sorted(PROFILES.keys()),
        default="pet",
        help="I/O profile",
    )
    parser.add_argument("--log", help="trace log output file")
    parser.add_argument(
        "--max-steps",
        type=int,
        help="maximum number of instructions to execute before stopping",
    )
    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()

    memory = Memory()
    load_roms(memory, args.rom)

    profile = PROFILES[args.io]
    console = StdioConsole()

    logger = None
    if args.log:
        log_path = Path(args.log)
        logger = TraceLogger(log_path.open("w", encoding="utf-8"))

    cpu = CPU6502(memory=memory, logger=logger, io_profile=profile, console=console)
    cpu.reset(resolve_start_addr(memory, args.start))
    cpu.run(max_instructions=args.max_steps)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
