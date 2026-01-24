from __future__ import annotations

import argparse
import os
import signal
from pathlib import Path
from typing import Iterable, Tuple

from .cpu import CPU6502
from .devices import EmulatorExit, StdioConsole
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


def resolve_start_addr(memory: Memory, start: int | None, bin_start: int | None) -> int:
    if start is not None:
        return start & 0xFFFF
    if bin_start is not None:
        return bin_start & 0xFFFF
    if not (memory.is_loaded(0xFFFC) and memory.is_loaded(0xFFFD)):
        raise SystemExit("reset vector not available; use --start")
    lo = memory.read8(0xFFFC)
    hi = memory.read8(0xFFFD)
    return (hi << 8) | lo


def load_plain_bin(memory: Memory, path: Path, addr: int = 0x0200) -> int:
    data = path.read_bytes()
    memory.load_rom(addr, data)
    return addr & 0xFFFF


def init_apple2_basic_vars(memory: Memory, mem_size: int = 0xC000) -> None:
    mem_size &= 0xFFFF
    lo = mem_size & 0xFF
    hi = (mem_size >> 8) & 0xFF
    memory.write8(0x0072, lo)  # FRETOP
    memory.write8(0x0073, hi)
    memory.write8(0x0076, lo)  # MEMSIZ
    memory.write8(0x0077, hi)
    memory.add_read_only_range(mem_size, memory.size)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="m6502emu")
    parser.add_argument(
        "bin",
        nargs="?",
        help="binary to load at $0200 when no --rom/--start are given",
    )
    parser.add_argument(
        "--rom",
        action="append",
        help="ROM image as FILE:ADDR (ADDR can be hex like 0xC000)",
    )
    parser.add_argument("--start", type=parse_addr, help="execution start address")
    parser.add_argument(
        "--io",
        choices=sorted(PROFILES.keys()),
        default="pet",
        help="I/O profile",
    )
    parser.add_argument(
        "--ptr-base",
        type=parse_addr,
        default=0x28,
        help="PET BASIC pointer base address (0x26 or 0x28)",
    )
    parser.add_argument(
        "--break-target",
        type=parse_addr,
        help="address to jump to when Ctrl-C is detected",
    )
    parser.add_argument(
        "--iscntc",
        type=parse_addr,
        help="address of ISCNTC routine for Ctrl-C polling",
    )
    parser.add_argument("--log", help="trace log output file")
    parser.add_argument(
        "--pet-screen-capture",
        action="store_true",
        help="log writes to PET screen memory ($8000-$83E7)",
    )
    parser.add_argument("--dump-mem", help="dump full memory to a binary file")
    parser.add_argument(
        "--max-steps",
        type=int,
        help="maximum number of instructions to execute before stopping",
    )
    parser.add_argument(
        "--kill",
        action="store_true",
        help="stop a running emulator instance",
    )
    return parser


def pid_file() -> Path:
    return Path("/tmp/m6502emu.pid")


def write_pid() -> None:
    pid_file().write_text(f"{os.getpid()}\n", encoding="utf-8")


def clear_pid() -> None:
    try:
        pid_file().unlink()
    except FileNotFoundError:
        pass


def kill_running() -> int:
    path = pid_file()
    if not path.exists():
        raise SystemExit("no running emulator (pid file missing)")
    pid_str = path.read_text(encoding="utf-8").strip()
    try:
        pid = int(pid_str)
    except ValueError as exc:
        raise SystemExit("invalid pid file contents") from exc
    try:
        os.kill(pid, signal.SIGTERM)
    except ProcessLookupError as exc:
        raise SystemExit("no running emulator (pid not found)") from exc
    return 0


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()

    if args.kill:
        return kill_running()

    if not args.rom and not args.bin:
        raise SystemExit("--rom or a binary file is required unless --kill is used")

    memory = Memory()
    bin_start = None
    if args.bin:
        bin_start = load_plain_bin(memory, Path(args.bin))
    if args.rom:
        load_roms(memory, args.rom)

    profile = PROFILES[args.io]
    if profile.name == "apple2":
        init_apple2_basic_vars(memory)

    logger = None
    if args.log:
        log_path = Path(args.log)
        logger = TraceLogger(log_path.open("w", encoding="utf-8"))

    if args.ptr_base not in (0x26, 0x28):
        raise SystemExit("--ptr-base must be 0x26 or 0x28")

    use_pid = args.max_steps is None
    if use_pid:
        write_pid()
    try:
        with StdioConsole() as console:
            cpu = CPU6502(memory=memory, logger=logger, io_profile=profile, console=console)
            cpu.pet_ptr_base = args.ptr_base
            cpu.pet_screen_capture = args.pet_screen_capture
            cpu.break_target = args.break_target
            cpu.iscntc_addr = args.iscntc
            previous_handler = signal.getsignal(signal.SIGINT)

            def _sigint_handler(_signum, _frame) -> None:
                if cpu.io_profile and cpu.io_profile.name == "pet":
                    cpu.pet_break_requested = True
                    return
                cpu.break_pending = True

            signal.signal(signal.SIGINT, _sigint_handler)
            cpu.reset(resolve_start_addr(memory, args.start, bin_start))
            try:
                cpu.run(max_instructions=args.max_steps)
            except EmulatorExit:
                return 0
            finally:
                signal.signal(signal.SIGINT, previous_handler)
    finally:
        if use_pid:
            clear_pid()
    if args.dump_mem:
        Path(args.dump_mem).write_bytes(memory.data)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
