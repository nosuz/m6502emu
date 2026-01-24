from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Dict, Optional, Tuple

from .devices import ConsoleIO
from .io_profiles import IOProfile
from .logging import TraceLogger
from .memory import Memory


FlagMask = int
OpcodeHandler = Callable[[str], None]


@dataclass
class CPU6502:
    memory: Memory
    logger: Optional[TraceLogger] = None
    io_profile: Optional[IOProfile] = None
    console: Optional[ConsoleIO] = None
    pet_line_buffer: list[int] = field(default_factory=list)
    apple2_line_buffer: list[int] = field(default_factory=list)
    apple2_ctrl_c_pending: bool = False
    apple2_tape_filename: str | None = None
    apple2_tape_offset: int = 0
    apple2_tape_buffer: bytes | None = None
    apple2_save_pending: bool = False
    apple2_save_size: int = 0
    apple2_prompt_newline: bool = False
    apple2_last_filename: str | None = None
    apple2_last_op: str | None = None
    apple2_pending_verify: bool = False
    pet_last_filename: str | None = None
    pet_load_prompt_step: int | None = None
    pet_prompt_newline: bool = False
    pet_screen_base: int = 0x8000
    pet_screen_size: int = 1000
    pet_screen_capture: bool = False
    pet_screen_capture_started: bool = False
    pet_break_requested: bool = False
    total_steps: int = 0
    break_pending: bool = False
    break_target: int | None = None
    iscntc_addr: int | None = None
    start_addr: int = 0x0000

    a: int = 0x00
    x: int = 0x00
    y: int = 0x00
    sp: int = 0xFD
    pc: int = 0x0000
    last_pc: int = 0x0000
    p: int = 0x24
    halted: bool = False

    C_FLAG: FlagMask = 0x01
    Z_FLAG: FlagMask = 0x02
    I_FLAG: FlagMask = 0x04
    D_FLAG: FlagMask = 0x08
    B_FLAG: FlagMask = 0x10
    U_FLAG: FlagMask = 0x20
    V_FLAG: FlagMask = 0x40
    N_FLAG: FlagMask = 0x80

    def __post_init__(self) -> None:
        self.memory.read_override = self._read_override
        self.memory.write_hook = self._write_hook

    def reset(self, start_addr: int) -> None:
        self.start_addr = start_addr & 0xFFFF
        self.pc = self.start_addr
        self.sp = 0xFD
        self.p = 0x24
        self.halted = False
        self.apple2_ctrl_c_pending = False

    def run(self, max_instructions: int | None = None) -> None:
        executed = 0
        while not self.halted:
            self.step()
            executed += 1
            if max_instructions is not None and executed >= max_instructions:
                break

    def step(self) -> None:
        # Light ctrl-c polling to support BREAK in tight loops.
        self._poll_ctrl_c()
        pc_before = self.pc
        self.last_pc = pc_before
        self.total_steps += 1
        if self.io_profile and self.io_profile.name == "pet":
            if pc_before == 0xFFD8:
                self._pet_save()
                return
            if pc_before == 0xFFD5:
                self._pet_load()
                return
            if pc_before == 0xFFDB:
                self._pet_verify()
                return
        opcode = self.fetch8()
        if opcode not in OPCODES:
            raise NotImplementedError(f"opcode 0x{opcode:02X} not implemented")
        mnemonic, mode, handler = OPCODES[opcode]
        if self.logger:
            self.logger.log(pc_before, mnemonic)
        handler(self, mode)
        if self.break_pending:
            self.break_pending = False
            self._break_to_ready()

    def _poll_ctrl_c(self) -> None:
        if not (self.io_profile and self.console):
            return
        if self.io_profile.name == "pet":
            return
        value = self.console.read_char_nonblocking()
        if value is None:
            return
        if value == 0x03:
            if self.io_profile.name == "apple2":
                self.apple2_ctrl_c_pending = True
                return
            self.break_pending = True
            return
        self.console.push_back(value)

    def _break_to_ready(self) -> None:
        target = None
        if self.break_target is not None:
            target = self.break_target & 0xFFFF
        else:
            lo = self.memory.read8(0x0001)
            hi = self.memory.read8(0x0002)
            target = (hi << 8) | lo
        if target:
            self.sp = 0xFF
            self.pc = target & 0xFFFF

    def _write_hook(self, addr: int, value: int) -> None:
        if not (self.io_profile and self.io_profile.name == "pet" and self.console):
            return
        if not (self.pet_screen_base <= addr < self.pet_screen_base + self.pet_screen_size):
            return
        if not self.pet_screen_capture:
            return
        # Log PET screen writes (screen codes).
        char = ""
        if 1 <= value <= 26:
            char = chr(ord("A") + value - 1)
        elif 32 <= value <= 126:
            char = chr(value)
        suffix = f" '{char}'" if char else ""
        if not self.pet_screen_capture_started:
            self.console.write_char(0x0D, translate_cr=True)
            self.pet_screen_capture_started = True
        msg = f"[PET SCREEN ${addr:04X}] ${value:02X}{suffix}"
        for ch in msg:
            self.console.write_char(ord(ch), translate_cr=False)
        self.console.write_char(0x0D, translate_cr=True)

    def fetch8(self) -> int:
        value = self.memory.read8(self.pc)
        self.pc = (self.pc + 1) & 0xFFFF
        return value

    def fetch16(self) -> int:
        lo = self.fetch8()
        hi = self.fetch8()
        return lo | (hi << 8)

    def read16(self, addr: int) -> int:
        lo = self.memory.read8(addr)
        hi = self.memory.read8((addr + 1) & 0xFFFF)
        return lo | (hi << 8)

    def read16_zp(self, addr: int) -> int:
        lo = self.memory.read8(addr & 0xFF)
        hi = self.memory.read8((addr + 1) & 0xFF)
        return lo | (hi << 8)

    def push8(self, value: int) -> None:
        self.memory.write8(0x0100 | self.sp, value)
        self.sp = (self.sp - 1) & 0xFF

    def pull8(self) -> int:
        self.sp = (self.sp + 1) & 0xFF
        return self.memory.read8(0x0100 | self.sp)

    def set_flag(self, flag: FlagMask, condition: bool) -> None:
        if condition:
            self.p |= flag
        else:
            self.p &= ~flag
        self.p |= self.U_FLAG

    def get_flag(self, flag: FlagMask) -> bool:
        return (self.p & flag) != 0

    def update_zn(self, value: int) -> None:
        self.set_flag(self.Z_FLAG, (value & 0xFF) == 0)
        self.set_flag(self.N_FLAG, (value & 0x80) != 0)

    def addr(self, mode: str) -> Tuple[Optional[int], Optional[int]]:
        if mode == "imm":
            return None, self.fetch8()
        if mode == "zp":
            addr = self.fetch8()
            return addr, self.memory.read8(addr)
        if mode == "zpx":
            addr = (self.fetch8() + self.x) & 0xFF
            return addr, self.memory.read8(addr)
        if mode == "zpy":
            addr = (self.fetch8() + self.y) & 0xFF
            return addr, self.memory.read8(addr)
        if mode == "abs":
            addr = self.fetch16()
            return addr, self.memory.read8(addr)
        if mode == "absx":
            addr = (self.fetch16() + self.x) & 0xFFFF
            return addr, self.memory.read8(addr)
        if mode == "absy":
            addr = (self.fetch16() + self.y) & 0xFFFF
            return addr, self.memory.read8(addr)
        if mode == "ind":
            addr = self.read16(self.fetch16())
            return addr, self.memory.read8(addr)
        if mode == "indx":
            zp = (self.fetch8() + self.x) & 0xFF
            addr = self.read16_zp(zp)
            return addr, self.memory.read8(addr)
        if mode == "indy":
            zp = self.fetch8()
            addr = (self.read16_zp(zp) + self.y) & 0xFFFF
            return addr, self.memory.read8(addr)
        if mode == "rel":
            offset = self.fetch8()
            if offset & 0x80:
                offset -= 0x100
            target = (self.pc + offset) & 0xFFFF
            return target, None
        if mode in ("impl", "acc"):
            return None, None
        raise ValueError(f"unknown addressing mode: {mode}")

    def op_brk(self, _mode: str) -> None:
        print(f"BRK at ${self.last_pc:04X}", end="\r\n")
        self.halted = True

    def op_rti(self, _mode: str) -> None:
        self.p = self.pull8()
        self.p |= self.U_FLAG
        lo = self.pull8()
        hi = self.pull8()
        self.pc = (hi << 8) | lo

    def op_rts(self, _mode: str) -> None:
        lo = self.pull8()
        hi = self.pull8()
        self.pc = ((hi << 8) | lo) + 1
        self.pc &= 0xFFFF

    def op_jsr(self, mode: str) -> None:
        addr, _ = self.addr(mode)
        if addr is None:
            raise ValueError("JSR requires address")
        return_addr = (self.pc - 1) & 0xFFFF
        self.push8((return_addr >> 8) & 0xFF)
        self.push8(return_addr & 0xFF)
        if (
            self.io_profile
            and self.io_profile.name == "apple2"
            and self.iscntc_addr is not None
            and addr == (self.iscntc_addr & 0xFFFF)
        ):
            value = None
            if self.console:
                value = self.console.read_char_nonblocking()
            if value == 0x03 or self.apple2_ctrl_c_pending:
                self.apple2_ctrl_c_pending = False
                if self.break_target is not None:
                    # Drop ISCNTC return address so STOP pops NEWSTT's return.
                    self.sp = (self.sp + 2) & 0xFF
                    self.a = 0x00
                    self.update_zn(self.a)
                    self.set_flag(self.C_FLAG, True)
                    self.pc = self.break_target & 0xFFFF
                    return
            if value is not None and self.console:
                self.console.push_back(value)
            self.a = 0x00
            self.update_zn(self.a)
            self.set_flag(self.C_FLAG, False)
            self.op_rts("impl")
            return
        if self.io_profile and self.console:
            if self.io_profile.name == "pet":
                if self._handle_pet_kernal(addr):
                    return
                if addr == self.io_profile.chrin_addr and self.pet_prompt_newline:
                    if self.console:
                        self.console.write_char(0x0D)
                    self.pet_prompt_newline = False
            if self.io_profile.name == "apple2":
                if self._handle_apple2_kernal(addr):
                    return
            if addr == self.io_profile.chrin_addr:
                self.a = self.console.read_char() & 0xFF
                self.update_zn(self.a)
                self.op_rts("impl")
                return
            if addr == self.io_profile.chrout_addr:
                if self.io_profile.name == "pet":
                    if (self.a & 0x7F) == 0x0A:
                        self.op_rts("impl")
                        return
                    self.console.write_char(self.a, translate_cr=True)
                else:
                    if (self.a & 0x7F) == 0x0A:
                        self.op_rts("impl")
                        return
                    self.console.write_char(self.a, translate_cr=True)
                self.op_rts("impl")
                return
        self.pc = addr

    def _handle_pet_kernal(self, addr: int) -> bool:
        if addr == 0xFFCF:  # CHRIN
            if not self.pet_line_buffer:
                while True:
                    value = self.console.read_char() & 0xFF
                    if value == 0x00:
                        self.pet_line_buffer.append(0x0D)
                        break
                    if value in (0x08, 0x7F):
                        if self.pet_line_buffer:
                            self.pet_line_buffer.pop()
                            for ch in (0x08, 0x20, 0x08):
                                self.console.write_char(ch)
                        continue
                    self.pet_line_buffer.append(value)
                    if value == 0x0D:
                        break
                    self.console.write_char(value)
            self.a = self.pet_line_buffer.pop(0) & 0xFF
            self.update_zn(self.a)
            self.set_flag(self.C_FLAG, False)
            self.op_rts("impl")
            return True
        if addr == 0xFFE4:  # GETIN
            value = self.console.read_char_nonblocking()
            self.a = 0x00 if value is None else (value & 0xFF)
            self.update_zn(self.a)
            self.set_flag(self.C_FLAG, False)
            self.op_rts("impl")
            return True
        if addr in (0xFFE1, 0xFFF1):  # ISCNTC
            value = self.console.read_char_nonblocking()
            if value == 0x03 or self.pet_break_requested:
                self.pet_break_requested = False
                if self.break_target is not None:
                    # Drop ISCNTC return address so STOP pops NEWSTT's return.
                    self.sp = (self.sp + 2) & 0xFF
                    self.a = 0x00
                    self.update_zn(self.a)
                    self.set_flag(self.C_FLAG, True)
                    self.pc = self.break_target & 0xFFFF
                    return True
                self.op_rts("impl")
                return True
            if value is not None:
                self.console.push_back(value)
            self.a = 0x00
            self.update_zn(self.a)
            self.set_flag(self.C_FLAG, False)
            self.op_rts("impl")
            return True
        if addr in (0xFFC0, 0xFFC3, 0xFFC6, 0xFFC9, 0xFFCC, 0xFFE7):  # OPEN/CLOSE/CHKIN/CHKOUT/CLRCH/CLALL
            self.a = 0x00
            self.set_flag(self.C_FLAG, False)
            self.op_rts("impl")
            return True
        if addr == 0xFFD8:  # SAVE
            self._pet_save()
            return True
        if addr == 0xFFD5:  # LOAD
            self._pet_load()
            return True
        if addr == 0xFFDB:  # VERIFY
            self._pet_verify()
            return True
        if addr == 0xFFDE:  # SYS
            self.op_rts("impl")
            return True
        return False

    def _handle_apple2_kernal(self, addr: int) -> bool:
        if addr == 0xFD0C:  # RDKEY
            if self.apple2_ctrl_c_pending:
                self.apple2_ctrl_c_pending = False
                self.a = 0x03
                self.update_zn(self.a)
                self.set_flag(self.C_FLAG, False)
                self.op_rts("impl")
                return True
            if not self.apple2_line_buffer:
                while True:
                    value = self.console.read_char() & 0xFF
                    if 0x61 <= value <= 0x7A:
                        value -= 0x20
                    if value == 0x00:
                        self.apple2_line_buffer.append(0x0D)
                        break
                    if value in (0x08, 0x7F):
                        if self.apple2_line_buffer:
                            self.apple2_line_buffer.pop()
                        for ch in (0x08, 0x20, 0x08):
                            self.console.write_char(ch, translate_cr=False)
                        continue
                    self.apple2_line_buffer.append(value)
                    if value == 0x0D:
                        break
                    self.console.write_char(value, translate_cr=False)
            self.a = self.apple2_line_buffer.pop(0) & 0xFF
            self.update_zn(self.a)
            self.set_flag(self.C_FLAG, False)
            self.op_rts("impl")
            return True
        if addr in (0xFD67, 0xFD6A):  # LINE INPUT (Apple II monitor)
            # Fill $0200.. with high-bit chars and return count in X (no CR stored).
            if self.apple2_prompt_newline and self.console:
                self.apple2_prompt_newline = False
                self.console.write_char(0x0D)
            x = 0
            captured: list[int] = []
            while True:
                value = self.console.read_char() & 0xFF
                if 0x61 <= value <= 0x7A:
                    value -= 0x20
                if value in (0x00, 0x0A):
                    value = 0x0D
                if value == 0x03:
                    self.apple2_ctrl_c_pending = True
                    break
                if value in (0x08, 0x7F):
                    if x > 0:
                        x -= 1
                        if captured:
                            captured.pop()
                        for ch in (0x08, 0x20, 0x08):
                            self.console.write_char(ch, translate_cr=False)
                    continue
                if value == 0x0D:
                    self.console.write_char(0x0D, translate_cr=True)
                    break
                self.memory.write8(0x0200 + x, value | 0x80)
                captured.append(value | 0x80)
                x = (x + 1) & 0xFF
                if x == 0x00:
                    break
                self.console.write_char(value, translate_cr=False)
            # Place a null terminator at the actual line length.
            self.memory.write8(0x0200 + x, 0x00)
            self.x = x
            self.update_zn(self.x)
            self.set_flag(self.C_FLAG, False)
            self.op_rts("impl")
            return True
        if addr in (0xFB2F, 0xFB40):  # Apple II monitor output variants
            if (self.a & 0x7F) != 0x0A:
                self.console.write_char(self.a, translate_cr=True)
            self.op_rts("impl")
            return True
        if addr in (0xF689, 0xF800, 0xF819, 0xF828, 0xF864):
            self.op_rts("impl")
            return True
        if addr == 0xFECD:  # Apple II SAVE stub
            self._apple2_save()
            return True
        if addr == 0xFEFD:  # Apple II LOAD stub
            self._apple2_load()
            return True
        return False

    def _apple2_read_range(self) -> tuple[int, int]:
        start = self.memory.read8(0x003C) | (self.memory.read8(0x003D) << 8)
        end = self.memory.read8(0x003E) | (self.memory.read8(0x003F) << 8)
        return start & 0xFFFF, end & 0xFFFF

    def _apple2_is_pointer_setup(self) -> bool:
        lo1 = self.memory.read8(0x003C)
        hi1 = self.memory.read8(0x003D)
        lo2 = self.memory.read8(0x003E)
        hi2 = self.memory.read8(0x003F)
        return hi1 == 0x00 and hi2 == 0x00 and lo1 == 0x6C and lo2 == 0x6E

    def _apple2_kernal_success(self, do_rts: bool = True) -> None:
        self.a = 0x00
        self.set_flag(self.C_FLAG, False)
        if do_rts:
            self.op_rts("impl")

    def _apple2_kernal_error(self, do_rts: bool = True) -> None:
        self.a = 0x00
        self.set_flag(self.C_FLAG, True)
        if do_rts:
            self.op_rts("impl")

    def _prompt_filename(self, prompt: str) -> str:
        if not self.console:
            return ""
        while True:
            for ch in prompt:
                self.console.write_char(ord(ch))
            name_bytes: list[int] = []
            while True:
                value = self.console.read_char_raw() & 0xFF
                if value == 0x0D:
                    self.console.write_char(0x0D)
                    break
                if value in (0x08, 0x7F):
                    if name_bytes:
                        name_bytes.pop()
                        for ch in (0x08, 0x20, 0x08):
                            self.console.write_char(ch, translate_cr=False)
                    continue
                name_bytes.append(value)
                self.console.write_char(value)
            name = bytes(name_bytes).decode("latin-1").strip()
            if name.startswith('"') and name.endswith('"') and len(name) >= 2:
                name = name[1:-1].strip()
            if name:
                return name

    def _apple2_save(self, do_rts: bool = True) -> None:
        start, end = self._apple2_read_range()
        if end < start:
            self._apple2_kernal_error(do_rts)
            return
        length = (end - start + 1) & 0xFFFF
        if not self.apple2_tape_filename:
            self.apple2_tape_filename = self._prompt_filename("SAVE filename? ")
            self.apple2_tape_offset = 0
            self.apple2_last_filename = self.apple2_tape_filename
        if not self.apple2_tape_filename:
            self._apple2_kernal_error(do_rts)
            return
        if length <= 3:
            lo = self.memory.read8(start)
            hi = self.memory.read8((start + 1) & 0xFFFF)
            self.apple2_save_size = (hi << 8) | lo
            self.apple2_save_pending = True
            self._apple2_kernal_success(do_rts)
            return
        try:
            data = bytes(self.memory.data[start : end + 1])
            mode = "wb" if self.apple2_tape_offset == 0 else "ab"
            with Path(self.apple2_tape_filename).open(mode) as handle:
                handle.write(data)
            self.apple2_tape_offset += len(data)
            self._apple2_kernal_success(do_rts)
        except OSError:
            self._apple2_kernal_error(do_rts)
        self.apple2_tape_filename = None
        self.apple2_tape_offset = 0
        self.apple2_save_pending = False
        self.apple2_save_size = 0
        self.apple2_last_op = "save"
        self.apple2_pending_verify = True

    def _apple2_load(self, do_rts: bool = True) -> None:
        start, end = self._apple2_read_range()
        length = (end - start + 1) & 0xFFFF
        if self.apple2_tape_buffer is None:
            if self.apple2_pending_verify and self.apple2_last_filename:
                self.apple2_tape_filename = self.apple2_last_filename
                self.apple2_pending_verify = False
            if not self.apple2_tape_filename:
                self.apple2_tape_filename = self._prompt_filename("LOAD filename? ")
                self.apple2_last_filename = self.apple2_tape_filename
            if not self.apple2_tape_filename:
                self._apple2_kernal_error(do_rts)
                return
            try:
                raw = Path(self.apple2_tape_filename).read_bytes()
            except OSError:
                self._apple2_kernal_error(do_rts)
                return
            header_skip = 0
            if len(raw) >= 7:
                line_no = raw[5] | (raw[6] << 8)
                link = raw[3] | (raw[4] << 8)
                if 0 < line_no <= 10000 and 0x0200 <= link <= 0xCFFF:
                    header_skip = 3
            self.apple2_tape_buffer = raw[header_skip:]
            self.apple2_tape_offset = 0
        if length == 0:
            self._apple2_kernal_error(do_rts)
            return
        if length <= 3:
            size = len(self.apple2_tape_buffer) & 0xFFFF
            self.memory.write8(start, size & 0xFF)
            self.memory.write8((start + 1) & 0xFFFF, (size >> 8) & 0xFF)
            if length > 2:
                self.memory.write8((start + 2) & 0xFFFF, 0x00)
            self._apple2_kernal_success(do_rts)
            return
        chunk = self.apple2_tape_buffer[
            self.apple2_tape_offset : self.apple2_tape_offset + length
        ]
        if not chunk:
            self._apple2_kernal_error(do_rts)
            return
        for offset, value in enumerate(chunk):
            self.memory.write8(start + offset, value)
        end = (start + len(chunk) - 1) & 0xFFFF
        self.memory.write8(0x003E, end & 0xFF)
        self.memory.write8(0x003F, (end >> 8) & 0xFF)
        self.apple2_tape_offset += len(chunk)
        self._apple2_kernal_success(do_rts)
        self.apple2_prompt_newline = True
        self.apple2_tape_buffer = None
        self.apple2_tape_filename = None
        self.apple2_tape_offset = 0
        self.apple2_last_op = "load"

    def _pet_read_ptrs(self) -> tuple[int, int]:
        base = self._pet_choose_ptr_base()
        txttab = self.memory.read8(base) | (self.memory.read8(base + 1) << 8)
        vartab = self.memory.read8(base + 2) | (self.memory.read8(base + 3) << 8)
        return txttab & 0xFFFF, vartab & 0xFFFF

    def _pet_write_ptrs(self, txttab: int, vartab: int, strend: int) -> None:
        base = self._pet_choose_ptr_base()
        self.memory.write8(base, txttab & 0xFF)
        self.memory.write8(base + 1, (txttab >> 8) & 0xFF)
        self.memory.write8(base + 2, vartab & 0xFF)
        self.memory.write8(base + 3, (vartab >> 8) & 0xFF)
        # Clear array and string pointers to the end of program storage.
        self.memory.write8(base + 4, vartab & 0xFF)
        self.memory.write8(base + 5, (vartab >> 8) & 0xFF)
        self.memory.write8(base + 6, strend & 0xFF)
        self.memory.write8(base + 7, (strend >> 8) & 0xFF)
        self.memory.write8(base + 8, strend & 0xFF)
        self.memory.write8(base + 9, (strend >> 8) & 0xFF)

    def _pet_choose_ptr_base(self) -> int:
        if hasattr(self, "pet_ptr_base") and self.pet_ptr_base is not None:
            return self.pet_ptr_base

        def read16(addr: int) -> int:
            return self.memory.read8(addr) | (self.memory.read8(addr + 1) << 8)

        def score_base(base: int) -> int:
            txttab = read16(base)
            vartab = read16(base + 2)
            score = 0
            if 0x0400 <= txttab < 0xC000:
                score += 2
            if 0x0400 <= vartab < 0xC000 and vartab >= txttab:
                score += 1
            link = self.memory.read8(txttab) | (self.memory.read8(txttab + 1) << 8)
            if link == 0 or (0x0400 <= link < 0xC000 and link >= txttab):
                score += 2
            line = self.memory.read8(txttab + 2) | (self.memory.read8(txttab + 3) << 8)
            if line <= 63999:
                score += 1
            return score

        score_26 = score_base(0x0026)
        score_28 = score_base(0x0028)
        # Default to the more common $0028 layout when ambiguous.
        self.pet_ptr_base = 0x0028 if score_28 >= score_26 else 0x0026
        return self.pet_ptr_base

    def _pet_kernal_success(self) -> None:
        self.a = 0x00
        self.set_flag(self.C_FLAG, False)
        self.op_rts("impl")

    def _pet_kernal_error(self, message: str | None = None) -> None:
        if message and self.console:
            for ch in message:
                self.console.write_char(ord(ch))
            self.console.write_char(0x0D)
        self.a = 0x00
        self.set_flag(self.C_FLAG, True)
        self.op_rts("impl")

    def _pet_save(self) -> None:
        txttab, vartab = self._pet_read_ptrs()
        if vartab <= txttab:
            self._pet_kernal_error()
            return
        filename = self._prompt_filename("SAVE filename? ")
        if not filename:
            self._pet_kernal_error()
            return
        try:
            data = bytes(self.memory.data[txttab:vartab])
            header = bytes([txttab & 0xFF, (txttab >> 8) & 0xFF])
            Path(filename).write_bytes(header + data)
            self.pet_last_filename = filename
            self._pet_kernal_success()
        except OSError:
            self._pet_kernal_error()

    def _pet_load(self) -> None:
        filename = None
        if self.pet_load_prompt_step is not None and self.pet_last_filename:
            if self.total_steps - self.pet_load_prompt_step <= 2000:
                filename = self.pet_last_filename
            self.pet_load_prompt_step = None
        if filename is None:
            filename = self._prompt_filename("LOAD filename? ")
            if filename:
                self.pet_last_filename = filename
                self.pet_load_prompt_step = self.total_steps
        if not filename:
            self._pet_kernal_error()
            return
        try:
            data = Path(filename).read_bytes()
            if len(data) < 2:
                self._pet_kernal_error()
                return
            load_addr = data[0] | (data[1] << 8)
            payload = data[2:]
            for offset, value in enumerate(payload):
                self.memory.write8(load_addr + offset, value)
            end = (load_addr + len(payload)) & 0xFFFF
            self._pet_write_ptrs(load_addr, end, end)
            self.pet_last_filename = filename
            self._pet_kernal_success()
            self.pet_prompt_newline = True
        except OSError:
            self._pet_kernal_error()

    def _pet_verify(self) -> None:
        filename = self._prompt_filename("VERIFY filename? ")
        if not filename:
            self._pet_kernal_error()
            return
        try:
            data = Path(filename).read_bytes()
            if len(data) < 2:
                self._pet_kernal_error("?VERIFY ERROR")
                return
            load_addr = data[0] | (data[1] << 8)
            payload = data[2:]
            txttab, vartab = self._pet_read_ptrs()
            expected_len = (vartab - txttab) & 0xFFFF
            if load_addr != txttab or len(payload) != expected_len:
                self._pet_kernal_error("?VERIFY ERROR")
                return
            for offset, value in enumerate(payload):
                if self.memory.read8(load_addr + offset) != value:
                    self._pet_kernal_error("?VERIFY ERROR")
                    return
            self._pet_kernal_success()
        except OSError:
            self._pet_kernal_error("?VERIFY ERROR")

    def _read_override(self, addr: int) -> int | None:
        if self.io_profile and self.io_profile.name == "apple2" and self.console:
            if addr == 0xC000:
                if self.apple2_ctrl_c_pending:
                    return 0x83
                value = self.console.read_char_nonblocking()
                if value is None:
                    return 0x00
                if value == 0x03:
                    self.apple2_ctrl_c_pending = True
                    return 0x83
                self.console.push_back(value)
                return 0x00
        return None

    def op_jmp(self, mode: str) -> None:
        addr, _ = self.addr(mode)
        if addr is None:
            raise ValueError("JMP requires address")
        if self.io_profile and self.io_profile.name == "pet":
            if addr == 0xFFD8:  # SAVE
                self._pet_save()
                return
            if addr == 0xFFD5:  # LOAD
                self._pet_load()
                return
            if addr == 0xFFDB:  # VERIFY
                self._pet_verify()
                return
        if self.io_profile and self.io_profile.name == "apple2":
            if addr == 0xFECD:  # Apple II SAVE stub
                self._apple2_save(do_rts=False)
                return
            if addr == 0xFEFD:  # Apple II LOAD stub
                self._apple2_load(do_rts=False)
                return
        self.pc = addr

    def op_nop(self, _mode: str) -> None:
        return

    def op_lda(self, mode: str) -> None:
        _, value = self.addr(mode)
        if value is None:
            raise ValueError("LDA requires value")
        self.a = value & 0xFF
        self.update_zn(self.a)

    def op_ldx(self, mode: str) -> None:
        _, value = self.addr(mode)
        if value is None:
            raise ValueError("LDX requires value")
        self.x = value & 0xFF
        self.update_zn(self.x)

    def op_ldy(self, mode: str) -> None:
        _, value = self.addr(mode)
        if value is None:
            raise ValueError("LDY requires value")
        self.y = value & 0xFF
        self.update_zn(self.y)

    def op_sta(self, mode: str) -> None:
        addr, _ = self.addr(mode)
        if addr is None:
            raise ValueError("STA requires address")
        self.memory.write8(addr, self.a)

    def op_stx(self, mode: str) -> None:
        addr, _ = self.addr(mode)
        if addr is None:
            raise ValueError("STX requires address")
        self.memory.write8(addr, self.x)

    def op_sty(self, mode: str) -> None:
        addr, _ = self.addr(mode)
        if addr is None:
            raise ValueError("STY requires address")
        self.memory.write8(addr, self.y)

    def op_tax(self, _mode: str) -> None:
        self.x = self.a
        self.update_zn(self.x)

    def op_tay(self, _mode: str) -> None:
        self.y = self.a
        self.update_zn(self.y)

    def op_txa(self, _mode: str) -> None:
        self.a = self.x
        self.update_zn(self.a)

    def op_tya(self, _mode: str) -> None:
        self.a = self.y
        self.update_zn(self.a)

    def op_tsx(self, _mode: str) -> None:
        self.x = self.sp
        self.update_zn(self.x)

    def op_txs(self, _mode: str) -> None:
        self.sp = self.x

    def op_inx(self, _mode: str) -> None:
        self.x = (self.x + 1) & 0xFF
        self.update_zn(self.x)

    def op_iny(self, _mode: str) -> None:
        self.y = (self.y + 1) & 0xFF
        self.update_zn(self.y)

    def op_dex(self, _mode: str) -> None:
        self.x = (self.x - 1) & 0xFF
        self.update_zn(self.x)

    def op_dey(self, _mode: str) -> None:
        self.y = (self.y - 1) & 0xFF
        self.update_zn(self.y)

    def op_inc(self, mode: str) -> None:
        addr, value = self.addr(mode)
        if addr is None or value is None:
            raise ValueError("INC requires address")
        value = (value + 1) & 0xFF
        self.memory.write8(addr, value)
        self.update_zn(value)

    def op_dec(self, mode: str) -> None:
        addr, value = self.addr(mode)
        if addr is None or value is None:
            raise ValueError("DEC requires address")
        value = (value - 1) & 0xFF
        self.memory.write8(addr, value)
        self.update_zn(value)

    def op_and(self, mode: str) -> None:
        _, value = self.addr(mode)
        if value is None:
            raise ValueError("AND requires value")
        self.a &= value
        self.update_zn(self.a)

    def op_ora(self, mode: str) -> None:
        _, value = self.addr(mode)
        if value is None:
            raise ValueError("ORA requires value")
        self.a |= value
        self.update_zn(self.a)

    def op_eor(self, mode: str) -> None:
        _, value = self.addr(mode)
        if value is None:
            raise ValueError("EOR requires value")
        self.a ^= value
        self.update_zn(self.a)

    def op_cmp(self, mode: str) -> None:
        _, value = self.addr(mode)
        if value is None:
            raise ValueError("CMP requires value")
        result = (self.a - value) & 0x1FF
        self.set_flag(self.C_FLAG, self.a >= value)
        self.update_zn(result & 0xFF)

    def op_cpx(self, mode: str) -> None:
        _, value = self.addr(mode)
        if value is None:
            raise ValueError("CPX requires value")
        result = (self.x - value) & 0x1FF
        self.set_flag(self.C_FLAG, self.x >= value)
        self.update_zn(result & 0xFF)

    def op_cpy(self, mode: str) -> None:
        _, value = self.addr(mode)
        if value is None:
            raise ValueError("CPY requires value")
        result = (self.y - value) & 0x1FF
        self.set_flag(self.C_FLAG, self.y >= value)
        self.update_zn(result & 0xFF)

    def op_bit(self, mode: str) -> None:
        _, value = self.addr(mode)
        if value is None:
            raise ValueError("BIT requires value")
        self.set_flag(self.Z_FLAG, (self.a & value) == 0)
        self.set_flag(self.N_FLAG, (value & 0x80) != 0)
        self.set_flag(self.V_FLAG, (value & 0x40) != 0)

    def _adc_with_value(self, value: int) -> None:
        carry_in = 1 if self.get_flag(self.C_FLAG) else 0
        binary_sum = self.a + value + carry_in
        if self.get_flag(self.D_FLAG):
            lo = (self.a & 0x0F) + (value & 0x0F) + carry_in
            if lo > 9:
                lo += 6
            hi = (self.a >> 4) + (value >> 4) + (1 if lo > 0x0F else 0)
            if hi > 9:
                hi += 6
            result = ((hi << 4) | (lo & 0x0F)) & 0xFF
            self.set_flag(self.C_FLAG, hi > 0x0F)
        else:
            result = binary_sum & 0xFF
            self.set_flag(self.C_FLAG, binary_sum > 0xFF)
        self.set_flag(self.V_FLAG, (~(self.a ^ value) & (self.a ^ binary_sum) & 0x80) != 0)
        self.a = result
        self.update_zn(self.a)

    def op_adc(self, mode: str) -> None:
        _, value = self.addr(mode)
        if value is None:
            raise ValueError("ADC requires value")
        self._adc_with_value(value)

    def op_sbc(self, mode: str) -> None:
        _, value = self.addr(mode)
        if value is None:
            raise ValueError("SBC requires value")
        carry_in = 1 if self.get_flag(self.C_FLAG) else 0
        diff = self.a - value - (1 - carry_in)
        result = diff & 0xFF
        self.set_flag(self.C_FLAG, diff >= 0)
        self.set_flag(
            self.V_FLAG,
            ((self.a ^ value) & (self.a ^ result) & 0x80) != 0,
        )
        if self.get_flag(self.D_FLAG):
            al = (self.a & 0x0F) - (value & 0x0F) - (1 - carry_in)
            ah = (self.a >> 4) - (value >> 4)
            if al < 0:
                al -= 6
                ah -= 1
            if ah < 0:
                ah -= 6
            result = ((ah << 4) | (al & 0x0F)) & 0xFF
        self.a = result
        self.update_zn(self.a)

    def op_asl(self, mode: str) -> None:
        if mode == "acc":
            self.set_flag(self.C_FLAG, (self.a & 0x80) != 0)
            self.a = (self.a << 1) & 0xFF
            self.update_zn(self.a)
            return
        addr, value = self.addr(mode)
        if addr is None or value is None:
            raise ValueError("ASL requires address")
        self.set_flag(self.C_FLAG, (value & 0x80) != 0)
        value = (value << 1) & 0xFF
        self.memory.write8(addr, value)
        self.update_zn(value)

    def op_lsr(self, mode: str) -> None:
        if mode == "acc":
            self.set_flag(self.C_FLAG, (self.a & 0x01) != 0)
            self.a = (self.a >> 1) & 0xFF
            self.update_zn(self.a)
            return
        addr, value = self.addr(mode)
        if addr is None or value is None:
            raise ValueError("LSR requires address")
        self.set_flag(self.C_FLAG, (value & 0x01) != 0)
        value = (value >> 1) & 0xFF
        self.memory.write8(addr, value)
        self.update_zn(value)

    def op_rol(self, mode: str) -> None:
        carry_in = 1 if self.get_flag(self.C_FLAG) else 0
        if mode == "acc":
            carry_out = (self.a & 0x80) != 0
            self.a = ((self.a << 1) | carry_in) & 0xFF
            self.set_flag(self.C_FLAG, carry_out)
            self.update_zn(self.a)
            return
        addr, value = self.addr(mode)
        if addr is None or value is None:
            raise ValueError("ROL requires address")
        carry_out = (value & 0x80) != 0
        value = ((value << 1) | carry_in) & 0xFF
        self.memory.write8(addr, value)
        self.set_flag(self.C_FLAG, carry_out)
        self.update_zn(value)

    def op_ror(self, mode: str) -> None:
        carry_in = 1 if self.get_flag(self.C_FLAG) else 0
        if mode == "acc":
            carry_out = (self.a & 0x01) != 0
            self.a = ((carry_in << 7) | (self.a >> 1)) & 0xFF
            self.set_flag(self.C_FLAG, carry_out)
            self.update_zn(self.a)
            return
        addr, value = self.addr(mode)
        if addr is None or value is None:
            raise ValueError("ROR requires address")
        carry_out = (value & 0x01) != 0
        value = ((carry_in << 7) | (value >> 1)) & 0xFF
        self.memory.write8(addr, value)
        self.set_flag(self.C_FLAG, carry_out)
        self.update_zn(value)

    def op_rra(self, mode: str) -> None:
        addr, value = self.addr(mode)
        if addr is None or value is None:
            raise ValueError("RRA requires address")
        carry_in = 1 if self.get_flag(self.C_FLAG) else 0
        carry_out = (value & 0x01) != 0
        value = ((carry_in << 7) | (value >> 1)) & 0xFF
        self.memory.write8(addr, value)
        self.set_flag(self.C_FLAG, carry_out)
        self._adc_with_value(value)

    def op_pha(self, _mode: str) -> None:
        self.push8(self.a)

    def op_php(self, _mode: str) -> None:
        self.push8(self.p | self.B_FLAG | self.U_FLAG)

    def op_pla(self, _mode: str) -> None:
        self.a = self.pull8()
        self.update_zn(self.a)

    def op_plp(self, _mode: str) -> None:
        self.p = self.pull8()
        self.p |= self.U_FLAG

    def op_branch(self, mode: str, condition: bool) -> None:
        addr, _ = self.addr(mode)
        if addr is None:
            raise ValueError("branch requires address")
        if condition:
            self.pc = addr

    def op_clc(self, _mode: str) -> None:
        self.set_flag(self.C_FLAG, False)

    def op_sec(self, _mode: str) -> None:
        self.set_flag(self.C_FLAG, True)

    def op_cli(self, _mode: str) -> None:
        self.set_flag(self.I_FLAG, False)

    def op_sei(self, _mode: str) -> None:
        self.set_flag(self.I_FLAG, True)

    def op_clv(self, _mode: str) -> None:
        self.set_flag(self.V_FLAG, False)

    def op_cld(self, _mode: str) -> None:
        self.set_flag(self.D_FLAG, False)

    def op_sed(self, _mode: str) -> None:
        self.set_flag(self.D_FLAG, True)


def op_table() -> Dict[int, Tuple[str, str, OpcodeHandler]]:
    cpu = CPU6502  # type: ignore[misc]
    return {
        0x00: ("BRK", "impl", cpu.op_brk),
        0x01: ("ORA", "indx", cpu.op_ora),
        0x05: ("ORA", "zp", cpu.op_ora),
        0x06: ("ASL", "zp", cpu.op_asl),
        0x08: ("PHP", "impl", cpu.op_php),
        0x09: ("ORA", "imm", cpu.op_ora),
        0x0A: ("ASL", "acc", cpu.op_asl),
        0x0D: ("ORA", "abs", cpu.op_ora),
        0x0E: ("ASL", "abs", cpu.op_asl),
        0x10: ("BPL", "rel", lambda c, m: c.op_branch(m, not c.get_flag(c.N_FLAG))),
        0x11: ("ORA", "indy", cpu.op_ora),
        0x15: ("ORA", "zpx", cpu.op_ora),
        0x16: ("ASL", "zpx", cpu.op_asl),
        0x18: ("CLC", "impl", cpu.op_clc),
        0x19: ("ORA", "absy", cpu.op_ora),
        0x1D: ("ORA", "absx", cpu.op_ora),
        0x1E: ("ASL", "absx", cpu.op_asl),
        0x20: ("JSR", "abs", cpu.op_jsr),
        0x21: ("AND", "indx", cpu.op_and),
        0x24: ("BIT", "zp", cpu.op_bit),
        0x25: ("AND", "zp", cpu.op_and),
        0x26: ("ROL", "zp", cpu.op_rol),
        0x28: ("PLP", "impl", cpu.op_plp),
        0x29: ("AND", "imm", cpu.op_and),
        0x2A: ("ROL", "acc", cpu.op_rol),
        0x2C: ("BIT", "abs", cpu.op_bit),
        0x2D: ("AND", "abs", cpu.op_and),
        0x2E: ("ROL", "abs", cpu.op_rol),
        0x30: ("BMI", "rel", lambda c, m: c.op_branch(m, c.get_flag(c.N_FLAG))),
        0x31: ("AND", "indy", cpu.op_and),
        0x35: ("AND", "zpx", cpu.op_and),
        0x36: ("ROL", "zpx", cpu.op_rol),
        0x38: ("SEC", "impl", cpu.op_sec),
        0x39: ("AND", "absy", cpu.op_and),
        0x3D: ("AND", "absx", cpu.op_and),
        0x3E: ("ROL", "absx", cpu.op_rol),
        0x40: ("RTI", "impl", cpu.op_rti),
        0x41: ("EOR", "indx", cpu.op_eor),
        0x45: ("EOR", "zp", cpu.op_eor),
        0x46: ("LSR", "zp", cpu.op_lsr),
        0x48: ("PHA", "impl", cpu.op_pha),
        0x49: ("EOR", "imm", cpu.op_eor),
        0x4A: ("LSR", "acc", cpu.op_lsr),
        0x4C: ("JMP", "abs", cpu.op_jmp),
        0x4D: ("EOR", "abs", cpu.op_eor),
        0x4E: ("LSR", "abs", cpu.op_lsr),
        0x50: ("BVC", "rel", lambda c, m: c.op_branch(m, not c.get_flag(c.V_FLAG))),
        0x51: ("EOR", "indy", cpu.op_eor),
        0x55: ("EOR", "zpx", cpu.op_eor),
        0x56: ("LSR", "zpx", cpu.op_lsr),
        0x58: ("CLI", "impl", cpu.op_cli),
        0x59: ("EOR", "absy", cpu.op_eor),
        0x5D: ("EOR", "absx", cpu.op_eor),
        0x5E: ("LSR", "absx", cpu.op_lsr),
        0x60: ("RTS", "impl", cpu.op_rts),
        0x61: ("ADC", "indx", cpu.op_adc),
        0x63: ("RRA", "indx", cpu.op_rra),
        0x65: ("ADC", "zp", cpu.op_adc),
        0x66: ("ROR", "zp", cpu.op_ror),
        0x67: ("RRA", "zp", cpu.op_rra),
        0x68: ("PLA", "impl", cpu.op_pla),
        0x69: ("ADC", "imm", cpu.op_adc),
        0x6A: ("ROR", "acc", cpu.op_ror),
        0x6C: ("JMP", "ind", cpu.op_jmp),
        0x6D: ("ADC", "abs", cpu.op_adc),
        0x6E: ("ROR", "abs", cpu.op_ror),
        0x6F: ("RRA", "abs", cpu.op_rra),
        0x70: ("BVS", "rel", lambda c, m: c.op_branch(m, c.get_flag(c.V_FLAG))),
        0x71: ("ADC", "indy", cpu.op_adc),
        0x73: ("RRA", "indy", cpu.op_rra),
        0x75: ("ADC", "zpx", cpu.op_adc),
        0x76: ("ROR", "zpx", cpu.op_ror),
        0x77: ("RRA", "zpx", cpu.op_rra),
        0x78: ("SEI", "impl", cpu.op_sei),
        0x79: ("ADC", "absy", cpu.op_adc),
        0x7B: ("RRA", "absy", cpu.op_rra),
        0x7D: ("ADC", "absx", cpu.op_adc),
        0x7E: ("ROR", "absx", cpu.op_ror),
        0x7F: ("RRA", "absx", cpu.op_rra),
        0x81: ("STA", "indx", cpu.op_sta),
        0x84: ("STY", "zp", cpu.op_sty),
        0x85: ("STA", "zp", cpu.op_sta),
        0x86: ("STX", "zp", cpu.op_stx),
        0x88: ("DEY", "impl", cpu.op_dey),
        0x8A: ("TXA", "impl", cpu.op_txa),
        0x8C: ("STY", "abs", cpu.op_sty),
        0x8D: ("STA", "abs", cpu.op_sta),
        0x8E: ("STX", "abs", cpu.op_stx),
        0x90: ("BCC", "rel", lambda c, m: c.op_branch(m, not c.get_flag(c.C_FLAG))),
        0x91: ("STA", "indy", cpu.op_sta),
        0x94: ("STY", "zpx", cpu.op_sty),
        0x95: ("STA", "zpx", cpu.op_sta),
        0x96: ("STX", "zpy", cpu.op_stx),
        0x98: ("TYA", "impl", cpu.op_tya),
        0x99: ("STA", "absy", cpu.op_sta),
        0x9A: ("TXS", "impl", cpu.op_txs),
        0x9D: ("STA", "absx", cpu.op_sta),
        0xA0: ("LDY", "imm", cpu.op_ldy),
        0xA1: ("LDA", "indx", cpu.op_lda),
        0xA2: ("LDX", "imm", cpu.op_ldx),
        0xA4: ("LDY", "zp", cpu.op_ldy),
        0xA5: ("LDA", "zp", cpu.op_lda),
        0xA6: ("LDX", "zp", cpu.op_ldx),
        0xA8: ("TAY", "impl", cpu.op_tay),
        0xA9: ("LDA", "imm", cpu.op_lda),
        0xAA: ("TAX", "impl", cpu.op_tax),
        0xAC: ("LDY", "abs", cpu.op_ldy),
        0xAD: ("LDA", "abs", cpu.op_lda),
        0xAE: ("LDX", "abs", cpu.op_ldx),
        0xB0: ("BCS", "rel", lambda c, m: c.op_branch(m, c.get_flag(c.C_FLAG))),
        0xB1: ("LDA", "indy", cpu.op_lda),
        0xB4: ("LDY", "zpx", cpu.op_ldy),
        0xB5: ("LDA", "zpx", cpu.op_lda),
        0xB6: ("LDX", "zpy", cpu.op_ldx),
        0xB8: ("CLV", "impl", cpu.op_clv),
        0xB9: ("LDA", "absy", cpu.op_lda),
        0xBA: ("TSX", "impl", cpu.op_tsx),
        0xBD: ("LDA", "absx", cpu.op_lda),
        0xBE: ("LDX", "absy", cpu.op_ldx),
        0xC0: ("CPY", "imm", cpu.op_cpy),
        0xC1: ("CMP", "indx", cpu.op_cmp),
        0xC4: ("CPY", "zp", cpu.op_cpy),
        0xC5: ("CMP", "zp", cpu.op_cmp),
        0xC6: ("DEC", "zp", cpu.op_dec),
        0xC8: ("INY", "impl", cpu.op_iny),
        0xC9: ("CMP", "imm", cpu.op_cmp),
        0xCA: ("DEX", "impl", cpu.op_dex),
        0xCC: ("CPY", "abs", cpu.op_cpy),
        0xCD: ("CMP", "abs", cpu.op_cmp),
        0xCE: ("DEC", "abs", cpu.op_dec),
        0xD0: ("BNE", "rel", lambda c, m: c.op_branch(m, not c.get_flag(c.Z_FLAG))),
        0xD1: ("CMP", "indy", cpu.op_cmp),
        0xD5: ("CMP", "zpx", cpu.op_cmp),
        0xD6: ("DEC", "zpx", cpu.op_dec),
        0xD8: ("CLD", "impl", cpu.op_cld),
        0xD9: ("CMP", "absy", cpu.op_cmp),
        0xDD: ("CMP", "absx", cpu.op_cmp),
        0xDE: ("DEC", "absx", cpu.op_dec),
        0xE0: ("CPX", "imm", cpu.op_cpx),
        0xE1: ("SBC", "indx", cpu.op_sbc),
        0xE4: ("CPX", "zp", cpu.op_cpx),
        0xE5: ("SBC", "zp", cpu.op_sbc),
        0xE6: ("INC", "zp", cpu.op_inc),
        0xE8: ("INX", "impl", cpu.op_inx),
        0xE9: ("SBC", "imm", cpu.op_sbc),
        0xEA: ("NOP", "impl", cpu.op_nop),
        0xEC: ("CPX", "abs", cpu.op_cpx),
        0xED: ("SBC", "abs", cpu.op_sbc),
        0xEE: ("INC", "abs", cpu.op_inc),
        0xF0: ("BEQ", "rel", lambda c, m: c.op_branch(m, c.get_flag(c.Z_FLAG))),
        0xF1: ("SBC", "indy", cpu.op_sbc),
        0xF5: ("SBC", "zpx", cpu.op_sbc),
        0xF6: ("INC", "zpx", cpu.op_inc),
        0xF8: ("SED", "impl", cpu.op_sed),
        0xF9: ("SBC", "absy", cpu.op_sbc),
        0xFD: ("SBC", "absx", cpu.op_sbc),
        0xFE: ("INC", "absx", cpu.op_inc),
    }


OPCODES = op_table()
