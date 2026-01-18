import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest


WOZMON_DIR = Path("/workspaces/6502/asm/wozmon")
VARIANTS = [
    ("apple1", "wozmon-apple1.bin"),
    ("apple2", "wozmon-apple2.bin"),
    ("pet", "wozmon-pet.bin"),
]


def ensure_wozmon_bin(bin_name: str) -> Path:
    bin_path = WOZMON_DIR / bin_name
    if bin_path.exists():
        return bin_path
    if not WOZMON_DIR.exists():
        pytest.skip("wozmon source directory not found")
    make = shutil.which("make")
    if not make:
        pytest.skip("make not available to build wozmon-emu.bin")
    subprocess.run(
        [make, bin_name],
        cwd=WOZMON_DIR,
        check=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    return bin_path


def run_wozmon(bin_path: Path, io_profile: str, input_bytes: bytes, max_steps: int = 20000) -> str:
    env = os.environ.copy()
    env["PYTHONPATH"] = "/workspaces"
    args = [
        sys.executable,
        "-m",
        "m6502emu",
        "--io",
        io_profile,
        "--rom",
        f"{bin_path}:0xFF00",
        "--start",
        "0xFF00",
        "--max-steps",
        str(max_steps),
    ]
    proc = subprocess.run(
        args,
        input=input_bytes,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        env=env,
        timeout=5,
        check=True,
    )
    output = proc.stdout.decode("latin-1")
    return output.replace("\x00", "")


@pytest.mark.parametrize("io_profile,bin_name", VARIANTS)
def test_wozmon_write_read_block(io_profile: str, bin_name: str) -> None:
    bin_path = ensure_wozmon_bin(bin_name)
    output = run_wozmon(bin_path, io_profile, b"\r2000: DE AD BE EF\r2000.2003\r")
    assert "2000: DE AD BE EF" in output


@pytest.mark.parametrize("io_profile,bin_name", VARIANTS)
def test_wozmon_run_prints_a(io_profile: str, bin_name: str) -> None:
    bin_path = ensure_wozmon_bin(bin_name)
    if io_profile == "pet":
        program = b"\r3000: A9 41 20 D2 FF 60\r3000\rR\r"
    elif io_profile == "apple2":
        program = b"\r3000: A9 41 20 ED FD 60\r3000\rR\r"
    else:
        program = b"\r3000: A9 41 20 04 F0 60\r3000\rR\r"
    output = run_wozmon(bin_path, io_profile, program)
    assert "A" in output


@pytest.mark.parametrize("io_profile,bin_name", VARIANTS)
def test_wozmon_input_echo(io_profile: str, bin_name: str) -> None:
    bin_path = ensure_wozmon_bin(bin_name)
    if io_profile == "pet":
        program = b"\r3000: 20 CF FF 20 D2 FF 60\r3000\rR\rX\r"
    elif io_profile == "apple2":
        program = b"\r3000: 20 0C FD 20 ED FD 60\r3000\rR\rX\r"
    else:
        program = b"\r3000: 20 01 F0 20 04 F0 60\r3000\rR\rX\r"
    output = run_wozmon(bin_path, io_profile, program)
    assert "X" in output
