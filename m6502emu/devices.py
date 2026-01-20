import select
import sys
import termios
import tty


class EmulatorExit(Exception):
    pass


class ConsoleIO:
    def read_char(self) -> int:
        raise NotImplementedError

    def read_char_raw(self) -> int:
        raise NotImplementedError

    def read_char_nonblocking(self) -> int | None:
        raise NotImplementedError

    def push_back(self, value: int) -> None:
        raise NotImplementedError

    def write_char(self, value: int, translate_cr: bool = True) -> None:
        raise NotImplementedError


class StdioConsole(ConsoleIO):
    def __init__(self) -> None:
        self._buffer: list[int] = []
        self._tty_mode: list[int] | None = None
        self._is_tty = sys.stdin.isatty()
        self._last_was_cr = False

    def __enter__(self) -> "StdioConsole":
        if self._is_tty:
            self._tty_mode = termios.tcgetattr(sys.stdin.fileno())
            tty.setraw(sys.stdin.fileno())
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        if self._is_tty and self._tty_mode is not None:
            termios.tcsetattr(sys.stdin.fileno(), termios.TCSADRAIN, self._tty_mode)

    def read_char(self) -> int:
        if self._buffer:
            return self._buffer.pop(0)
        data = sys.stdin.buffer.read(1)
        if not data:
            return 0
        return self._handle_byte(data[0])

    def read_char_raw(self) -> int:
        if self._buffer:
            return self._buffer.pop(0)
        data = sys.stdin.buffer.read(1)
        if not data:
            return 0
        return self._handle_byte(data[0], upper=False)

    def read_char_nonblocking(self) -> int | None:
        if self._buffer:
            return self._buffer.pop(0)
        byte = self._read_available_byte()
        if byte is None:
            return None
        return self._handle_byte(byte)

    def push_back(self, value: int) -> None:
        self._buffer.insert(0, value & 0xFF)

    def _read_available_byte(self) -> int | None:
        if select.select([sys.stdin], [], [], 0)[0]:
            data = sys.stdin.buffer.read(1)
            if data:
                return data[0]
        return None

    def _handle_byte(self, byte: int, upper: bool = True) -> int:
        if upper and 0x61 <= byte <= 0x7A:
            byte -= 0x20
        if byte == 0x0A:
            byte = 0x0D
        if byte == 0x1B:
            next_byte = self._read_available_byte()
            if next_byte is None:
                return byte
            seq = bytes([next_byte])
            if next_byte in (ord("["), ord("O")):
                next2 = self._read_available_byte()
                if next2 is None:
                    self._buffer.append(next_byte)
                    return byte
                seq += bytes([next2])
                if seq in (b"[H", b"OH"):
                    raise EmulatorExit()
                if next2 in (ord("1"), ord("7")):
                    next3 = self._read_available_byte()
                    if next3 is None:
                        self._buffer.extend([next_byte, next2])
                        return byte
                    seq += bytes([next3])
                    if seq in (b"[1~", b"[7~"):
                        raise EmulatorExit()
                    self._buffer.extend([next_byte, next2, next3])
                    return byte
                self._buffer.extend([next_byte, next2])
                return byte
            self._buffer.append(next_byte)
            return byte
        return byte

    def write_char(self, value: int, translate_cr: bool = True) -> None:
        byte = value & 0x7F
        if byte == 0x0D:
            if self._last_was_cr:
                return
            if translate_cr:
                sys.stdout.buffer.write(b"\r\n")
            else:
                sys.stdout.buffer.write(b"\r")
            self._last_was_cr = True
        else:
            sys.stdout.buffer.write(bytes([byte]))
            self._last_was_cr = False
        sys.stdout.buffer.flush()
