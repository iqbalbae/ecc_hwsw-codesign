#!/usr/bin/env python3
"""Telegram bot for remote monitoring and control of the ECC HW/SW co-design repo.

Runs on the Linux build PC. Long-polls the Telegram Bot API (outbound HTTPS
only, no open ports), answers only chats listed in TELEGRAM_ALLOWED_CHAT_IDS
and only runs the tasks defined in tasks.json. There is no way to run an
arbitrary shell command through the bot: every task is a fixed argv list,
run without a shell, and optional arguments must match a per-task regex.

Python 3.8+ standard library only.
"""
import html
import json
import logging
import os
import re
import shutil
import signal
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import deque
from pathlib import Path

HERE = Path(__file__).resolve().parent
MAX_MSG = 4000          # Telegram limit is 4096 characters
MAX_ARGS = 4
log = logging.getLogger("ecc-bot")


# --------------------------------------------------------------------- config
def load_env_file(path):
    """Read KEY=VALUE lines into os.environ (existing variables win)."""
    p = Path(path)
    if not p.is_file():
        return
    for line in p.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


class Config:
    def __init__(self, env=None):
        env = os.environ if env is None else env
        self.token = env.get("TELEGRAM_BOT_TOKEN", "").strip()
        ids = env.get("TELEGRAM_ALLOWED_CHAT_IDS", "")
        self.allowed = {int(x) for x in re.split(r"[,\s]+", ids) if x.strip()}
        self.repo = Path(env.get("ECC_REPO_DIR", HERE.parent.parent)).resolve()
        self.tasks_file = Path(env.get("ECC_BOT_TASKS", HERE / "tasks.json"))
        self.state_dir = Path(env.get("ECC_BOT_STATE_DIR",
                                      Path.home() / ".local/state/ecc-bot"))
        self.max_jobs = int(env.get("ECC_BOT_MAX_JOBS", "2"))
        self.extra_path = env.get("ECC_BOT_EXTRA_PATH", "").strip()
        self.stale_s = int(env.get("ECC_BOT_STALE_SECONDS", "300"))
        self.hostname = os.uname().nodename

    def check(self):
        if not self.token:
            raise SystemExit("TELEGRAM_BOT_TOKEN is not set (see bot.env.example)")
        if not self.allowed:
            raise SystemExit("TELEGRAM_ALLOWED_CHAT_IDS is empty: refusing to start")


def load_tasks(path):
    data = json.loads(Path(path).read_text())
    tasks = {}
    for name, t in data["tasks"].items():
        if not re.fullmatch(r"[a-z0-9_]{1,32}", name):
            raise ValueError(f"bad task name {name!r}")
        steps = t.get("steps") or [{"cwd": t.get("cwd", "."), "argv": t["argv"]}]
        for s in steps:
            if not isinstance(s["argv"], list) or not all(isinstance(a, str) for a in s["argv"]):
                raise ValueError(f"task {name}: argv must be a list of strings")
        tasks[name] = {
            "desc": t.get("desc", ""),
            "steps": steps,
            "timeout": int(t.get("timeout", 600)),
            "arg_re": t.get("args"),          # regex every user argument must fullmatch
            "env": t.get("env", {}),
        }
    return tasks


# ------------------------------------------------------------------ telegram
class TelegramAPI:
    def __init__(self, token, timeout=60):
        self.base = f"https://api.telegram.org/bot{token}/"
        self.timeout = timeout

    def call(self, method, **params):
        data = urllib.parse.urlencode(
            {k: (json.dumps(v) if isinstance(v, (dict, list)) else v)
             for k, v in params.items() if v is not None}).encode()
        req = urllib.request.Request(self.base + method, data=data)
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as r:
                body = json.loads(r.read().decode())
        except urllib.error.HTTPError as e:
            body = json.loads(e.read().decode() or "{}")
        if not body.get("ok"):
            raise RuntimeError(f"{method}: {body.get('description', body)}")
        return body["result"]

    def get_updates(self, offset, timeout=50):
        return self.call("getUpdates", offset=offset, timeout=timeout,
                         allowed_updates=["message"])

    def send(self, chat_id, text, pre=False):
        if pre:
            text = "<pre>" + html.escape(text[-(MAX_MSG - 20):]) + "</pre>"
        else:
            text = text[:MAX_MSG]
        return self.call("sendMessage", chat_id=chat_id, text=text,
                         parse_mode="HTML", disable_web_page_preview="true")


# ---------------------------------------------------------------------- jobs
class Job:
    def __init__(self, jid, task, args, log_path, chat_id):
        self.id, self.task, self.args = jid, task, args
        self.log_path, self.chat_id = log_path, chat_id
        self.start = time.time()
        self.end = None
        self.rc = None
        self.state = "running"      # running | ok | failed | timeout | cancelled
        self.proc = None
        self.cancel_req = False

    @property
    def elapsed(self):
        return (self.end or time.time()) - self.start


def tail(path, n=30):
    try:
        with open(path, "rb") as f:
            lines = deque(f, maxlen=n)
        return b"".join(lines).decode(errors="replace")
    except OSError as e:
        return f"(no log: {e})"


def fmt_dur(s):
    s = int(s)
    return f"{s // 3600}h{s % 3600 // 60:02d}m" if s >= 3600 else f"{s // 60}m{s % 60:02d}s"


class Runner:
    def __init__(self, cfg, tasks, notify):
        self.cfg, self.tasks, self.notify = cfg, tasks, notify
        self.jobs = {}
        self.lock = threading.Lock()
        self.next_id = 1
        (cfg.state_dir / "logs").mkdir(parents=True, exist_ok=True)

    def running(self):
        return [j for j in self.jobs.values() if j.state == "running"]

    def last_by_task(self):
        last = {}
        for j in self.jobs.values():
            last[j.task] = j
        return last

    def start(self, name, args, chat_id):
        t = self.tasks.get(name)
        if t is None:
            return None, f"Unknown task '{name}'. Send /tasks for the list."
        if args:
            if not t["arg_re"]:
                return None, f"Task '{name}' takes no arguments."
            if len(args) > MAX_ARGS or not all(re.fullmatch(t["arg_re"], a) for a in args):
                return None, f"Rejected arguments for '{name}' (allowed: {t['arg_re']})."
        with self.lock:
            run = self.running()
            if any(j.task == name for j in run):
                return None, f"'{name}' is already running."
            if len(run) >= self.cfg.max_jobs:
                return None, f"{len(run)} jobs already running; /cancel one or wait."
            jid = self.next_id
            self.next_id += 1
            stamp = time.strftime("%Y%m%d-%H%M%S")
            lp = self.cfg.state_dir / "logs" / f"{stamp}-{jid}-{name}.log"
            job = Job(jid, name, args, lp, chat_id)
            self.jobs[jid] = job
        threading.Thread(target=self._run, args=(job, t), daemon=True).start()
        return job, None

    def _run(self, job, t):
        deadline = job.start + t["timeout"]
        env = dict(os.environ, **{k: str(v) for k, v in t["env"].items()})
        if self.cfg.extra_path:
            env["PATH"] = self.cfg.extra_path + os.pathsep + env.get("PATH", "")
        with open(job.log_path, "w") as lf:
            for i, step in enumerate(t["steps"]):
                argv = list(step["argv"])
                if i == len(t["steps"]) - 1:
                    argv += job.args             # user args go to the last step only
                cwd = (self.cfg.repo / step.get("cwd", ".")).resolve()
                lf.write(f"$ (cd {cwd} && {' '.join(argv)})\n")
                lf.flush()
                try:
                    job.proc = subprocess.Popen(
                        argv, cwd=cwd, env=env, stdout=lf, stderr=subprocess.STDOUT,
                        stdin=subprocess.DEVNULL, start_new_session=True)
                except OSError as e:
                    lf.write(f"cannot start: {e}\n")
                    job.rc, job.state = 127, "failed"
                    break
                while True:
                    try:
                        job.rc = job.proc.wait(timeout=1)
                        break
                    except subprocess.TimeoutExpired:
                        if job.cancel_req or time.time() > deadline:
                            job.state = "cancelled" if job.cancel_req else "timeout"
                            self._kill(job.proc)
                if job.state != "running" or job.rc != 0:
                    break
        job.end = time.time()
        if job.state == "running":
            job.state = "ok" if job.rc == 0 else "failed"
        icon = {"ok": "✅", "failed": "❌", "timeout": "⏱", "cancelled": "🛑"}[job.state]
        msg = (f"{icon} <b>{html.escape(job.task)}</b> #{job.id} {job.state}"
               f" (rc={job.rc}, {fmt_dur(job.elapsed)}) on {html.escape(self.cfg.hostname)}")
        self.notify(job.chat_id, msg)
        self.notify(job.chat_id, tail(job.log_path, 25), pre=True)

    @staticmethod
    def _kill(proc):
        for sig in (signal.SIGTERM, signal.SIGKILL):
            try:
                os.killpg(proc.pid, sig)
            except ProcessLookupError:
                return
            try:
                proc.wait(timeout=10)
                return
            except subprocess.TimeoutExpired:
                continue

    def cancel(self, jid):
        j = self.jobs.get(jid)
        if not j or j.state != "running":
            return False
        j.cancel_req = True
        return True


# ----------------------------------------------------------------------- bot
def sh(argv, cwd, timeout=20):
    try:
        r = subprocess.run(argv, cwd=cwd, capture_output=True, text=True, timeout=timeout)
        return (r.stdout + r.stderr).strip()
    except (OSError, subprocess.TimeoutExpired) as e:
        return f"({e})"


HELP = """<b>ECC co-design bot</b>
/status – git, jobs, PC load, board
/tasks – list allowed tasks
/run &lt;task&gt; [args] – start a task
/test – run the test task
/bench – run the bench task
/pull – git pull --ff-only
/jobs – running and recent jobs
/log [job] [lines] – tail a job log
/cancel &lt;job&gt; – stop a running job
/git – recent commits and changes"""


class Bot:
    def __init__(self, cfg, api, tasks):
        self.cfg, self.api = cfg, api
        self.runner = Runner(cfg, tasks, self.notify)
        self.offset_file = cfg.state_dir / "offset"

    # outgoing
    def notify(self, chat_id, text, pre=False):
        targets = [chat_id] if chat_id is not None else sorted(self.cfg.allowed)
        for c in targets:
            try:
                self.api.send(c, text, pre=pre)
            except Exception as e:                       # noqa: BLE001
                log.warning("send to %s failed: %s", c, e)

    # incoming
    def handle_update(self, upd):
        msg = upd.get("message") or {}
        chat = (msg.get("chat") or {}).get("id")
        text = (msg.get("text") or "").strip()
        if chat is None or not text:
            return
        if chat not in self.cfg.allowed:
            user = (msg.get("from") or {}).get("username")
            log.warning("ignored message from chat_id=%s user=%s", chat, user)
            return
        if time.time() - msg.get("date", 0) > self.cfg.stale_s:
            log.info("dropping stale command %r", text)
            self.api.send(chat, f"Ignored old command sent while the bot was offline: "
                                f"{html.escape(text[:60])}")
            return
        if not text.startswith("/"):
            self.api.send(chat, "Send /help for the commands.")
            return
        parts = text.split()
        cmd = parts[0][1:].split("@", 1)[0].lower()
        args = parts[1:]
        log.info("chat %s: %s", chat, text)
        handler = getattr(self, "cmd_" + cmd, None)
        if handler is None:
            self.api.send(chat, f"Unknown command /{html.escape(cmd)}. Send /help.")
            return
        handler(chat, args)

    def cmd_start(self, chat, args):
        self.api.send(chat, HELP)
    cmd_help = cmd_start

    def cmd_tasks(self, chat, args):
        lines = ["<b>Tasks</b>"]
        for n, t in self.runner.tasks.items():
            a = f" [args: <code>{html.escape(t['arg_re'])}</code>]" if t["arg_re"] else ""
            lines.append(f"• <code>{n}</code> – {html.escape(t['desc'])}{a}")
        self.api.send(chat, "\n".join(lines))

    def cmd_run(self, chat, args):
        if not args:
            self.api.send(chat, "Usage: /run &lt;task&gt; [args]. See /tasks.")
            return
        job, err = self.runner.start(args[0], args[1:], chat)
        if err:
            self.api.send(chat, html.escape(err))
        else:
            self.api.send(chat, f"▶️ <b>{html.escape(job.task)}</b> started as job #{job.id}."
                                f" I'll report when it finishes. /log {job.id} to peek.")

    def cmd_test(self, chat, args):
        self.cmd_run(chat, ["test"] + args)

    def cmd_bench(self, chat, args):
        self.cmd_run(chat, ["bench"] + args)

    def cmd_pull(self, chat, args):
        self.cmd_run(chat, ["pull"])

    def cmd_jobs(self, chat, args):
        jobs = sorted(self.runner.jobs.values(), key=lambda j: -j.id)[:10]
        if not jobs:
            self.api.send(chat, "No jobs since the bot started.")
            return
        lines = [f"#{j.id} {j.task} {' '.join(j.args)} – {j.state} "
                 f"({fmt_dur(j.elapsed)})" for j in jobs]
        self.api.send(chat, "\n".join(lines), pre=True)

    def cmd_log(self, chat, args):
        jobs = self.runner.jobs
        if not jobs:
            self.api.send(chat, "No jobs yet.")
            return
        jid = int(args[0]) if args and args[0].isdigit() else max(jobs)
        n = min(int(args[1]), 200) if len(args) > 1 and args[1].isdigit() else 40
        j = jobs.get(jid)
        if j is None:
            self.api.send(chat, f"No job #{jid}.")
            return
        self.api.send(chat, f"#{j.id} {j.task} – {j.state}, last {n} lines:")
        self.api.send(chat, tail(j.log_path, n), pre=True)

    def cmd_cancel(self, chat, args):
        if not args or not args[0].isdigit():
            self.api.send(chat, "Usage: /cancel &lt;job number&gt;")
            return
        ok = self.runner.cancel(int(args[0]))
        self.api.send(chat, "Stopping…" if ok else "That job is not running.")

    def cmd_git(self, chat, args):
        r = self.cfg.repo
        out = sh(["git", "log", "--oneline", "-8", "--decorate"], r) + "\n\n" + \
            (sh(["git", "status", "--short", "--branch"], r) or "clean")
        self.api.send(chat, out, pre=True)

    def cmd_status(self, chat, args):
        r = self.cfg.repo
        branch = sh(["git", "status", "--short", "--branch"], r).splitlines()
        dirty = len(branch) - 1 if branch else 0
        head = sh(["git", "log", "-1", "--format=%h %s (%cr)"], r)
        try:
            load = " ".join(f"{x:.2f}" for x in os.getloadavg())
        except OSError:
            load = "?"
        du = shutil.disk_usage(r)
        lines = [f"<b>{html.escape(self.cfg.hostname)}</b> · load {load} · "
                 f"disk free {du.free // 2**30} GB",
                 f"Git: <code>{html.escape(branch[0] if branch else '?')}</code>, "
                 f"{dirty} changed file(s)",
                 f"HEAD: {html.escape(head)}",
                 f"Board: {html.escape(board_status())}"]
        run = self.runner.running()
        lines.append("Running: " + (", ".join(f"#{j.id} {j.task} ({fmt_dur(j.elapsed)})"
                                               for j in run) or "nothing"))
        last = self.runner.last_by_task()
        for n, j in last.items():
            if j.state != "running":
                lines.append(f"Last {html.escape(n)}: {j.state} "
                             f"{time.strftime('%d %b %H:%M', time.localtime(j.end))}")
        self.api.send(chat, "\n".join(lines))

    # main loop
    def load_offset(self):
        try:
            return int(self.offset_file.read_text())
        except (OSError, ValueError):
            return None

    def save_offset(self, off):
        self.offset_file.write_text(str(off))

    def serve(self):
        offset = self.load_offset()
        self.notify(None, f"🟢 ECC bot online on {html.escape(self.cfg.hostname)} "
                          f"({html.escape(str(self.cfg.repo))}). /help")
        backoff = 1
        while True:
            try:
                updates = self.api.get_updates(offset)
                backoff = 1
            except Exception as e:                       # noqa: BLE001
                log.warning("getUpdates failed: %s (retry in %ss)", e, backoff)
                time.sleep(backoff)
                backoff = min(backoff * 2, 300)
                continue
            for u in updates:
                offset = u["update_id"] + 1
                self.save_offset(offset)
                try:
                    self.handle_update(u)
                except Exception:                        # noqa: BLE001
                    log.exception("handler error")


def board_status():
    """Digilent boards enumerate as FTDI 0403:6010 (JTAG + UART)."""
    found = []
    for dev in Path("/sys/bus/usb/devices").glob("*"):
        try:
            vid = (dev / "idVendor").read_text().strip()
            pid = (dev / "idProduct").read_text().strip()
        except OSError:
            continue
        if (vid, pid) == ("0403", "6010"):
            prod = (dev / "product").read_text().strip() if (dev / "product").exists() else "FTDI"
            found.append(prod)
    tty = sorted(str(p) for p in Path("/dev").glob("ttyUSB*"))
    if not found:
        return "no Digilent USB-JTAG seen"
    return f"{', '.join(found)} connected; serial {', '.join(tty) or 'none'}"


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    load_env_file(os.environ.get("ECC_BOT_ENV", HERE / "bot.env"))
    cfg = Config()
    cfg.check()
    cfg.state_dir.mkdir(parents=True, exist_ok=True)
    tasks = load_tasks(cfg.tasks_file)
    log.info("repo=%s tasks=%s allowed=%s", cfg.repo, ",".join(tasks), sorted(cfg.allowed))
    Bot(cfg, TelegramAPI(cfg.token), tasks).serve()


if __name__ == "__main__":
    sys.exit(main())
