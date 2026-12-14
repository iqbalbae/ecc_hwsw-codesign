"""Offline tests: a fake Telegram API, real subprocesses. Run: python3 -m unittest test_bot -v"""
import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bot  # noqa: E402

OK_ID, BAD_ID = 111, 999


class FakeAPI:
    def __init__(self):
        self.sent = []

    def send(self, chat, text, pre=False):
        self.sent.append((chat, text))

    def texts(self):
        return "\n".join(t for _, t in self.sent)


def msg(text, chat=OK_ID, age=0):
    return {"update_id": 1, "message": {"chat": {"id": chat}, "date": int(time.time() - age),
                                        "text": text, "from": {"username": "x"}}}


class BotTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        (root / "repo").mkdir()
        tasks = {"tasks": {
            "hello": {"desc": "echo", "argv": ["echo", "hello"]},
            "count": {"desc": "echo args", "argv": ["echo", "n="], "args": "[0-9]{1,3}"},
            "slow": {"desc": "sleep", "argv": ["sleep", "30"], "timeout": 60},
            "fail": {"desc": "false", "steps": [{"argv": ["false"]}, {"argv": ["echo", "never"]}]},
            "short": {"desc": "timeout", "argv": ["sleep", "30"], "timeout": 1},
        }}
        (root / "tasks.json").write_text(json.dumps(tasks))
        cfg = bot.Config({"TELEGRAM_BOT_TOKEN": "x", "TELEGRAM_ALLOWED_CHAT_IDS": f"{OK_ID}",
                          "ECC_REPO_DIR": str(root / "repo"),
                          "ECC_BOT_STATE_DIR": str(root / "state")})
        self.api = FakeAPI()
        self.bot = bot.Bot(cfg, self.api, bot.load_tasks(root / "tasks.json"))

    def tearDown(self):
        for j in self.bot.runner.running():
            self.bot.runner.cancel(j.id)
        time.sleep(1.5)
        self.tmp.cleanup()

    def wait(self, jid, t=15):
        end = time.time() + t
        while time.time() < end:
            j = self.bot.runner.jobs[jid]
            if j.state != "running" and len(self.api.sent) >= 3:
                return j
            time.sleep(0.1)
        self.fail("job did not finish")

    def test_rejects_unknown_chat(self):
        self.bot.handle_update(msg("/status", chat=BAD_ID))
        self.bot.handle_update(msg("/run hello", chat=BAD_ID))
        self.assertEqual(self.api.sent, [])
        self.assertEqual(self.bot.runner.jobs, {})

    def test_drops_stale(self):
        self.bot.handle_update(msg("/run hello", age=3600))
        self.assertEqual(self.bot.runner.jobs, {})
        self.assertIn("Ignored old command", self.api.texts())

    def test_run_ok(self):
        self.bot.handle_update(msg("/run hello"))
        j = self.wait(1)
        self.assertEqual(j.state, "ok")
        self.assertIn("hello", self.api.texts())

    def test_args_validated_no_shell(self):
        for bad in ["/run count 1;rm", "/run count $(id)", "/run count 1234", "/run hello 1"]:
            self.bot.handle_update(msg(bad))
        self.assertEqual(self.bot.runner.jobs, {})
        self.bot.handle_update(msg("/run count 42"))
        self.assertEqual(self.wait(1).state, "ok")
        self.assertIn("n= 42", self.api.texts())

    def test_unknown_task_and_command(self):
        self.bot.handle_update(msg("/run rm -rf /"))
        self.bot.handle_update(msg("/shell ls"))
        self.assertEqual(self.bot.runner.jobs, {})
        self.assertIn("Unknown task", self.api.texts())
        self.assertIn("Unknown command", self.api.texts())

    def test_fail_stops_steps(self):
        self.bot.handle_update(msg("/run fail"))
        j = self.wait(1)
        self.assertEqual(j.state, "failed")
        self.assertNotIn("never", bot.tail(j.log_path))

    def test_cancel_and_duplicate(self):
        self.bot.handle_update(msg("/run slow"))
        self.bot.handle_update(msg("/run slow"))
        self.assertIn("already running", self.api.texts())
        self.bot.handle_update(msg("/cancel 1"))
        self.assertEqual(self.wait(1).state, "cancelled")

    def test_timeout(self):
        self.bot.handle_update(msg("/run short"))
        self.assertEqual(self.wait(1).state, "timeout")

    def test_status_jobs_log_help(self):
        self.bot.handle_update(msg("/run hello"))
        self.wait(1)
        for c in ["/status", "/jobs", "/log", "/log 1 5", "/tasks", "/help", "/git", "/help@my_bot"]:
            self.bot.handle_update(msg(c))
        t = self.api.texts()
        self.assertIn("Running: nothing", t)
        self.assertIn("Last hello: ok", t)
        self.assertIn("<code>count</code>", t)

    def test_config_refuses_empty_allowlist(self):
        with self.assertRaises(SystemExit):
            bot.Config({"TELEGRAM_BOT_TOKEN": "x"}).check()


class RealTasksFile(unittest.TestCase):
    def test_repo_tasks_json_loads(self):
        t = bot.load_tasks(bot.HERE / "tasks.json")
        self.assertIn("test", t)
        self.assertIn("pull", t)


if __name__ == "__main__":
    unittest.main()
