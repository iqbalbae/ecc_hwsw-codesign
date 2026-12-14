# HW/SW co-design exploration for binary-field ECC

Doctoral research: B-233 / K-233 elliptic-curve scalar multiplication on the
Zybo Z7-20 (Zynq-7020), moved step by step from full software (A0) to full
hardware (A4), with every architecture measured the same way.

| Folder | Contents |
|---|---|
| `golden/` | Python golden model, OpenSSL cross-check, test-vector generator and vectors |
| `sw/` | C stack shared by all architectures; A0 = full software. Host tests + Zynq bench app |
| `hw/` | RTL / HLS for A1..A4 (to come) |
| `tools/telegram-bot/` | Telegram bot to watch progress and start tests or builds from your phone |

Quick start on Linux:
```
cd golden && python3 selftest.py && python3 crosscheck_openssl.py 10
cd ../sw && make test
```
Vivado/Vitis 2024.2 steps for the board are in `sw/README.md`.

Keep Vivado/Vitis projects reproducible from scripts (Tcl) and sources in
this repo; generated project folders are ignored by `.gitignore`.
