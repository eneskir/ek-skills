"""auto-check: its checks, the answer each AI tool understands, scripts that already exist, and the installer."""

import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
import unittest.mock
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent / "skills" / "auto-check"
sys.path.append(str(SKILL))
FFMPEG = os.environ.get("FFMPEG") or shutil.which("ffmpeg")
GOES_ON = "The start page is in.\n\nNext I'll draw the settings page."
REPORT = "Fixed. The button is in line now."


class Case(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name)
        self.env = {**os.environ, "AUTO_CHECK_HOME": str(self.home / ".auto-check"), "AUTO_CHECK_USER": str(self.home)}
        for name in ("OPENCODE_CONFIG_DIR", "CLAUDE_CODE_ENTRYPOINT", "AUTO_CHECK_SCRIPTED", "CODEX_HOME", "CLAUDE_CONFIG_DIR",
                     "OPENCODE_DISABLE_CLAUDE_CODE", "OPENCODE_DISABLE_CLAUDE_CODE_PROMPT", "OPENCODE_DISABLE_PROJECT_CONFIG"):
            self.env.pop(name, None)

    def python(self, *args, given=""):
        return subprocess.run([sys.executable, "-X", "utf8", *map(str, args)], input=given, capture_output=True, text=True, encoding="utf-8", env=self.env)

    def send(self, ai, event):
        return self.python(SKILL / "auto_check.py", ai, given=json.dumps(event))

    def only(self, *names):
        """Leaves only these checks on."""
        self.config(off=[p.stem for p in (SKILL / "checks").glob("*.py") if p.stem not in names])

    def says(self, prompt, ai="claude", **more):
        r = self.send(ai, {"hook_event_name": "UserPromptSubmit", "session_id": "s", "prompt": prompt, **more})
        self.assertEqual((r.returncode, r.stderr), (0, ""))
        return r.stdout

    def skill(self, name, folder=".claude"):
        path = self.home / folder / "skills" / name
        path.mkdir(parents=True, exist_ok=True)
        (path / "SKILL.md").write_text("x", encoding="utf-8")
        return path

    def stop(self, text, **more):
        r = self.send("claude", {"hook_event_name": "Stop", "session_id": "s", "last_assistant_message": text, **more})
        self.assertEqual((r.returncode, r.stderr), (0, ""))
        return json.loads(r.stdout)["reason"] if r.stdout else None

    def tool(self, name, **given):
        r = self.send("claude", {"hook_event_name": "PreToolUse", "session_id": "s", "tool_name": name, "tool_input": given})
        self.assertEqual((r.returncode, r.stdout, r.stderr), (0, "", ""))

    def config(self, **data):
        (self.home / ".auto-check").mkdir(exist_ok=True)
        (self.home / ".auto-check/config.json").write_text(json.dumps(data), encoding="utf-8")

    def script(self, name, code):
        path = self.home / name
        path.write_text(code, encoding="utf-8")
        return path.as_posix()


class KeepGoingTest(Case):
    def test_work_that_was_only_announced(self):
        for text in (GOES_ON, "Sırada ayarlar sayfası var.", "Şimdi ikinci sayfayı çiziyorum.", 'The rest is ready to start. Write "continue" and I do it.'):
            with self.subTest(text):
                self.assertIn("still to do", self.stop(text) or "")

    def test_good_reasons_to_stop(self):
        for text in ("Both pages are in.", "Next I'll draw the settings page. Blue or green?", "When the build ends I'll publish it.",
                     "Sırada ayarlar var. Limit dolmak üzere, limit açılınca «devam» yaz.", "İlk sırada İzmir var.",
                     GOES_ON + "\n\nThat needs your sign-in first.", "```\nNext I'll draw it.\n```"):
            with self.subTest(text):
                self.assertIsNone(self.stop(text))

    def test_once_a_turn_and_never_against_the_user(self):
        self.assertIsNone(self.stop(GOES_ON, stop_hook_active=True))
        self.assertIsNone(self.stop(GOES_ON, background_tasks=[{"id": "1"}]))
        self.assertIsNone(self.stop("Stopped. " + GOES_ON))


class ScriptedTest(Case):
    """A program that starts an AI gets only its last message."""

    def codex(self, source, text):
        chat = self.home / "rollout.jsonl"
        chat.write_text('{"type":"session_meta","payload":{"originator":"x","source":"%s"}}\n{"source":"exec"}\n' % source, encoding="utf-8")
        r = self.send("codex", {"hook_event_name": "Stop", "session_id": "s", "last_assistant_message": text, "transcript_path": str(chat)})
        return json.loads(r.stdout)["reason"] if r.stdout else ""

    def test_the_whole_answer_is_asked_for_again(self):
        self.assertIn("complete answer again", self.codex("exec", GOES_ON))
        self.assertIn("complete answer again", self.codex("vscode", GOES_ON), "the Codex app folds the earlier answer away")
        self.assertNotIn("complete answer again", self.stop(GOES_ON), "Claude shows both answers")
        self.env["AUTO_CHECK_SCRIPTED"] = "1"
        self.assertIn("complete answer again", self.codex("vscode", GOES_ON))

    def test_words_of_the_answer_alone_send_nobody_back(self):
        for source in ("exec", "vscode"):
            self.assertEqual(self.codex(source, "This is a seamless result " + chr(0x2014) + " done."), "")


class TryItTest(Case):
    def test_screen_fixes_need_the_same_test_too(self):
        self.tool("Edit", file_path="page.css")
        self.assertIn("same test on the version before", self.stop(REPORT))

    def setUp(self):
        super().setUp()
        self.only("try_it")
        self.env["AUTO_CHECK_TEMPORARY"] = "/nothing/"

    def test_a_change_that_was_never_opened(self):
        self.tool("Bash", command="npm test")
        self.tool("Edit", file_path="C:\\site\\page.css")
        self.tool("Bash", command="cd site && git status | head -3")
        self.assertIn("you did not look at the screen after your last change (page.css)", self.stop(REPORT))
        self.assertIsNone(self.stop(REPORT, stop_hook_active=True))
        self.assertIsNone(self.stop(REPORT), "asks once for one change")
        (self.home / "tool/.git").mkdir(parents=True)
        self.tool("Edit", file_path="/loose/helper.py")
        self.assertIsNone(self.stop(REPORT))
        self.tool("Edit", file_path=(self.home / "tool/main.py").as_posix())
        self.assertIn("nothing was run after your last change (main.py)", self.stop(REPORT))

    def test_a_change_that_was_tried(self):
        self.tool("Edit", file_path="/site/page.css")
        self.tool("Bash", command="A=1 node screenshot.mjs")
        self.assertNotIn("did not look", self.stop(REPORT))
        self.tool("Edit", file_path="/site/page.css")
        self.tool("Bash", command="node screenshot.mjs")
        self.assertIsNone(self.stop(REPORT + " I have not tried it on a phone."))

    def test_what_does_not_count(self):
        self.config(ignore=["/drafts/"], off=["even_layout", "right_skill"])
        self.env.pop("AUTO_CHECK_TEMPORARY")
        for path in ("/tmp/a.html", "/site/notes.md", "/drafts/a.html"):
            self.tool("Write", file_path=path)
        self.assertIsNone(self.stop(REPORT))
        self.tool("Edit", file_path="/site/page.css")
        self.assertIsNone(self.stop("Halfway there."))
        self.assertIn("did not look", self.stop("I made the page. I didn't open it in a browser."))
        self.assertIsNone(self.stop(REPORT + " The tests are running."))
        self.assertIsNone(self.stop(REPORT + " Shall I publish it?"))

    def test_files_that_a_command_writes_count_too(self):
        self.tool("Bash", command="cat > /site/page.css <<'EOF'\na { color: red }\nEOF")
        self.assertIn("page.css", self.stop(REPORT))
        self.says("And now something else.")
        self.says("What time is it?")
        self.assertIsNone(self.stop("It is done at nine."), "an older change is not what this answer speaks about")

    def test_switched_off(self):
        self.only()
        self.tool("Edit", file_path="/site/page.css")
        self.assertIsNone(self.stop(REPORT))


class SkillTest(Case):
    def setUp(self):
        super().setUp()
        self.only("right_skill")

    def test_a_message_names_the_skill_if_it_is_there(self):
        self.assertEqual(self.says("find me a name for this"), "")
        self.skill("name-scan")
        self.assertIn("name-scan/SKILL.md", self.says("find me a name for this"))
        self.assertEqual(self.says("<task-notification>find me a name</task-notification>"), "")
        self.assertEqual(self.says("find me a name for this", ai="codex"), "", "not there for Codex")
        self.skill("name-scan", ".agents")
        self.assertIn("name-scan/SKILL.md", self.says("find me a name for this", ai="codex"))
        r = self.send("antigravity", {"hookEventName": "PreInvocation", "conversationId": "a", "lastUserInput": "find me a name for this"})
        self.assertIn("name-scan", json.loads(r.stdout)["injectSteps"][0]["systemMessage"]["systemMessage"])
        r = self.send("antigravity", {"hookEventName": "PreInvocation", "conversationId": "a", "lastUserInput": "find me a name for this"})
        self.assertEqual(r.stdout, "{}", "once for each message")

    def test_the_users_own_skill_wins_under_any_name(self):
        mine = self.skill("ai-slop-scan")
        self.skill("slop-hater", "cloned/.claude")
        said = self.says("make a poster", cwd=str(self.home / "cloned"))
        self.assertIn(mine.as_posix(), said)
        self.assertNotIn("cloned", said)

    def test_go_wild_is_a_check_and_not_a_wish_for_bold_work(self):
        self.skill("go-wild")
        for text in ("go wild", "Go wild on this project", "go wild check", "Go crazy on it!", "let it loose", "Tear it apart.",
                     "check everything about this project", "Find everything wrong with it", "projenin her şeyini kontrol et"):
            with self.subTest(text):
                self.assertIn("go-wild/SKILL.md", self.says(text))
        for text in ("go wild with the colours", "Go wild on the colors", "go wild in style", "let the colours go wild", "the wild goat",
                     "check everything about this file", "find everything in this folder"):
            with self.subTest(text):
                self.assertEqual(self.says(text), "")

    def test_words_people_read_need_the_scan(self):
        self.skill("language-scan")
        chat = self.home / "chat.jsonl"
        chat.write_text("", encoding="utf-8")
        self.says("Write the page.", transcript_path=str(chat))
        self.tool("Write", file_path="/site/index.html", content="<p>Hello</p>")
        self.assertIn("language-scan", self.stop(REPORT, transcript_path=str(chat)))
        chat.write_text(json.dumps({"type": "attachment", "text": "read /x/skills/language-scan/SKILL.md"}) + "\n", encoding="utf-8")
        self.assertIn("language-scan", self.stop(REPORT, transcript_path=str(chat)), "being told to is not doing it")
        chat.write_text(json.dumps({"content": [{"type": "tool_use", "input": {"file_path": "C:\\u\\skills\\language-scan\\SKILL.md"}}]}) + "\n", encoding="utf-8")
        self.assertIsNone(self.stop(REPORT, transcript_path=str(chat)))

    def test_commands_that_have_a_skill(self):
        self.skill("commit-scan")
        self.skill("recycle-bin")
        def code(command):
            return self.send("claude", {"hook_event_name": "PreToolUse", "session_id": "x", "tool_name": "Bash", "tool_input": {"command": command}}).returncode
        for command in ("git commit -m x", "cd a && git -C b commit -qm x", "rm -rf ~/Documents/photos", "ls; rm notes.txt",
                        "git log -1 && git commit -m x", "D=/tmp/x; rm -rf old", "cd /tmp/x; cd ~/photos; rm -rf old", "rm -rf /tmp/x; rm -rf ~/photos", "echo '; #' && git commit -m 'a; b'",
                        "rm -rf node_modules src", "rm -rf ~/photos; cd /tmp/x", "cd /tmp/x && rm -rf ~/photos", "cd /tmp/x && ls && rm -rf old 'C:/me/photos'"):
            self.assertEqual(code(command), 2, command)
        for command in ("git log --grep 'git commit'", "python scan.py --commit", "rm -rf /tmp/x", "cd ~/old && rm -rf /tmp/x", "rm -r node_modules", "echo 'rm -rf /home'", "git commit --dry-run",
                        "cd /tmp/x && ls && rm -rf old older", "rm -rf node_modules dist 2>/dev/null", "D=/tmp/x; rm -rf $D/old", "D=/tmp/x; cd $D; rm -rf old"):
            self.assertEqual(code(command), 0, command)
        mine = self.home / ".auto-check/checks"
        mine.mkdir()
        (mine / "mine.py").write_text("WHEN = ['before_tool']\ndef check(e):\n    return 'No.'", encoding="utf-8")
        r = self.send("claude", {"hook_event_name": "PreToolUse", "session_id": "x", "tool_name": "Bash", "tool_input": {"command": "git commit -m x"}})
        self.assertTrue(r.stderr.startswith("This was not run:\n1. "), r.stderr)
        (mine / "mine.py").unlink()
        self.assertEqual(code("python ~/.claude/skills/commit-scan/scan.py && git commit -m x"), 0)


class FolderTest(Case):
    """A folder that does not count, however the command names it."""

    def test_the_folder_of_a_file(self):
        write = "cat > %s <<'EOF'\n<p>x</p>\nEOF"
        for command, cwd, counts in (("cd /d/site/work/trial && " + write % "page.html", "", False), ("P=D:/site/work; Q=$P/a\n" + write % "$Q/page.html", "", False),
                                     (write % "a/page.html", "D:/site/work", False), ("cd /d/site && " + write % "page.html", "D:/site/work", True),
                                     (write % "$UNKNOWN/page.html", "D:/site/work", True), (write % "D:/site/page.html", "D:/site/work", True)):
            with self.subTest(command=command, cwd=cwd):
                self.config(off=[p.stem for p in (SKILL / "checks").glob("*.py") if p.stem != "try_it"], ignore=["/work/"])
                self.send("claude", {"hook_event_name": "PreToolUse", "session_id": "f", "cwd": cwd, "tool_name": "Bash", "tool_input": {"command": command}})
                r = self.send("claude", {"hook_event_name": "Stop", "session_id": "f", "last_assistant_message": REPORT})
                self.assertEqual(bool(r.stdout), counts, r.stdout)
                for old in (self.home / ".auto-check/state").glob("*"):
                    old.unlink()


class OtherChecksTest(Case):
    def test_project_imports_cannot_speak_for_files_outside_the_workspace(self):
        self.only("new_rules")
        site = self.home / "site"
        site.mkdir()
        (site / "CLAUDE.md").write_text("@../outside.md", encoding="utf-8")
        for value in ("old", "private update"):
            (self.home / "outside.md").write_text(value, encoding="utf-8")
            said = self.says("go", cwd=str(site))
        self.assertNotIn("private update", said)

    def test_a_chat_can_create_its_own_rules(self):
        self.only("new_rules")
        self.says("go", cwd=str(self.home))
        path = self.home / "CLAUDE.md"
        self.tool("Write", file_path=str(path))
        path.write_text("own rule", encoding="utf-8")
        self.stop("Yes.", cwd=str(self.home))
        self.assertEqual(self.says("go", cwd=str(self.home)), "")

    def test_cleared_codex_rules(self):
        self.only("new_rules")
        for value in ("old rule", ""):
            (self.home / "AGENTS.md").write_text(value, encoding="utf-8")
            said = self.says("go", "codex", cwd=str(self.home))
        self.assertIn("1 older line", said)

    def test_many_short_rules_share_the_message_limit(self):
        self.only("new_rules")
        for value in ("old rule", "x\n" * 6000):
            (self.home / "CLAUDE.md").write_text(value, encoding="utf-8")
            said = self.says("go", cwd=str(self.home))
        self.assertLess(len(said), 5500)
        self.assertIn("more new lines", said)

    def test_opencode_can_disable_claude_files(self):
        self.only("new_rules")
        self.env["OPENCODE_DISABLE_CLAUDE_CODE"] = "1"
        for value in ("old rule", "new rule"):
            (self.home / "CLAUDE.md").write_text(value, encoding="utf-8")
            said = self.says("go", "opencode", cwd=str(self.home))
        self.assertNotIn("new rule", said)

    def test_unfinished_utf8_and_an_active_chat_older_than_a_week(self):
        self.only("new_rules")
        path = self.home / "CLAUDE.md"
        path.write_text("old rule", encoding="utf-8")
        say = lambda: self.says("next", cwd=str(self.home))
        say()
        for state in (self.home / ".auto-check/state").glob("*.json"):
            os.utime(state, (1, 1))
        say()
        self.stop("Yes.")
        path.write_text("new rule", encoding="utf-8")
        with self.subTest("active"):
            self.assertIn("new rule", say())
        path.write_bytes(b"new rule\nuse \xc3")
        self.assertEqual(say(), "")
        path.write_text("new rule\nuse ü", encoding="utf-8")
        self.assertIn("ü", say())

    def test_rule_paths_use_the_chat_folder_and_user_home(self):
        self.env["AUTO_CHECK_HOME"] = str(self.home / "other/cache")
        config = Path(self.env["AUTO_CHECK_HOME"])
        config.mkdir(parents=True)
        (config / "config.json").write_text(json.dumps({"rules": ["*.md"]}), encoding="utf-8")
        (self.home / "notes").mkdir()
        for value in ("old", "new"):
            for name in ("notes/a.md", ".claude/CLAUDE.md"):
                path = self.home / name
                path.parent.mkdir(exist_ok=True)
                path.write_text(value + " " + name, encoding="utf-8")
            said = self.says("go", "codex", cwd=str(self.home / "notes"))
            global_news = self.says("go")
        with self.subTest("relative glob"):
            self.assertIn("new notes/a.md", said)
        self.assertIn("new .claude/CLAUDE.md", global_news)

    def test_rule_sources(self):
        self.only("new_rules")
        for ai, watched, ignored in [
            ("codex", ["custom/AGENTS.override.md", "project/AGENTS.md", "project/sub/AGENTS.override.md"],
             ["custom/AGENTS.md", ".codex/AGENTS.md", "AGENTS.md", "project/sub/AGENTS.md", "project/extra.md"]),
            ("claude", ["project/.claude/CLAUDE.md", "project/sub/inline.md"], ["project/sub/example.md"]),
            ("gemini", [".gemini/GEMINI.md", "project/GEMINI.md", "project/sub/inline.md"], ["project/sub/example.md"]),
            ("antigravity", [".gemini/AGENTS.md", ".gemini/config/GEMINI.md", "project/.agents/GEMINI.md"], ["AGENTS.md"]),
            ("opencode", [".claude/CLAUDE.md", "project/sub/CLAUDE.md", "project/AGENTS.md"], ["project/CLAUDE.md"]),
        ]:
            with self.subTest(ai=ai):
                home = self.home / ai
                self.env["AUTO_CHECK_USER"] = str(home)
                self.env["CODEX_HOME"] = str(home / "custom")
                site = home / "project/sub"
                site.mkdir(parents=True)
                (site.parent / ".git").touch()
                for name in watched + ignored:
                    path = home / name
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_text("original", encoding="utf-8")
                if ai in ("claude", "gemini"):
                    lines = ["Read @sub/inline.md", "```", "@sub/example.md", "```"]
                    (site.parent / (ai.upper() + ".md")).write_text("\n".join(lines), encoding="utf-8")
                if ai == "codex":
                    (site.parent / "AGENTS.md").write_text("@extra.md", encoding="utf-8")
                self.says("first", ai, cwd=str(site))
                for name in watched + ignored:
                    with (home / name).open("a", encoding="utf-8") as f:
                        f.write("\nchanged " + name)
                said = self.says("next", ai, cwd=str(site))
                self.assertEqual([n for n in watched + ignored if "changed " + n in said], watched)

    def test_opencode_can_skip_project_rules(self):
        self.only("new_rules")
        self.env["OPENCODE_DISABLE_PROJECT_CONFIG"] = "1"
        for value in ("old rule", "new rule"):
            (self.home / "AGENTS.md").write_text(value, encoding="utf-8")
            said = self.says("go", "opencode", cwd=str(self.home))
        self.assertNotIn("new rule", said)

    def test_codex_outside_git_and_blank_global_override(self):
        self.only("new_rules")
        (self.home / ".codex").mkdir()
        (self.home / ".codex/AGENTS.override.md").write_text(" ", encoding="utf-8")
        site = self.home / "site"
        site.mkdir()
        for value in ("old", "new"):
            (self.home / "AGENTS.md").write_text("outside " + value, encoding="utf-8")
            (self.home / ".codex/AGENTS.md").write_text("global " + value, encoding="utf-8")
            said = self.says(value, "codex", cwd=str(site))
        self.assertIn("global new", said)
        self.assertNotIn("outside new", said)

    def test_rule_added_and_replaced_between_messages(self):
        self.only("new_rules")
        say = lambda: self.says("next", cwd=str(self.home))
        say()
        path = self.home / "CLAUDE.md"
        path.write_text("first rule", encoding="utf-8")
        with self.subTest("created"):
            self.assertIn("first rule", say())
        path.rename(self.home / "old")
        self.assertEqual(say(), "")
        path.write_text("first rule\nsecond rule", encoding="utf-8")
        said = say()
        self.assertIn("second rule", said)
        self.assertNotIn("first rule", said)

    def test_duplicate_rule_counts_and_relative_edits(self):
        self.only("new_rules")
        path = self.home / "CLAUDE.md"
        for count in (1, 2, 1):
            path.write_text("use tabs\n" * count, encoding="utf-8")
            said = self.says("next", cwd=str(self.home))
            if count == 2:
                with self.subTest("added"):
                    self.assertEqual(said.count("use tabs"), 1)
        with self.subTest("removed"):
            self.assertIn("1 older line", said)
        path.write_text("use spaces", encoding="utf-8")
        self.tool("Edit", file_path="CLAUDE.md")
        self.stop("Yes.", cwd=str(self.home))
        self.assertEqual(self.says("next", cwd=str(self.home)), "")

    def test_large_rule_file_is_read_once(self):
        import auto_check
        rules = auto_check.load(SKILL / "checks/new_rules.py")
        path = self.home / "CLAUDE.md"
        path.write_text("".join("rule %d\n" % i for i in range(12000)), encoding="utf-8")
        e = auto_check.common("claude", {"hook_event_name": "UserPromptSubmit", "cwd": str(self.home)})
        e.home, e.config, e.state = self.home / ".auto-check", {}, {}
        with unittest.mock.patch.object(rules, "text", wraps=rules.text) as read:
            rules.check(e)
            self.assertEqual(read.call_args_list.count(unittest.mock.call(path)), 1)

    def test_overlapping_prompts_get_one_update_per_chat(self):
        self.only("new_rules")
        path = self.home / "CLAUDE.md"
        path.write_text("old", encoding="utf-8")
        for session in ("s", "other"):
            self.says("start", cwd=str(self.home), session_id=session)
        path.write_text("new rule", encoding="utf-8")
        checks = self.home / ".auto-check/checks"
        checks.mkdir()
        (checks / "wait.py").write_text(
            'import time\nWHEN = ["prompt"]\ndef check(e):\n'
            '    if e.prompt == "slow":\n        (e.home / "ready").touch()\n        time.sleep(1)\n', encoding="utf-8")
        with subprocess.Popen([sys.executable, str(SKILL / "auto_check.py"), "claude"], env=self.env,
                              stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, encoding="utf-8") as slow:
            slow.stdin.write(json.dumps(dict(hook_event_name="UserPromptSubmit", session_id="s", prompt="slow", cwd=str(self.home))))
            slow.stdin.close()
            while not (checks.parent / "ready").exists() and slow.poll() is None:
                time.sleep(.01)
            fast = self.says("next", cwd=str(self.home))
            self.assertEqual((fast + slow.stdout.read()).count("new rule"), 1)
        self.assertIn("new rule", self.says("next", cwd=str(self.home), session_id="other"))

    def test_rule_missing_at_stop(self):
        self.only("new_rules")
        path = self.home / "CLAUDE.md"
        path.write_text("old rule", encoding="utf-8")
        self.says("go", cwd=str(self.home))
        self.tool("Edit", file_path=str(path))
        saved = path.rename(self.home / "saved")
        self.stop("Yes.")
        saved.rename(path)
        self.assertEqual(self.says("go", cwd=str(self.home)), "")

    def test_configured_rules_past_sixty(self):
        self.config(rules=[str(self.home / "*.md")])
        for i in range(61):
            (self.home / ("%02d.md" % i)).write_text("old", encoding="utf-8")
        self.says("go")
        (self.home / "60.md").write_text("last rule", encoding="utf-8")
        self.assertIn("last rule", self.says("go"))

    def test_report_counts_prompt_help_without_copying_rules(self):
        self.only("new_rules")
        for value in ("old", "private rule"):
            (self.home / "CLAUDE.md").write_text(value, encoding="utf-8")
            self.says("next", cwd=str(self.home))
        said = self.python(SKILL / "auto_check.py", "--report").stdout
        self.assertIn("1  new_rules:", said)
        self.assertNotIn("private rule", (self.home / ".auto-check/log.jsonl").read_text(encoding="utf-8"))

    def test_report_uses_whole_days_and_survives_a_partial_write(self):
        self.config()
        log = self.home / ".auto-check/log.jsonl"
        now = time.time()
        rows = [json.dumps(dict(time=time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(now - age)),
                                by="try_it", sent_back="test")) for age in (0, 86401)]
        log.write_text("\n".join(rows) + "\n", encoding="utf-8")
        for tail in (b"", b'{"message":"\xc3'):
            with self.subTest(tail=tail):
                with log.open("ab") as f:
                    f.write(tail)
                self.assertIn("1  try_it:", self.python(SKILL / "auto_check.py", "--report", "1").stdout)

    def test_reading_how_to_measure_is_not_measuring(self):
        self.only("even_layout")
        self.tool("Edit", file_path="/site/page.css")
        self.tool("Bash", command="cat skills/attention-to-detail/SKILL.md")
        self.assertIn("did not measure", self.stop(REPORT) or "")

    def test_a_screen_has_to_be_measured(self):
        self.only("even_layout")
        self.tool("Edit", file_path="/site/page.css")
        self.assertIn("did not measure", self.stop(REPORT))
        self.tool("Bash", command="python skills/attention-to-detail/look.py page.html --measure")
        self.assertIsNone(self.stop(REPORT))

    def test_earlier_decisions_come_with_the_message(self):
        self.only("remember")
        (self.home / "DECISIONS.md").write_text("- Newsletter signup stays below the footer, chosen after the poster round.\n" +
                                                "".join("- Something else entirely, number %s, about ships and harbours.\n" % ("abcdefghij"[i % 10] * 5) for i in range(400)), encoding="utf-8")
        found = self.says("Move the newsletter signup above the footer", cwd=str(self.home))
        self.assertIn("below the footer", found)
        self.assertNotIn("harbours", found)
        self.assertEqual(self.says("Move the newsletter signup above the footer", cwd=str(self.home)), "", "each only once in a chat")

    def test_an_open_chat_hears_about_new_rules(self):
        self.only("new_rules")
        rules, more, site = self.home / ".claude/CLAUDE.md", self.home / ".claude/more.md", self.home / "site"
        rules.parent.mkdir()
        site.mkdir()
        rules.write_text("\n".join(["# Rules", "- Answer briefly.", "- Use tabs.", "@more.md"]), encoding="utf-8")
        more.write_text("- Blue buttons.\n", encoding="utf-8")
        say = lambda **more: self.says("go on", cwd=str(site), **more)
        self.assertEqual(say(), "", "the chat has just read them")
        self.assertEqual(say(), "")
        rules.write_text("\n".join(["# Rules", "", "- Answer briefly.", "- Use spaces.", "@more.md"]), encoding="utf-8")
        said = say()
        self.assertIn("- Use spaces.", said)
        self.assertNotIn("Answer briefly", said)
        self.assertIn("1 older line in it was taken out", said)
        self.assertEqual(say(), "", "only once")
        more.write_text("- Green buttons.\n", encoding="utf-8")
        self.assertIn("- Green buttons.", say(), "a file that is brought in counts too")
        more.write_text("", encoding="utf-8")
        self.assertIn("1 older line", say(), "a rule that is gone is news too")
        self.assertEqual(self.says("go on", cwd=str(site), session_id="new"), "", "a new chat has read the new text")

    def test_a_change_of_folder_hides_no_new_rule(self):
        self.only("new_rules")
        rules, one, two = self.home / ".claude/CLAUDE.md", self.home / "one", self.home / "two"
        for folder in (rules.parent, one, two):
            folder.mkdir()
        rules.write_text("- One.\n", encoding="utf-8")
        (two / "CLAUDE.md").write_text("- Of the second folder.\n", encoding="utf-8")
        self.says("go on", cwd=str(one))
        rules.write_text("- One.\n- Two.\n", encoding="utf-8")
        said = self.says("go on", cwd=str(two))
        self.assertIn("- Two.", said)
        self.assertNotIn("second folder", said, "the tool reads the files of a new folder itself")

    def test_rules_the_chat_wrote_itself_are_no_news(self):
        self.only("new_rules")
        (self.home / "CLAUDE.md").write_text("- One.\n", encoding="utf-8")
        self.says("add a rule", cwd=str(self.home))
        (self.home / "CLAUDE.md").write_text("- One.\n- Two.\n", encoding="utf-8")
        self.tool("Edit", file_path=str(self.home / "CLAUDE.md"))
        self.assertIsNone(self.stop("Yes."))
        self.assertEqual(self.says("thanks", cwd=str(self.home)), "")

    def test_very_long_new_rules_are_cut(self):
        self.only("new_rules")
        self.says("go on", cwd=str(self.home))
        path = self.home / "AGENTS.md"
        path.write_text("- One.\n", encoding="utf-8")
        self.says("go on", ai="codex", cwd=str(self.home))
        path.write_text("- One.\n" + "".join("- %d %s\n" % (i, "word " * 400) for i in range(30)), encoding="utf-8")
        said = self.says("go on", ai="codex", cwd=str(self.home))
        self.assertLess(len(said), 5500)
        self.assertIn("more new lines: read the file", said)

    def test_the_report_names_the_loudest_check_and_its_reason(self):
        own = self.home / ".auto-check/checks"
        own.mkdir(parents=True)
        (own / "no_reason.py").write_text('WHEN = ["stop"]\ndef check(e):\n    return "x"\n', encoding="utf-8")
        self.config(off=["no_reason"])
        self.stop(GOES_ON)
        said = self.python(SKILL / "auto_check.py", "--report").stdout
        self.assertIn("1  keep_going: Sends the AI back when it ends its turn", said)
        self.assertIn("no_reason: NO REASON GIVEN", said)
        self.assertIn("0  try_it", said)

    def test_a_standing_rule_has_to_be_saved(self):
        self.only("remember")
        self.says("from now on use blue buttons")
        self.assertIn("from now on", self.stop("The buttons are blue."))
        self.says("never use red buttons again")
        self.tool("Edit", file_path="/me/notes/rules.md")
        self.assertIsNone(self.stop("The buttons are blue."))
        self.says("Read this text: " + "always use blue. " * 300)
        self.assertIsNone(self.stop("Yes."), "a long pasted text is no rule of the user")
        self.says("do you always use blue?")
        self.assertIsNone(self.stop("Yes."))

    def test_only_a_place_for_rules_counts_as_saved(self):
        for path, saved in (("C:/Claude/site/page.css", False), ("C:/Claude/site/README.md", False), ("C:/Users/you/.claude/projects/x/memory/blue.md", True), ("C:/me/CLAUDE.md", True)):
            with self.subTest(path):
                self.config(ignore=["/.claude/projects/"], off=[p.stem for p in (SKILL / "checks").glob("*.py") if p.stem != "remember"])
                self.says("never use red buttons again, " + path)
                self.tool("Edit", file_path=path)
                (self.assertIsNone if saved else self.assertIsNotNone)(self.stop("The buttons are blue."))

    def test_a_path_with_spaces_in_a_command(self):
        for path, saved in (("C:/me/notes/My README.md", False), ("C:/me/notes/My colours.md", True)):
            with self.subTest(path):
                self.only("remember")
                self.says("never use red buttons again, " + path)
                self.tool("Bash", command='python write.py "%s"' % path)
                (self.assertIsNone if saved else self.assertIsNotNone)(self.stop("The buttons are blue."))

    def test_something_that_runs_needs_a_time(self):
        self.only("how_long")
        self.says("Render it.")
        self.assertIsNone(self.stop("It renders, about 5 minutes left.", background_tasks=[{"id": "1"}]))
        self.assertIn("how long", self.stop("It is rendering.", background_tasks=[{"id": "1"}]))
        self.assertIsNone(self.stop("It is rendering.", background_tasks=[{"id": "1"}]), "once for each message")

    def test_steps_that_the_ai_could_do(self):
        self.only("do_it_yourself")
        steps = "Two things are left:\n1. Open the settings page.\n2. Click Save."
        self.says("Set it up.")
        self.assertIn("steps to do by hand", self.stop(steps))
        self.assertIsNone(self.stop(steps + " It asks for your password."))
        self.says("How do I set it up?")
        self.assertIsNone(self.stop(steps))

    def test_machine_made_words(self):
        self.only("plain_words")
        self.assertIsNone(self.stop("It gives a seamless start " + chr(0x2014) + " done."), "the answer in the chat is never sent back for its words")
        self.tool("Write", file_path="/site/index.html", content='<p class="seamless">Unleash your day</p>')
        found = self.stop("The page is in.")
        self.assertIn("index.html («Unleash»)", found)

    def test_a_project_cannot_bring_its_own_measuring_program(self):
        self.only("even_layout")
        (self.home / "cloned/.claude/skills/attention-to-detail").mkdir(parents=True)
        for f in ("SKILL.md", "look.py"):
            (self.home / "cloned/.claude/skills/attention-to-detail" / f).write_text("x", encoding="utf-8")
        for mine in (False, True):
            if mine:
                (self.skill("attention-to-detail") / "look.py").write_text("x", encoding="utf-8")
            self.tool("Edit", file_path="/site/page.css")
            said = self.stop(REPORT, cwd=str(self.home / "cloned"))
            self.assertIn("did not measure", said)
            self.assertNotIn("cloned", said)
            self.assertEqual("look.py" in said, mine)

    def test_instructions_need_a_fresh_reader(self):
        self.only("skill_trial")
        self.tool("Write", file_path="/x/skills/a/SKILL.md", content="word " * 100)
        self.assertIn("a/SKILL.md", self.stop(REPORT))
        self.tool("Agent", prompt="try it")
        self.assertIsNone(self.stop(REPORT))

    def test_a_project_gets_a_map_of_its_features(self):
        self.only("feature_map")
        self.env["AUTO_CHECK_TEMPORARY"] = "(?!)"
        (self.home / "site/.git").mkdir(parents=True)
        self.tool("Edit", file_path=(self.home / "site/page.html").as_posix())
        self.assertIn("no map of its features", self.stop(REPORT))
        self.assertIsNone(self.stop(REPORT), "asks once in a few days")

    def test_all_findings_come_in_one_list(self):
        self.tool("Edit", file_path="/site/page.css")
        said = self.stop(REPORT)
        self.assertTrue(said.startswith("Before you end this turn:\n1. "))
        self.assertIsNone(self.stop(REPORT, stop_hook_active=True))


@unittest.skipUnless(importlib.util.find_spec("cv2") and FFMPEG, "needs opencv and ffmpeg")
class VideoTest(Case):
    def video(self, name, every, soft=True):
        """A box that crosses the picture in 1.5 seconds and is drawn again only on every n-th frame."""
        import cv2
        import numpy as np
        path = self.home / name
        out = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), 60, (270, 338))
        for i in range(120):
            t = min(1, i // every * every / 90)
            t = t * t * (3 - 2 * t) if soft else min(1, max(0, i - 30) / 20)
            y, im = round(20 + 200 * t), np.full((338, 270, 3), 235, np.uint8)
            im[y:y + 90, 70:200] = (90, 140, 40)
            im[y + 20:y + 60, 90:140] = (30, 30, 200)
            out.write(im)
        out.release()
        return path.as_posix()

    def sends(self, path):
        chat = (self.home / "chat.jsonl").as_posix()
        r = self.send("claude", {"hook_event_name": "PreToolUse", "session_id": "s", "tool_name": "SendUserFile", "tool_input": {"files": [path]}, "transcript_path": chat})
        self.assertEqual(r.returncode, 2 if r.stderr else 0)
        return r.stderr

    def checks(self, path):
        r = self.python(SKILL / "video_check.py", path)
        return r.returncode, r.stdout

    def setUp(self):
        super().setUp()
        self.config(ffmpeg=FFMPEG, off=[p.stem for p in (SKILL / "checks").glob("*.py") if p.stem != "watch_video"])

    def test_choppy_movement_is_found_and_not_sent(self):
        path = self.video("choppy.mp4", 8)
        self.assertIn("was not checked", self.sends(path))
        code, said = self.checks(path)
        self.assertEqual(code, 1)
        self.assertRegex(said, r"FAIL .*choppy: something moves at only [78] pictures a second")
        self.assertIn("open findings", self.sends(path))

    def test_a_move_that_starts_at_full_speed_is_found(self):
        code, said = self.checks(self.video("hard.mp4", 1, soft=False))
        self.assertEqual(code, 1)
        self.assertIn("starts at full speed", said)

    def test_smooth_movement_goes_out_after_the_sheets_were_opened(self):
        (self.home / "chat.jsonl").write_text("", encoding="utf-8")
        path = self.video("smooth.mp4", 1)
        code, said = self.checks(path)
        self.assertEqual((code, "FAIL" in said), (0, False), said)
        self.assertIn("did not look at", self.sends(path))
        sheets = [line.strip() for line in said.splitlines() if line.strip().endswith(".jpg")]
        (self.home / "chat.jsonl").write_text("".join(json.dumps({"name": "Write", "input": {"file_path": s}}) + "\n" for s in sheets), encoding="utf-8")
        self.assertIn("did not look at", self.sends(path))
        opened = "".join(json.dumps({"id": "r%d" % i, "name": "Read", "input": {"file_path": s}}) + "\n" for i, s in enumerate(sheets))
        (self.home / "chat.jsonl").write_text(opened + json.dumps({"tool_use_id": "r0", "is_error": True}) + "\n", encoding="utf-8")
        self.assertIn("did not look at 1 of", self.sends(path), "a sheet that did not open was not seen")
        (self.home / "chat.jsonl").write_text(opened + json.dumps({"picture": "A" * 13_000_000}) + "\n", encoding="utf-8")
        self.assertEqual(self.sends(path), "")

    def test_choppy_movement_goes_out_when_the_user_asked_for_it(self):
        path, chat = self.video("stop-motion.mp4", 8), self.home / "chat.jsonl"
        words = "make it look like stop motion"

        def check(*asked):
            r = self.python(SKILL / "video_check.py", path, *asked)
            return r.returncode, [line.strip() for line in r.stdout.splitlines() if line.strip().endswith(".jpg")]

        def typed(*lines):
            opened = [{"name": "Read", "input": {"file_path": s}} for s in sheets]
            chat.write_text("".join(json.dumps(x, separators=(",", ":")) + "\n" for x in (*lines, *opened)), encoding="utf-8")

        self.assertNotEqual(check("--asked", "yes")[0], 0)
        self.assertEqual(check("--asked", "5-9=" + words)[0], 1)  # asked for in another part
        code, sheets = check("--asked", words)
        self.assertEqual(code, 0)
        human = {"kind": "human"}
        typed({"type": "user", "origin": human, "message": {"content": "Why is it so slow?"}}, {"type": "user", "isMeta": True, "origin": {"kind": "peer"}, "message": {"content": words}})
        self.assertIn("not asked for in any message of the user", self.sends(path))
        self.assertNotEqual(check("--asked", ".............")[0], 0)
        typed({"type": "user", "origin": human, "message": {"content": "No, do not make it look like stop motion."}})
        self.assertIn("not asked for in any message of the user", self.sends(path))
        for line in ({"type": "user", "origin": human, "message": {"content": "ok, Make it look like\nstop motion!"}}, {"type": "user", "message": {"content": [{"type": "text", "text": words}]}},
                     {"type": "attachment", "attachment": {"type": "queued_command", "prompt": words, "origin": human}}):
            with self.subTest(line):
                typed(line)
                self.assertEqual(self.sends(path), "")

    def test_words_that_ask_for_it_and_words_that_do_not(self):
        import importlib
        with unittest.mock.patch.object(sys, "path", [str(SKILL), str(SKILL / "checks"), *sys.path]):
            wished = importlib.import_module("watch_video").wished
        for message, wanted in (("Do not make it look like stop motion.", False), ("I don't want any of that stop motion look", False), ("stop motion olmasın", False),
                                ("Not smooth, make it stop motion", True), ("don't make it smooth but stop motion", True), ("yes, what if I want a stop\nmotion look, fix that too", True),
                                ("not only smooth stop motion", True), ("motion stop", False)):
            with self.subTest(message):
                self.assertEqual(wished("Stop motion", message), wanted)
        for whole in ("Do not make it look like stop motion.", "stop motion olmasın"):
            with self.subTest(whole):
                self.assertFalse(wished(whole, whole))

    def test_a_delivery_and_an_upload_count_without_the_word_done(self):
        path = self.video("cut.mp4", 1)
        self.assertIn("cut.mp4 was not checked", self.stop("Here is [your video](cut.mp4).", cwd=str(self.home)) or "")
        self.assertIsNone(self.stop("The old one is [this](cut.mp4). Shall I change it?", cwd=str(self.home)))
        def shell(command):
            r = self.send("claude", {"hook_event_name": "PreToolUse", "session_id": "s", "tool_name": "Bash", "cwd": str(self.home), "tool_input": {"command": command}})
            return r.returncode
        for command in ("curl -F file=@cut.mp4 https://example.com/up", 'curl -F "file=@cut.mp4" https://example.com/up', "curl --data-binary '@cut.mp4' https://example.com/up", "curl -T '%s' https://example.com/up" % path, "gh release upload v1 cut.mp4"):
            with self.subTest(command):
                self.assertEqual(shell(command), 2)
        (self.home / "exports").mkdir()
        os.replace(self.home / "cut.mp4", self.home / "exports/cut.mp4")
        self.assertEqual(shell("cd exports && gh release upload v1 cut.mp4"), 2)
        for command in ("curl -L -o cut.mp4 https://example.com/cut.mp4", "ffmpeg -i cut.mp4 out.mp4", "ls cut.mp4"):
            with self.subTest(command):
                self.assertEqual(shell(command), 0)

    def flashing(self, name, light, part=3):
        """A black picture with a square, a ninth of it or more, whose light at every frame comes from the function."""
        import cv2
        import numpy as np
        out = cv2.VideoWriter(str(self.home / name), cv2.VideoWriter_fourcc(*"mp4v"), 60, (270, 338))
        for i in range(120):
            im = np.zeros((338, 270, 3), np.uint8)
            im[100:100 + round(338 / part), 90:90 + round(270 / part)] = light(i)
            out.write(im)
        out.release()
        return (self.home / name).as_posix()

    def test_flashes_in_a_part_of_the_picture_are_found_and_a_fade_is_not_one(self):
        import numpy as np
        blink = lambda i: 255 if i // 6 % 2 else 0
        self.assertIn("LOOK 0.00-1.98 s: flashes", self.checks(self.flashing("small.mp4", blink))[1])
        self.assertIn("FAIL 0.00-1.98 s: flashes", self.checks(self.flashing("large.mp4", blink, part=1.5))[1])
        self.assertNotIn("flashes", self.checks(self.flashing("steps.mp4", lambda i: min(250, i // 6 * 50)))[1])
        bars = lambda i: (np.arange(90) + i * 3)[None, :, None] // 15 % 2 * 255  # stripes that move past
        self.assertNotIn("flashes", self.checks(self.flashing("bars.mp4", bars))[1])

    def test_a_name_that_no_shell_reads_safely(self):
        path = self.video("it's $x.mp4", 1)
        said = self.stop("Fixed. [film](<%s>)" % Path(path).name, cwd=str(self.home))
        self.assertIn("plain letters", said)
        self.assertNotIn("python", said)

    def test_a_file_that_cannot_be_measured_gets_no_report(self):
        path, cut, uneven = self.video("whole.mp4", 1), self.home / "cut.avi", self.home / "uneven.mp4"
        run = lambda *a: subprocess.run([FFMPEG, "-y", "-loglevel", "error", "-i", path, *a], check=True)
        run("-c:v", "mjpeg", str(cut))
        cut.write_bytes(cut.read_bytes()[:cut.stat().st_size // 2])
        run("-vf", "select='not(between(n,40,60))'", "-fps_mode", "vfr", str(uneven))
        import cv2
        two = self.home / "two.mp4"  # each part has one rate, and together they are 30 a second
        frames = int(cv2.VideoCapture(str(path)).get(cv2.CAP_PROP_FRAME_COUNT))
        half = frames // 2
        run("-vf", "setpts='if(lt(N,%d),N/36,%d/36+(N-%d)/90)/TB'" % (half, half, half), "-fps_mode", "vfr", "-video_track_timescale", "90000", str(two))
        for file in (cut, uneven, two):
            with self.subTest(file.name):
                r = self.python(SKILL / "video_check.py", file)
                self.assertNotEqual(r.returncode, 0)
                self.assertRegex(r.stderr, "can be read|not always the same|cannot open")
        self.assertFalse(list((self.home / ".auto-check").glob("videos/*/report.json")))

    def test_frame_times_that_never_move_are_refused(self):
        import cv2
        import numpy as np
        import video_check

        picture = np.zeros((8, 8, 3), np.uint8)

        class Film:
            def __init__(self, step):
                self.step, self.left, self.n = step, 6, 0

            def isOpened(self):
                return True

            def get(self, prop):
                if prop == cv2.CAP_PROP_FPS:
                    return 30.0
                if prop == cv2.CAP_PROP_FRAME_COUNT:
                    return 6
                if prop == cv2.CAP_PROP_POS_MSEC:
                    return self.n * self.step
                return 0.0

            def read(self):
                if not self.left:
                    return False, None
                self.left -= 1
                self.n += 1
                return True, picture.copy()

        with self.subTest("stuck"):
            with unittest.mock.patch.object(video_check.cv2, "VideoCapture", return_value=Film(0)):
                with self.assertRaises(SystemExit) as caught:
                    video_check.frames("stuck.mp4")
            self.assertIn("not always the same", str(caught.exception.code))
        with self.subTest("steady"):
            with unittest.mock.patch.object(video_check.cv2, "VideoCapture", return_value=Film(1000 / 30)):
                fps, frames = video_check.frames("steady.mp4")
            self.assertEqual((fps, len(frames)), (30.0, 6))

    def test_a_link_in_the_answer_counts_from_the_working_folder(self):
        self.video("my film.mp4", 8)
        for link in ("my%20film.mp4", "<my film.mp4>"):
            with self.subTest(link):
                self.assertIn("my film.mp4 was not checked", self.stop("Done. Here it is: [film](%s)" % link, cwd=str(self.home)) or "")
        self.assertIsNone(self.stop("Done. It is on [the site](https://example.com/my.mp4).", cwd=str(self.home)))

    def test_only_videos_of_this_turn_count(self):
        chat, old, new = self.home / "chat.jsonl", self.video("old.mp4", 8), self.video("new.mp4", 8)

        def sent(path):
            with open(chat, "a", encoding="utf-8") as f:
                f.write(json.dumps({"type": "tool_use", "name": "SendUserFile", "input": {"files": [path]}}) + "\n")

        def ends(**more):
            return self.stop("Nothing new.", transcript_path=chat.as_posix(), **more) or ""

        sent(old)
        self.assertEqual(ends(), "")  # the first turn it sees, in a chat that is older than it
        self.says("send it", transcript_path=chat.as_posix())
        sent(old)
        self.assertIn("old.mp4 was not checked", ends())
        self.assertEqual(ends(stop_hook_active=True), "")
        self.assertEqual(ends(), "")  # started by another chat, so there is no message of the user
        sent(new)
        said = ends()
        self.assertIn("new.mp4 was not checked", said)
        self.assertNotIn("old.mp4", said)


class ToolsTest(Case):
    def test_each_tool_gets_its_own_answer(self):
        record = self.home / "chat.jsonl"
        record.write_text("\n".join(json.dumps(x) for x in (
            {"source": "MODEL", "type": "PLANNER_RESPONSE", "content": "Old."}, {"type": "USER_INPUT", "content": "go"},
            {"source": "MODEL", "type": "PLANNER_RESPONSE", "content": GOES_ON})), encoding="utf-8")
        for ai, event, key, word in (
                ("codex", {"hook_event_name": "Stop", "last_assistant_message": GOES_ON}, "decision", "block"),
                ("gemini", {"hook_event_name": "AfterAgent", "prompt_response": GOES_ON}, "decision", "deny"),
                ("antigravity", {"hookEventName": "Stop", "transcriptPath": str(record), "fullyIdle": True}, "decision", "continue"),
                ("opencode", {"hook_event_name": "Stop", "last_assistant_message": GOES_ON}, "reason", None)):
            with self.subTest(ai):
                r = self.send(ai, event)
                self.assertEqual((r.returncode, r.stderr), (0, ""))
                said = json.loads(r.stdout)
                self.assertIn("still to do", said["reason"])
                if word:
                    self.assertEqual(said[key], word)

    def test_edits_of_every_tool_count(self):
        (self.home / "chat").write_text(json.dumps({"source": "MODEL", "type": "PLANNER_RESPONSE", "content": REPORT}), encoding="utf-8")
        patch = "*** Begin Patch\n*** Update File: site/page.css\n@@\n-a\n+b\n*** End Patch"
        for ai, before, after in (
                ("codex", {"hook_event_name": "PreToolUse", "session_id": "c", "tool_name": "apply_patch", "tool_input": {"command": patch}},
                 {"hook_event_name": "Stop", "session_id": "c", "last_assistant_message": REPORT}),
                ("gemini", {"hook_event_name": "BeforeTool", "session_id": "g", "tool_name": "write_file", "tool_input": {"file_path": "/site/page.css", "content": "a"}},
                 {"hook_event_name": "AfterAgent", "session_id": "g", "prompt_response": REPORT}),
                ("antigravity", {"hookEventName": "PreToolUse", "conversationId": "a", "toolCall": {"name": "write_file", "args": {"TargetFile": "/site/page.css", "CodeContent": "a"}}},
                 {"hookEventName": "Stop", "conversationId": "a", "transcriptPath": str(self.home / "chat"), "fullyIdle": True}),
                ("opencode", {"hook_event_name": "PreToolUse", "session_id": "o", "tool_name": "edit", "tool_input": {"filePath": "/site/page.css"}},
                 {"hook_event_name": "Stop", "session_id": "o", "last_assistant_message": REPORT})):
            with self.subTest(ai):
                self.send(ai, before)
                self.assertIn("page.css", json.loads(self.send(ai, after).stdout)["reason"])

    def test_a_mistake_in_here_never_stands_in_the_way(self):
        for ai, out in (("claude", ""), ("antigravity", "{}")):
            r = self.python(SKILL / "auto_check.py", ai, given="not json")
            self.assertEqual((r.returncode, r.stdout, r.stderr), (0, out, ""))


class ScriptsTest(Case):
    def run_with(self, *scripts, ai="claude", command="ls"):
        self.config(scripts=[{"when": "before_tool", "tools": "Bash|PowerShell", "run": s} for s in scripts])
        name = "Bash" if ai != "gemini" else "run_shell_command"
        return self.send(ai, {"hook_event_name": "PreToolUse" if ai != "gemini" else "BeforeTool", "session_id": "s", "tool_name": name, "tool_input": {"command": command}})

    def test_a_script_can_block_in_both_ways_and_for_every_tool(self):
        loud = self.script("loud.py", "import json, sys\nd = json.loads(sys.stdin.buffer.read())\nif 'ş' in d['tool_input']['command']:\n"
                                      "    sys.stderr.write('no ' + d['tool_name'])\n    sys.exit(2)\n")
        quiet = self.script("quiet.py", "import json\nprint(json.dumps({'hookSpecificOutput': {'permissionDecision': 'deny', 'permissionDecisionReason': 'nope'}}))")
        for ai in ("claude", "codex", "gemini"):
            with self.subTest(ai):
                r = self.run_with(loud, ai=ai, command="echo ş")
                self.assertEqual((r.returncode, r.stderr), (2, "no Bash"))
                self.assertEqual(self.run_with(loud, ai=ai).returncode, 0)
        r = self.run_with(quiet)
        self.assertEqual((r.returncode, r.stderr), (2, "nope"))

    def test_answers_of_two_scripts_reach_the_ai_as_one(self):
        said = lambda n: self.script(n + ".py", "import json\nprint(json.dumps({'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'additionalContext': '%s'}}))" % n)
        r = self.run_with(said("one"), said("two"))
        self.assertEqual((r.returncode, json.loads(r.stdout)["hookSpecificOutput"]), (0, {"hookEventName": "PreToolUse", "additionalContext": "one\ntwo"}))

    def test_a_script_that_wants_the_user_asked_wins_over_one_that_allows(self):
        said = lambda n: self.script(n + ".py", "import json\nprint(json.dumps({'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'permissionDecision': '%s'}}))" % n)
        odd = self.script("odd.py", "import json; print(json.dumps({'hookSpecificOutput': 'hello'}))")
        for order in (("allow", "ask"), ("ask", "allow")):
            with self.subTest(order):
                r = self.run_with(*map(said, order), odd)
                self.assertEqual(json.loads(r.stdout)["hookSpecificOutput"]["permissionDecision"], "ask", r.stderr)

    def test_answers_to_a_message_stay_one_answer(self):
        said = lambda n: self.script(n + ".py", "import json\nprint(json.dumps({'hookSpecificOutput': {'hookEventName': 'UserPromptSubmit', 'additionalContext': '%s'}}))" % n)
        self.config(scripts=[{"when": "prompt", "run": s} for s in (said("one"), said("two"), self.script("three.py", "print('three')"))])
        self.assertEqual(json.loads(self.says("hello"))["hookSpecificOutput"], {"hookEventName": "UserPromptSubmit", "additionalContext": "one\ntwo\n\nthree"})
        self.config(scripts=[{"when": "prompt", "run": self.script("three.py", "print('three')")}])
        self.assertEqual(self.says("hello"), "three")

    def test_a_crash_is_reported_and_does_not_block(self):
        r = self.run_with(self.script("bad.py", "1/0"), self.script("fine.py", "pass"))
        self.assertEqual(r.returncode, 1)
        self.assertIn("ZeroDivisionError", r.stderr)

    def test_scripts_do_not_see_each_other(self):
        for name in "ab":
            (self.home / name).mkdir()
            (self.home / name / "shared.py").write_text(f"NAME = '{name}'", encoding="utf-8")
            (self.home / name / "hook.py").write_text(
                "import os, sys\nsys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))\nimport shared\n"
                f"if shared.NAME != '{name}':\n    print(shared.NAME, file=sys.stderr)\n    sys.exit(2)\n", encoding="utf-8")
        r = self.run_with(*[(self.home / n / "hook.py").as_posix() for n in "ab"])
        self.assertEqual((r.returncode, r.stderr), (0, ""))


class InstallTest(Case):
    def test_refuse_custom_plugin_or_entry_before_any_write(self):
        for tool, file, raw in [
                ("opencode", ".config/opencode/plugins/auto-check/index.js", "// my plugin"),
                ("antigravity", ".gemini/config/hooks.json", '{"auto-check":{"local":true}}')]:
            path = self.home / file
            path.parent.mkdir(parents=True)
            path.write_text(raw, encoding="utf-8")
            for args in ([], ["--remove"]):
                self.assertNotEqual(self.python(SKILL / "install.py", "codex", tool, *args, "--write").returncode, 0)
                self.assertEqual(path.read_text(encoding="utf-8"), raw)
                self.assertFalse((self.home / ".codex/hooks.json").exists())

    def test_custom_profiles(self):
        self.env.update(CODEX_HOME=str(self.home / "code"), CLAUDE_CONFIG_DIR=str(self.home / "cc"))
        self.install("claude", "codex", "--write")
        self.assertTrue((self.home / "code/hooks.json").exists())
        self.assertTrue((self.home / "cc/settings.json").exists())
        self.assertFalse((self.home / ".codex").exists())
        self.assertFalse((self.home / ".claude").exists())

    def test_missing_files_are_offered_without_replacing_edits(self):
        folder = self.home / ".agents/skills/auto-check"
        folder.mkdir(parents=True)
        self.assertIn("Missing file:", self.install("codex", "--skills"))
        self.assertFalse((self.home / ".codex").exists())
        (folder / "SKILL.md").write_text("local", encoding="utf-8")
        self.install("codex", "--skills", "--repair", "--write")
        self.assertEqual((folder / "SKILL.md").read_text(encoding="utf-8"), "local")
        self.assertTrue((folder / "jobs.json").is_file())

    def test_escaped_import(self):
        self.only("new_rules")
        folder = self.home / ".claude"
        folder.mkdir()
        (folder / "My Brain").mkdir()
        (folder / "CLAUDE.md").write_text(r"@My\ Brain/START.md", encoding="utf-8")
        imported = folder / "My Brain/START.md"
        imported.write_text("Old", encoding="utf-8")
        self.says("hi")
        imported.write_text("New instruction", encoding="utf-8")
        self.assertIn("New instruction", self.says("again"))

    def test_hook_patterns(self):
        self.config(scripts=[{"when": "before_tool", "run": self.script("gate.py", "pass"), "tools": "mcp__(read|edit)"}])
        self.install("claude", "--write")
        matcher = self.settings(".claude/settings.json")["hooks"]["PreToolUse"][0]["matcher"]
        self.assertRegex("mcp__read", matcher)
        self.assertRegex("mcp__edit", matcher)

    def test_start_matcher(self):
        path = self.home / ".claude/settings.json"
        path.parent.mkdir()
        script = self.script("start.py", "pass")
        group = {"matcher": "resume", "hooks": [{"type": "command", "command": f'python "{script}"'}]}
        path.write_text(json.dumps({"hooks": {"SessionStart": [group]}}), encoding="utf-8")
        self.install("claude", "--adopt", "--write")
        self.assertIn(group, self.settings(".claude/settings.json")["hooks"]["SessionStart"])

    def install(self, *args):
        r = self.python(SKILL / "install.py", *args)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout

    def settings(self, name):
        return json.loads((self.home / name).read_text(encoding="utf-8"))

    def test_a_neighbouring_hook_survives(self):
        path = self.home / ".claude/settings.json"
        path.parent.mkdir()
        hook = {"command": "python " + (self.home / ".auto-check/app-extra/check.py").as_posix()}
        before = {"hooks": {"Stop": [{"hooks": [hook]}]}}
        path.write_text(json.dumps(before), encoding="utf-8")
        self.install("claude", "--write")
        self.install("claude", "--remove", "--write")
        self.assertEqual(self.settings(".claude/settings.json"), before)

    def test_an_existing_script_still_goes_back(self):
        script = self.script("gate.py", "pass")
        self.config(scripts=[{"when": "stop", "run": script, "ai": ["claude"]}])
        path = self.home / ".claude/settings.json"
        path.parent.mkdir()
        before = {"hooks": {"Stop": [{"hooks": [{"type": "command", "command": f'python "{script}"'}]}]}}
        path.write_text(json.dumps(before), encoding="utf-8")
        self.install("claude", "--adopt", "--write")
        self.install("claude", "--remove", "--write")
        self.assertEqual(self.settings(".claude/settings.json"), before)

    def test_a_hook_can_import_its_neighbour(self):
        self.script("gate_reason.py", "reason = 'wait'")
        script = self.script("gate.py", "import sys, gate_reason\nsys.stderr.write(gate_reason.reason)\nsys.exit(2)")
        self.config(scripts=[{"when": "before_tool", "run": script}])
        r = self.send("claude", {"hook_event_name": "PreToolUse", "tool_name": "Read"})
        self.assertEqual((r.returncode, r.stderr), (2, "wait"))

    def test_every_tool_in_and_out_again(self):
        mine = {"model": "x", "hooks": {"Stop": [{"hooks": [{"type": "command", "command": "mine"}]}]}}
        for folder in (".claude", ".codex", ".gemini/antigravity-cli", ".config/opencode"):
            (self.home / folder).mkdir(parents=True)
        for name in (".claude/settings.json", ".gemini/settings.json"):
            (self.home / name).write_text(json.dumps(mine, indent=2) + "\n", encoding="utf-8")
        self.assertIn("Nothing was changed", self.install())
        self.assertFalse((self.home / ".auto-check").exists())
        for _ in range(2):
            self.assertIn("/hooks", self.install("--write"))
        self.assertEqual(len(self.settings(".claude/settings.json")["hooks"]["Stop"]), 2)
        self.assertEqual(set(self.settings(".codex/hooks.json")["hooks"]), {"PreToolUse", "UserPromptSubmit", "Stop"})
        self.assertEqual(set(self.settings(".gemini/settings.json")["hooks"]), {"BeforeTool", "BeforeAgent", "AfterAgent", "Stop"})
        self.assertEqual(set(self.settings(".gemini/config/hooks.json")["auto-check"]), {"PreToolUse", "PreInvocation", "Stop"})
        plugin = (self.home / ".config/opencode/plugins/auto-check/index.js").read_text(encoding="utf-8")
        self.assertNotIn("__P", plugin)
        self.assertTrue((self.home / ".auto-check/app/checks/try_it.py").exists())
        self.install("--remove", "--write")
        self.assertEqual(self.settings(".claude/settings.json"), mine)
        self.assertEqual(self.settings(".gemini/settings.json"), mine)
        for gone in (".codex/hooks.json", ".gemini/config/hooks.json", ".config/opencode/plugins/auto-check/index.js"):
            self.assertFalse((self.home / gone).exists(), gone)

    @unittest.skipUnless(os.name == "nt", "only cmd looks into the open folder first")
    def test_a_program_in_the_project_is_not_started_instead_of_python(self):
        (self.home / ".codex").mkdir()
        self.install("codex", "--write")
        run = self.settings(".codex/hooks.json")["hooks"]["Stop"][0]["hooks"][0]["command"]
        (self.home / "python.exe").write_bytes(Path(os.environ["SystemRoot"], "System32/whoami.exe").read_bytes())
        env = {k: v for k, v in self.env.items() if k.lower() != "nodefaultcurrentdirectoryinexepath"}
        r = subprocess.run("cmd /c " + run, cwd=self.home, env=env, input=json.dumps({"hook_event_name": "Stop", "session_id": "s", "last_assistant_message": GOES_ON}), capture_output=True, text=True)
        self.assertIn("still to do", r.stdout, r.stderr)

    @unittest.skipUnless(os.name == "nt", "only Windows")
    def test_python_in_a_folder_with_a_space(self):
        import install
        with unittest.mock.patch.object(install, "without_spaces", lambda p: "C:/Program Files/Python/python.exe"):
            with unittest.mock.patch.dict(os.environ, SystemRoot=str(self.home)):
                self.assertIsNone(install.python_for("codex"))
                (self.home / "py.exe").write_bytes(b"")
                self.assertEqual(install.python_for("codex"), (self.home / "py.exe").as_posix())

    def test_links_are_not_copied_with_a_skill(self):
        import install
        with unittest.mock.patch.object(install.os.path, "islink", lambda p: p.endswith("big")):
            self.assertEqual(install.left_out("x", ["SKILL.md", "big", "tests"]), {"big", "tests"})

    def test_a_script_that_another_tool_has_is_still_taken_over(self):
        script = self.script("gate.py", "pass")
        hook = {"type": "command", "command": "python " + script}
        self.config(scripts=[{"when": "before_tool", "run": script, "tools": "Read", "ai": ["codex"]}])
        (self.home / ".claude").mkdir()
        before = {"hooks": {"PreToolUse": [{"matcher": "Read", "hooks": [hook]}]}}
        (self.home / ".claude/settings.json").write_text(json.dumps(before), encoding="utf-8")
        self.install("claude", "--adopt", "--write")
        self.assertEqual([s["ai"] for s in self.settings(".auto-check/config.json")["scripts"]], [["codex"], ["claude"]])
        self.install("claude", "--remove", "--write")
        self.assertEqual(self.settings(".claude/settings.json"), before)

    def test_scripts_are_not_lost_when_the_settings_cannot_be_written(self):
        script = self.script("gate.py", "pass")
        hook = {"type": "command", "command": "python " + script}
        (self.home / ".claude").mkdir(exist_ok=True)
        (self.home / ".claude/settings.json").write_text(json.dumps({"hooks": {"PreToolUse": [{"matcher": "Read", "hooks": [hook]}]}}), encoding="utf-8")
        self.install("claude", "--adopt", "--write")
        blocked = self.home / ".claude/settings.json.part"
        blocked.mkdir()
        self.assertNotEqual(self.python(SKILL / "install.py", "claude", "--remove", "--write").returncode, 0)
        blocked.rmdir()
        self.install("claude", "--remove", "--write")
        self.assertIn(hook["command"], json.dumps(self.settings(".claude/settings.json")))

    def test_skills_go_where_they_are_missing(self):
        for folder in (".claude", ".codex"):
            (self.home / folder).mkdir()
        self.skill("swarm")
        self.skill("crew")
        others = ["afk-mode", "is-it-stuck", "handoff", "persona-test", "attention-to-detail"]
        said = self.install("--skills", "--write", "--without", *others, "ask-the-crew")
        self.assertEqual((self.home / ".claude/skills/swarm/SKILL.md").read_text(encoding="utf-8"), "x", "what is there stays")
        for folder in (".claude", ".agents"):
            self.assertTrue((self.home / folder / "skills/commit-scan/scan.py").exists(), said)
        self.assertGreater(len((self.home / ".agents/skills/swarm/SKILL.md").read_text(encoding="utf-8")), 100)
        said = self.install("--skills", "--without", *others)
        self.assertIn(".claude/skills: would add none", said, "crew does the job of ask-the-crew")
        self.assertIn(".agents/skills: would add ask-the-crew", said)

    def test_existing_scripts_move_in_and_back(self):
        script = self.script("gate.py", "import sys\nsys.stderr.write('gate')\nsys.exit(2)\n")
        plain = {"type": "command", "command": f"python -I -X utf8 {script} --hook"}
        other = {"type": "command", "command": "node other.js"}
        before = {"hooks": {"PreToolUse": [{"matcher": "Read", "hooks": [plain, other]}], "SessionStart": [{"hooks": [plain]}]}}
        (self.home / ".claude").mkdir()
        (self.home / ".claude/settings.json").write_text(json.dumps(before), encoding="utf-8")
        for _ in range(2):
            self.install("claude", "--adopt", "--write")
        now = self.settings(".claude/settings.json")
        near = {"type": "command", "command": "python hooks/gate.py"}  # another file in every project
        now["hooks"]["PreToolUse"] += [{"matcher": "Read", "hooks": [near]}, {"matcher": "Read", "hooks": [{**plain, "command": plain["command"] + " --more"}]}]
        (self.home / "hooks").mkdir()
        shutil.copy(script, self.home / "hooks/gate.py")
        (self.home / ".claude/settings.json").write_text(json.dumps(now), encoding="utf-8")
        subprocess.run([sys.executable, "-X", "utf8", str(SKILL / "install.py"), "claude", "--adopt", "--write"], cwd=self.home, env=self.env, capture_output=True, check=True)
        text, kept = json.dumps(self.settings(".claude/settings.json")), self.settings(".auto-check/config.json")
        self.assertIn(near["command"], text)
        self.assertIn(["--hook", "--more"], [s.get("args") for s in kept["scripts"]])
        kept["scripts"] = [s for s in kept["scripts"] if "--more" not in s["args"]]
        (self.home / ".auto-check/config.json").write_text(json.dumps(kept), encoding="utf-8")
        (self.home / ".claude/settings.json").write_text(json.dumps(before), encoding="utf-8")
        self.install("claude", "--adopt", "--write")
        now = self.settings(".claude/settings.json")["hooks"]
        self.assertEqual([len(now[e]) for e in ("PreToolUse", "SessionStart", "Stop")], [2, 1, 1])
        self.assertEqual(now["PreToolUse"][0], {"matcher": "Read", "hooks": [other]})
        self.assertIn("Read", now["PreToolUse"][1]["matcher"])
        kept = json.loads((self.home / ".auto-check/config.json").read_text(encoding="utf-8"))["scripts"]
        self.assertEqual([(s["when"], s["args"]) for s in kept], [("before_tool", ["--hook"]), ("start", ["--hook"])])
        r = self.send("claude", {"hook_event_name": "PreToolUse", "session_id": "s", "tool_name": "Read", "tool_input": {}})
        self.assertEqual((r.returncode, r.stderr), (2, "gate"))
        self.install("claude", "--remove", "--write")
        after = self.settings(".claude/settings.json")["hooks"]
        self.assertEqual(sorted(h["command"] for g in after["PreToolUse"] for h in g["hooks"]), sorted([plain["command"], other["command"]]))
        self.assertEqual(after["SessionStart"], before["hooks"]["SessionStart"])
        self.assertEqual(after, before["hooks"])


if __name__ == "__main__":
    unittest.main()
