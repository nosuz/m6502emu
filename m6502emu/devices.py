import sys


class ConsoleIO:
    def read_char(self) -> int:
        raise NotImplementedError

    def write_char(self, value: int) -> None:
        raise NotImplementedError


class StdioConsole(ConsoleIO):
    def read_char(self) -> int:
        data = sys.stdin.buffer.read(1)
        if not data:
            return 0
        return data[0]

    def write_char(self, value: int) -> None:
        sys.stdout.buffer.write(bytes([value & 0xFF]))
        sys.stdout.buffer.flush()
