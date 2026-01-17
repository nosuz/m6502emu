from m6502emu.cpu import CPU6502
from m6502emu.memory import Memory


def load_program(memory: Memory, start: int, data: bytes) -> None:
    for offset, value in enumerate(data):
        memory.write8(start + offset, value)


def run_program(data: bytes, start: int = 0x8000, steps: int | None = None, memory: Memory | None = None) -> CPU6502:
    mem = memory or Memory()
    load_program(mem, start, data)
    cpu = CPU6502(memory=mem)
    cpu.reset(start)
    cpu.run(max_instructions=steps)
    return cpu


def test_load_store() -> None:
    memory = Memory()
    program = bytes(
        [
            0xA9,
            0x11,  # LDA #$11
            0xA2,
            0x22,  # LDX #$22
            0xA0,
            0x33,  # LDY #$33
            0x8D,
            0x00,
            0x20,  # STA $2000
            0x8E,
            0x01,
            0x20,  # STX $2001
            0x8C,
            0x02,
            0x20,  # STY $2002
        ]
    )
    cpu = run_program(program, steps=6, memory=memory)
    assert memory.read8(0x2000) == 0x11
    assert memory.read8(0x2001) == 0x22
    assert memory.read8(0x2002) == 0x33
    assert cpu.a == 0x11
    assert cpu.x == 0x22
    assert cpu.y == 0x33


def test_transfer_and_stack_pointer() -> None:
    program = bytes(
        [
            0xA9,
            0x10,  # LDA #$10
            0xAA,  # TAX
            0xA8,  # TAY
            0xA2,
            0x20,  # LDX #$20
            0x8A,  # TXA
            0xA0,
            0x30,  # LDY #$30
            0x98,  # TYA
            0xA2,
            0xAA,  # LDX #$AA
            0x9A,  # TXS
            0xBA,  # TSX
        ]
    )
    cpu = run_program(program, steps=10)
    assert cpu.a == 0x30
    assert cpu.x == 0xAA
    assert cpu.y == 0x30
    assert cpu.sp == 0xAA


def test_inc_dec_and_index() -> None:
    memory = Memory()
    program = bytes(
        [
            0xA2,
            0x01,  # LDX #$01
            0xE8,  # INX
            0xCA,  # DEX
            0xA0,
            0x02,  # LDY #$02
            0xC8,  # INY
            0x88,  # DEY
            0xA9,
            0x00,  # LDA #$00
            0x8D,
            0x00,
            0x20,  # STA $2000
            0xEE,
            0x00,
            0x20,  # INC $2000
            0xCE,
            0x00,
            0x20,  # DEC $2000
        ]
    )
    cpu = run_program(program, steps=10, memory=memory)
    assert cpu.x == 0x01
    assert cpu.y == 0x02
    assert memory.read8(0x2000) == 0x00


def test_logical_ops() -> None:
    program = bytes(
        [
            0xA9,
            0xF0,  # LDA #$F0
            0x29,
            0x0F,  # AND #$0F -> 0x00
            0x09,
            0x0F,  # ORA #$0F -> 0x0F
            0x49,
            0xF0,  # EOR #$F0 -> 0xFF
        ]
    )
    cpu = run_program(program, steps=4)
    assert cpu.a == 0xFF


def test_compare_ops() -> None:
    cpu = run_program(bytes([0xA9, 0x10, 0xC9, 0x10]), steps=2)
    assert cpu.get_flag(cpu.Z_FLAG)
    assert cpu.get_flag(cpu.C_FLAG)

    cpu = run_program(bytes([0xA2, 0x0F, 0xE0, 0x10]), steps=2)
    assert not cpu.get_flag(cpu.C_FLAG)
    assert cpu.get_flag(cpu.N_FLAG)

    cpu = run_program(bytes([0xA0, 0x20, 0xC0, 0x10]), steps=2)
    assert cpu.get_flag(cpu.C_FLAG)
    assert not cpu.get_flag(cpu.Z_FLAG)


def test_bit() -> None:
    memory = Memory()
    memory.write8(0x2000, 0xC0)
    program = bytes([0xA9, 0x0F, 0x2C, 0x00, 0x20])  # LDA #$0F; BIT $2000
    cpu = run_program(program, steps=2, memory=memory)
    assert cpu.get_flag(cpu.Z_FLAG)
    assert cpu.get_flag(cpu.N_FLAG)
    assert cpu.get_flag(cpu.V_FLAG)


def test_adc_sbc_binary() -> None:
    program = bytes([0xA9, 0x10, 0x18, 0x69, 0x05, 0x38, 0xE9, 0x03])
    cpu = run_program(program, steps=5)
    assert cpu.a == 0x12


def test_adc_decimal() -> None:
    program = bytes([0xA9, 0x15, 0xF8, 0x69, 0x27, 0xD8])
    cpu = run_program(program, steps=4)
    assert cpu.a == 0x42


def test_shifts_and_rotates() -> None:
    memory = Memory()
    memory.write8(0x2000, 0x81)
    program = bytes(
        [
            0xA9,
            0x81,  # LDA #$81
            0x0A,  # ASL A -> 0x02, C=1
            0x4A,  # LSR A -> 0x01, C=0
            0x2A,  # ROL A -> 0x02
            0x6A,  # ROR A -> 0x01
            0x0E,
            0x00,
            0x20,  # ASL $2000
            0x4E,
            0x00,
            0x20,  # LSR $2000
            0x2E,
            0x00,
            0x20,  # ROL $2000
            0x6E,
            0x00,
            0x20,  # ROR $2000
        ]
    )
    cpu = run_program(program, steps=9, memory=memory)
    assert cpu.a == 0x01
    assert memory.read8(0x2000) == 0x01


def test_stack_ops() -> None:
    program = bytes(
        [
            0xA9,
            0x5A,  # LDA #$5A
            0x48,  # PHA
            0xA9,
            0x00,  # LDA #$00
            0x68,  # PLA
            0x38,  # SEC
            0xF8,  # SED
            0x08,  # PHP
            0x18,  # CLC
            0xD8,  # CLD
            0x28,  # PLP
        ]
    )
    cpu = run_program(program, steps=10)
    assert cpu.a == 0x5A
    assert cpu.get_flag(cpu.C_FLAG)
    assert cpu.get_flag(cpu.D_FLAG)


def test_jumps_and_subroutine() -> None:
    memory = Memory()
    memory.write8(0x3000, 0x06)
    memory.write8(0x3001, 0x80)
    program = bytes(
        [
            0x4C,
            0x06,
            0x80,  # JMP $8006
            0xA9,
            0x01,  # LDA #$01 (skipped)
            0x20,
            0x09,
            0x80,  # JSR $8009
            0xA9,
            0x02,  # LDA #$02
            0x6C,
            0x00,
            0x30,  # JMP ($3000) -> $8006
            0xA9,
            0x03,  # LDA #$03 (skipped)
            0x60,  # RTS
        ]
    )
    cpu = run_program(program, steps=6, memory=memory)
    assert cpu.a == 0x02


def test_brk_rti() -> None:
    memory = Memory()
    memory.write8(0xFFFE, 0x00)
    memory.write8(0xFFFF, 0x90)
    program = bytes([0x00, 0xEA])  # BRK; NOP
    handler = bytes([0xA9, 0x33, 0x40])  # LDA #$33; RTI
    load_program(memory, 0x8000, program)
    load_program(memory, 0x9000, handler)
    cpu = CPU6502(memory=memory)
    cpu.reset(0x8000)
    cpu.run(max_instructions=3)
    assert cpu.a == 0x33
    assert cpu.pc == 0x8002


def test_flag_instructions() -> None:
    program = bytes([0x38, 0x18, 0x78, 0x58, 0xF8, 0xD8, 0xB8])
    cpu = run_program(program, steps=7)
    assert not cpu.get_flag(cpu.C_FLAG)
    assert not cpu.get_flag(cpu.I_FLAG)
    assert not cpu.get_flag(cpu.D_FLAG)
    assert not cpu.get_flag(cpu.V_FLAG)


def build_branch_program(branch_opcode: int, pre: bytes) -> bytes:
    return pre + bytes(
        [
            branch_opcode,
            0x05,  # branch to LDA #$02
            0xA9,
            0x01,  # LDA #$01
            0x4C,
            0x09,
            0x80,  # JMP $8009
            0xA9,
            0x02,  # LDA #$02
            0xEA,  # NOP
        ]
    )


def test_branches() -> None:
    cases = [
        (0x10, bytes([0xA9, 0x00])),  # BPL
        (0x30, bytes([0xA9, 0x80])),  # BMI
        (0x50, bytes([0xB8])),  # BVC
        (0x70, bytes([0xA9, 0x00, 0x2C, 0x00, 0x20])),  # BVS via BIT
        (0x90, bytes([0x18])),  # BCC
        (0xB0, bytes([0x38])),  # BCS
        (0xD0, bytes([0xA9, 0x01])),  # BNE
        (0xF0, bytes([0xA9, 0x00])),  # BEQ
    ]
    memory = Memory()
    memory.write8(0x2000, 0x40)
    for opcode, pre in cases:
        cpu = run_program(build_branch_program(opcode, pre), steps=4, memory=memory)
        assert cpu.a == 0x02
