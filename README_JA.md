# m6502emu

CLI で使える MOS 6502 CPU エミュレータです。ROM バイナリを読み込んで実行でき、
命令ログ出力や簡易コンソール I/O を備えています。Apple I / PET 向けの WozMon
バリエーションも同梱しています。

## できること

- ROM バイナリを指定アドレスにロードして実行
- 開始アドレス指定、またはリセットベクタから起動
- I/O プロファイル切り替え（PET / Apple II / Apple I）
- 命令トレース（PC + ニーモニック）をファイル出力
- WozMon（Apple I / PET）をアセンブルして起動

## 必要環境

- Python 3.10 以上
- pytest（テスト実行用）
- cc65 ツールチェイン（WozMon のアセンブル用）

## インストール

エントリポイントを使う場合:

```bash
pip install -e .
```

Python から直接実行する場合:

```bash
PYTHONPATH=/workspaces python -m m6502emu --help
# or
./run_m6502emu.sh --help
```

## 使い方

開始アドレスを指定して実行:

```bash
./run_m6502emu.sh \
  --rom /path/to/rom.bin:0xC000 \
  --start 0xC000
```

複数 ROM のロード（後勝ちで上書き）:

```bash
./run_m6502emu.sh \
  --rom /path/to/basic.bin:0xC000 \
  --rom /path/to/kernal.bin:0xE000 \
  --start 0xC000
```

ログ出力:

```bash
./run_m6502emu.sh \
  --rom /path/to/rom.bin:0xC000 \
  --start 0xC000 \
  --log trace.log
```

起動中のエミュレータを停止:

```bash
./run_m6502emu.sh --kill
```

## WozMon

WozMon をビルド:

```bash
cd /workspaces/6502/asm/wozmon
make wozmon-apple1.bin
make wozmon-pet.bin
```

Apple I 版 WozMon の起動:

```bash
./run_m6502emu.sh \
  --io apple1 \
  --rom /workspaces/6502/asm/wozmon/wozmon-apple1.bin:0xFF00 \
  --start 0xFF00
```

Apple II 版 WozMon の起動:

```bash
./run_m6502emu.sh \
  --io apple2 \
  --rom /workspaces/6502/asm/wozmon/wozmon-apple2.bin:0xFF00 \
  --start 0xFF00
```

PET 版 WozMon の起動:

```bash
./run_m6502emu.sh \
  --io pet \
  --rom /workspaces/6502/asm/wozmon/wozmon-pet.bin:0xFF00 \
  --start 0xFF00
```

## MSBASIC

`msbasic/bin` のROMを使って Commodore BASIC 2（PETプロファイル）を起動:

```bash
./run_m6502emu.sh \
  --io pet \
  --rom /workspaces/msbasic/bin/cbmbasic2.bin:0xC000 \
  --start 0xE123
```

`msbasic/orig` のROMを使って AppleSoft（Apple IIプロファイル）を起動:

```bash
./run_m6502emu.sh \
  --io apple2 \
  --rom /workspaces/msbasic/orig/applesoft.bin:0x0800 \
  --start 0x2755
```

`MEMORY SIZE?` の入力では、そのまま`Enter`キーを押してください。

注意: MSBASICでは、Ctrl-Cによるコードの停止が利用できます。

マンデルブロ集合サンプル（BASICプログラム）:

- PET: `mandelbrot/mandelbrot_pet.txt`
- Apple II: `mandelbrot/mandelbrot_apple2.tx`
- 注意: AppleSoft BASIC では REM 行で `?SYNTAX ERR` が出る場合があるため、その際は REM 行を削除してください。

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

## C言語

マンデルブロ集合サンプル（cc65, PET/Apple II）:

```bash
make -C mandelbrot mandelbrot
./run_m6502emu.sh --io pet mandelbrot/mandelbrot_pet.app
./run_m6502emu.sh --io apple2 mandelbrot/mandelbrot_apple2.app
```


## テスト

```bash
PYTHONPATH=/workspaces pytest -q
```

## Dev Container

このレポジトリには、Dev Container用の設定が入っています。VSCodeでこのレポジトリを開くと、エミュレータを動かすためのDev Containerを作成して開くか尋ねるダイアログが表示されます。

また、`.devcontainer/.env`に`TARGET=dev`を設定することで、`Codex`を使用できるDev Containerを作成することができます。
