# Telegram bot: remote monitoring and control

A small bot that runs on the Linux build PC and lets you, from your phone:

- see the PC, git and board state (`/status`, `/git`)
- start a fixed set of tasks (tests, golden-model checks, host bench, `git pull`,
  capture the Zybo UART) and get a message with the result and the last log lines
  when each one finishes
- follow and stop running jobs (`/jobs`, `/log`, `/cancel`)
- get pushed messages from your own scripts, such as a long Vivado run
  (`notify.py`)

Python 3 standard library only: nothing to `pip install`. It long-polls
Telegram over outbound HTTPS, so no port is opened on the PC.

## Security model

- **Allowlist.** Only chat IDs in `TELEGRAM_ALLOWED_CHAT_IDS` get an answer.
  Other chats are ignored silently and logged. The bot refuses to start with an
  empty allowlist.
- **No shell.** Telegram can only start tasks named in `tasks.json`. Each one is
  a fixed argv list run without a shell. Extra arguments are accepted only if
  the task has an `args` regex and each argument fully matches it (for example
  `[0-9]{1,3}`), so `;`, `$( )` and the like are refused.
- **Secrets stay out of git.** The token lives in `bot.env` (git-ignored,
  `chmod 600`). If it leaks, revoke it with @BotFather (`/revoke`).
- **No stale commands.** Commands older than 5 minutes (sent while the bot was
  offline) are dropped, not run.
- `git pull` is `--ff-only`, so it never merges or overwrites local work.
- At most 2 jobs at once (`ECC_BOT_MAX_JOBS`), one per task, each with a timeout;
  timeout and `/cancel` kill the whole process group.
- `tasks.json` is in the repo, so whoever can push to the repo can change
  what the bot may run after a `/pull` and restart. The repo is private; keep it so.

## Setup (once, on the Linux PC)

1. **Create the bot.** In Telegram, open **@BotFather**, send `/newbot`, pick
   a name and a username ending in `bot`. Copy the token it gives you.
2. **Config file.**
   ```
   cd ~/ecc_hwsw-codesign/tools/telegram-bot
   cp bot.env.example bot.env && chmod 600 bot.env
   ```
   Put the token in `TELEGRAM_BOT_TOKEN`. For now put any number in
   `TELEGRAM_ALLOWED_CHAT_IDS` (for example `1`).
3. **Find your chat ID.** Run `python3 bot.py`, send any message to your bot in
   Telegram, and look for `ignored message from chat_id=123456789` in the
   output. Stop the bot (Ctrl+C) and put that number in
   `TELEGRAM_ALLOWED_CHAT_IDS`. (Alternative: message **@userinfobot**.)
4. **Try it.** Run `python3 bot.py` again; you get "ECC bot online". Send
   `/help`, then `/status` and `/run bench`.
5. **Run it as a service** so it survives logout and reboot (edit the paths in
   the unit first if the repo is not at `~/ecc_hwsw-codesign`):
   ```
   mkdir -p ~/.config/systemd/user
   cp ecc-telegram-bot.service ~/.config/systemd/user/
   systemctl --user daemon-reload
   systemctl --user enable --now ecc-telegram-bot
   sudo loginctl enable-linger $USER
   journalctl --user -u ecc-telegram-bot -f      # logs
   ```
   After editing `tasks.json` or `bot.env`: `systemctl --user restart ecc-telegram-bot`.
6. For `/run uart`, your user must be in the `dialout` group
   (`sudo usermod -aG dialout $USER`, then log out and in). The Zybo's UART is
   usually `/dev/ttyUSB1`; set `ECC_UART_DEV` if not.

## Commands

| Command | What it does |
|---|---|
| `/status` | host, load, free disk, branch and changed files, HEAD, board on USB, running jobs, last result of each task |
| `/tasks` | list of allowed tasks |
| `/run <task> [args]` | start a task; you get a message when it ends |
| `/test`, `/bench`, `/pull` | shortcuts for `/run test`, `/run bench`, `/run pull` |
| `/jobs` | the last 10 jobs and their state |
| `/log [job] [lines]` | tail of a job's log (default: latest job, 40 lines) |
| `/cancel <job>` | stop a running job |
| `/git` | last 8 commits and `git status` |

Tasks shipped in `tasks.json`: `test` (golden selftest + `make test`),
`golden`, `crosscheck [N]`, `bench`, `pull`, `uart [seconds]`.
Job logs are kept in `~/.local/state/ecc-bot/logs/`.

## Adding a task (for example a Vivado build for A1)

Add an entry to `tasks.json` and restart the bot:
```json
"build_a1": {
  "desc": "Vivado batch build of A1 (synth, impl, bitstream, reports)",
  "cwd": "hw/a1",
  "argv": ["vivado", "-mode", "batch", "-nojournal", "-source", "build.tcl"],
  "timeout": 7200
}
```
Put the Xilinx `bin` folders in `ECC_BOT_EXTRA_PATH` in `bot.env`, because a
systemd service does not read `~/.bashrc` or `settings64.sh`.

## Push messages from your own scripts

```
tools/telegram-bot/notify.py "A1 timing closed at 100 MHz"
tail -20 vivado.log | tools/telegram-bot/notify.py --pre
tools/telegram-bot/notify.py --run -- vivado -mode batch -source build.tcl
```
`--run` runs the command (no shell), prints its output as usual, then sends
exit code, run time and the last 25 lines.

## Tests

```
cd tools/telegram-bot && python3 -m unittest test_bot -v
```
They use a fake Telegram API and need no token or network.
