import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SKILL = Path(__file__).resolve().parents[1] / "skills/auto-check"


class Setup(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        self.env = dict(os.environ, AUTO_CHECK_USER=temp.name, AUTO_CHECK_HOME=str(self.home / ".auto-check"))
        for key in ("OPENCODE_CONFIG_DIR","CLAUDE_CONFIG_DIR","CODEX_HOME"):
            self.env.pop(key, None)

    def call(self, script, *args, cwd=None, data=None, code=0):
        result = subprocess.run([sys.executable, "-I", "-X", "utf8", SKILL / script, *args], cwd=cwd or self.home,
                                input=json.dumps(data), env=self.env, text=True, encoding="utf-8", capture_output=True)
        self.assertEqual(result.returncode, code, result.stderr)
        return result.stdout

    def test_workspace_prompt_does_not_log_a_rule_error(self):
        self.call("auto_check.py", "cursor", data=dict(hook_event_name="beforeSubmitPrompt",
                  workspace_roots=[str(self.home)], conversation_id="demo", prompt="Hello"))
        log = self.home / ".auto-check/log.jsonl"
        if log.exists():
            self.assertNotIn("KeyError", log.read_text(encoding="utf-8"))

    def test_empty_home(self):
        tools = ["cursor", "claude", "codex", "gemini", "antigravity", "opencode"]
        preview = self.call("install.py", *tools, "--skills")
        self.assertIn("Nothing was changed", preview)
        self.assertEqual(list(self.home.iterdir()), [])
        self.assertIn("Sign in", self.call("install.py", *tools, "--skills", "--write"))
        self.assertTrue((self.home / ".cursor/hooks.json").exists())
        self.assertTrue((self.home / ".cursor/skills/auto-check/claim.py").exists())
        self.assertTrue((self.home / ".auto-check/app/claim.py").exists())

    def test_preserve_hooks(self):
        path = self.home / ".cursor/hooks.json"
        path.parent.mkdir()
        original = {"version": 1, "hooks": {"stop": [{"command": "mine"}]}}
        path.write_text(json.dumps(original), encoding="utf-8")
        for _ in range(2):
            self.call("install.py", "--write")
        hooks = json.loads(path.read_text(encoding="utf-8"))["hooks"]
        self.assertEqual(len(hooks["stop"]), 2)
        self.assertEqual(hooks["stop"][1]["loop_limit"], 1)
        self.call("install.py", "cursor", "--remove", "--write")
        self.assertEqual(json.loads(path.read_text(encoding="utf-8")), original)

    def test_response_pairing(self):
        def event(name, turn="a", **extra):
            return json.loads(self.call("auto_check.py", "cursor", data=dict(
                hook_event_name=name, conversation_id="chat", generation_id=turn, **extra)))
        self.assertTrue(event("beforeSubmitPrompt", prompt="Hello")["continue"])
        self.assertEqual(event("preToolUse", tool_name="Read")["permission"], "allow")
        event("afterAgentResponse", text="The start page is in. Next I'll draw the settings page.")
        self.assertEqual(event("stop", "b", status="completed"), {})
        self.assertIn("followup_message", event("stop", status="completed"))
        for flags in ({"status": "aborted"}, {"status": "completed", "loop_count": 1}):
            event("afterAgentResponse", text="Next I'll draw the settings page.")
            self.assertEqual(event("stop", **flags), {})

    def test_shared_claim(self):
        def git(*args):
            subprocess.run(["git", *args], cwd=self.home, check=True, capture_output=True)
        git("init")
        git("-c", "user.name=Test", "-c", "user.email=test@example.com", "commit", "--allow-empty", "-m", "init")
        other = self.home / "other"
        git("worktree", "add", "--detach", str(other))
        self.call("claim.py", "take", "a")
        self.call("claim.py", "take", "b", cwd=other, code=1)
        self.call("claim.py", "release", "b", cwd=other, code=1)
        self.call("claim.py", "release", "a")
        self.call("claim.py", "take", "b", cwd=other)

    def test_claim_outside_git(self):
        result = subprocess.run(
            [sys.executable, "-I", "-X", "utf8", SKILL / "claim.py", "status"],
            cwd=self.home, env=self.env, text=True, encoding="utf-8", capture_output=True)
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn("not in a Git repository", result.stdout)
        self.assertNotIn("Traceback", result.stderr)
        self.assertNotIn("Traceback", result.stdout)
