#!/usr/bin/env python3
"""Push a message to the allowed Telegram chats from any script.

    tools/telegram-bot/notify.py "Synthesis of A1 finished"
    some_command 2>&1 | tail -20 | tools/telegram-bot/notify.py --pre
    tools/telegram-bot/notify.py --run -- vivado -mode batch -source hw/a1/build.tcl

--run executes the given command (no shell), then reports exit code, run time
and the last 25 lines of output. Useful for long Vivado runs started by hand.
"""
import os
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bot  # noqa: E402


def main(argv):
    bot.load_env_file(os.environ.get("ECC_BOT_ENV", bot.HERE / "bot.env"))
    cfg = bot.Config()
    cfg.check()
    api = bot.TelegramAPI(cfg.token)

    def send(text, pre=False):
        for c in sorted(cfg.allowed):
            api.send(c, text, pre=pre)

    if argv[:1] == ["--run"]:
        cmd = argv[2:] if argv[1:2] == ["--"] else argv[1:]
        if not cmd:
            raise SystemExit("usage: notify.py --run -- command [args...]")
        t0 = time.time()
        p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        out = []
        for line in p.stdout:
            sys.stdout.write(line)
            out = (out + [line])[-25:]
        rc = p.wait()
        icon = "✅" if rc == 0 else "❌"
        send(f"{icon} <code>{bot.html.escape(' '.join(cmd)[:200])}</code> rc={rc} "
             f"({bot.fmt_dur(time.time() - t0)}) on {bot.html.escape(cfg.hostname)}")
        send("".join(out) or "(no output)", pre=True)
        return rc
    pre = argv[:1] == ["--pre"]
    text = " ".join(argv[1:] if pre else argv) or sys.stdin.read()
    send(text if pre else bot.html.escape(text), pre=pre)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
