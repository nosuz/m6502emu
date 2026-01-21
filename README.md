# m6502emu

MOS 6502 CPU emulator with a CLI interface. It can load and run ROM binaries,
trace executed instructions, and provide simple console I/O hooks. The project
includes WozMon variants for Apple I and PET profiles.

日本語での説明は README_JA.md を参照してください。

## Features

- Load one or more ROM binaries at specified addresses.
- Start execution from an explicit address or the reset vector.
- Switch I/O profiles (PET, Apple II, Apple I).
- Instruction trace logging (PC + mnemonic) to a file.
- WozMon (Apple I / PET) ready to assemble and run.

## Requirements

- Python 3.10+
- pytest (for tests)
- cc65 toolchain (for assembling WozMon)

## Installation

Use the package entry point:

```bash
pip install -e .
```

Alternatively, run directly with Python:

```bash
PYTHONPATH=/workspaces python -m m6502emu --help
# or
./run_m6502emu.sh --help
```

## Usage

Run a ROM with an explicit start address:

```bash
./run_m6502emu.sh \
  --rom /path/to/rom.bin:0xC000 \
  --start 0xC000
```

Load multiple ROMs (later ones overwrite on overlap):

```bash
./run_m6502emu.sh \
  --rom /path/to/basic.bin:0xC000 \
  --rom /path/to/kernal.bin:0xE000 \
  --start 0xC000
```

Enable trace logging:

```bash
./run_m6502emu.sh \
  --rom /path/to/rom.bin:0xC000 \
  --start 0xC000 \
  --log trace.log
```

Stop a running emulator (sends SIGTERM to the stored PID):

```bash
./run_m6502emu.sh --kill
```

## WozMon

Build WozMon binaries:

```bash
cd /workspaces/6502/asm/wozmon
make wozmon-apple1.bin
make wozmon-pet.bin
```

Run Apple I WozMon:

```bash
./run_m6502emu.sh \
  --io apple1 \
  --rom /workspaces/6502/asm/wozmon/wozmon-apple1.bin:0xFF00 \
  --start 0xFF00
```

Run Apple II WozMon:

```bash
./run_m6502emu.sh \
  --io apple2 \
  --rom /workspaces/6502/asm/wozmon/wozmon-apple2.bin:0xFF00 \
  --start 0xFF00
```

Run PET WozMon:

```bash
./run_m6502emu.sh \
  --io pet \
  --rom /workspaces/6502/asm/wozmon/wozmon-pet.bin:0xFF00 \
  --start 0xFF00
```

## MSBASIC

Run Commodore BASIC 2 (PET profile) using the ROM from `msbasic/bin`:

```bash
./run_m6502emu.sh \
  --io pet \
  --rom /workspaces/msbasic/bin/cbmbasic2.bin:0xC000 \
  --start 0xE123
```


Run AppleSoft (Apple II profile) using the ROM from `msbasic/orig`:

```bash
./run_m6502emu.sh \
  --io apple2 \
  --rom /workspaces/msbasic/orig/applesoft.bin:0x0800 \
  --start 0x2755
```

When prompted with `MEMORY SIZE?`, just hit `Enter` key.

Note: Ctrl+C stops MSBASIC programs.

Mandelbrot sample (BASIC programs):

- PET: `mandelbrot/mandelbrot_pet.txt`
- Apple II: `mandelbrot/mandelbrot_apple2.txt`
- Note: AppleSoft BASIC may reject REM lines in some setups; remove them if you see `?SYNTAX ERR`.

```bash
./run_m6502emu.sh \
  --io pet \
  --rom /workspaces/msbasic/bin/cbmbasic2.bin:0xC000 \
  --start 0xE123
### COMMODORE BASIC ###
 31743 BYTES FREE
READY.
LOAD
# asked filename
LOAD filename? mandelbrot/mandelbrot_pet.bas
READY.
```

```bash
./run_m6502emu.sh \
  --io apple2 \
  --rom /workspaces/msbasic/orig/applesoft.bin:0x0800 \
  --start 0x2755

MEMORY SIZE? # just Enter
 38399 BYTES FREE
LOAD
# asked filename
LOAD filename? mandelbrot/mandelbrot_apple2.bas
LIST
```

## C lang

Mandelbrot sample (cc65, PET/Apple II):

```bash
make -C mandelbrot mandelbrot
./run_m6502emu.sh --io pet mandelbrot/mandelbrot_pet.app
./run_m6502emu.sh --io apple2 mandelbrot/mandelbrot_apple2.app
```

## Tests

```bash
PYTHONPATH=/workspaces pytest -q
```

## Dev Container

This repository includes Dev Container settings. When you open it in VS Code, you will be prompted to build and open a Dev Container for running the emulator.

You can also set `TARGET=dev` in `.devcontainer/.env` to build a Dev Container that includes `Codex`.
