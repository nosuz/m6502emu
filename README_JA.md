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
```

## 使い方

開始アドレスを指定して実行:

```bash
PYTHONPATH=/workspaces python -m m6502emu \
  --rom /path/to/rom.bin:0xC000 \
  --start 0xC000
```

複数 ROM のロード（後勝ちで上書き）:

```bash
PYTHONPATH=/workspaces python -m m6502emu \
  --rom /path/to/basic.bin:0xC000 \
  --rom /path/to/kernal.bin:0xE000 \
  --start 0xC000
```

ログ出力:

```bash
PYTHONPATH=/workspaces python -m m6502emu \
  --rom /path/to/rom.bin:0xC000 \
  --start 0xC000 \
  --log trace.log
```

起動中のエミュレータを停止:

```bash
PYTHONPATH=/workspaces python -m m6502emu --kill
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
PYTHONPATH=/workspaces python -m m6502emu \
  --io apple1 \
  --rom /workspaces/6502/asm/wozmon/wozmon-apple1.bin:0xFF00 \
  --start 0xFF00
```

PET 版 WozMon の起動:

```bash
PYTHONPATH=/workspaces python -m m6502emu \
  --io pet \
  --rom /workspaces/6502/asm/wozmon/wozmon-pet.bin:0xFF00 \
  --start 0xFF00
```

## テスト

```bash
PYTHONPATH=/workspaces pytest -q
```

## Devcontainer（runtime）

runtime 用のコンテナをビルドして起動します。

```bash
cd /workspaces/.devcontainer
docker compose build runtime
docker compose run --rm runtime
```

コンテナ内では `/workspaces` からエミュレータを実行してください。

```bash
PYTHONPATH=/workspaces python -m m6502emu --help
```
