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
```

## Usage

Run a ROM with an explicit start address:

```bash
PYTHONPATH=/workspaces python -m m6502emu \
  --rom /path/to/rom.bin:0xC000 \
  --start 0xC000
```

Load multiple ROMs (later ones overwrite on overlap):

```bash
PYTHONPATH=/workspaces python -m m6502emu \
  --rom /path/to/basic.bin:0xC000 \
  --rom /path/to/kernal.bin:0xE000 \
  --start 0xC000
```

Enable trace logging:

```bash
PYTHONPATH=/workspaces python -m m6502emu \
  --rom /path/to/rom.bin:0xC000 \
  --start 0xC000 \
  --log trace.log
```

Stop a running emulator (sends SIGTERM to the stored PID):

```bash
PYTHONPATH=/workspaces python -m m6502emu --kill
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
PYTHONPATH=/workspaces python -m m6502emu \
  --io apple1 \
  --rom /workspaces/6502/asm/wozmon/wozmon-apple1.bin:0xFF00 \
  --start 0xFF00
```

Run PET WozMon:

```bash
PYTHONPATH=/workspaces python -m m6502emu \
  --io pet \
  --rom /workspaces/6502/asm/wozmon/wozmon-pet.bin:0xFF00 \
  --start 0xFF00
```

## Tests

```bash
PYTHONPATH=/workspaces pytest -q
```

## Devcontainer (runtime)

Build and run the runtime container:

```bash
cd /workspaces/.devcontainer
docker compose build runtime
docker compose run --rm runtime
```

In the container, run the emulator from `/workspaces`:

```bash
PYTHONPATH=/workspaces python -m m6502emu --help
```
