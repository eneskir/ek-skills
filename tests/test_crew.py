"""The crew asks in an empty folder with everything closed, counts votes fairly and says who is missing."""

import contextlib
import datetime
import io
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

import crew

# Plays a tool: it answers with what it was asked, where it runs and what it finds there.
PLAYER = r"""
import os, subprocess, sys, time
if os.environ.get("CREW_TEST") == "deaf": time.sleep(20)
asked = sys.stdin.read()
if "HELPER" in asked: subprocess.Popen([sys.executable, "-c", "import time; time.sleep(8)"])
if "LINES" in asked: sys.stdout.buffer.write(b"one\r\ntwo\r\n"); sys.exit()
if "SLEEP" in asked: time.sleep(30)
if "FAIL" in asked: sys.exit("limit reached")
if "WINNER?" in asked: print("WINNER: " + ("X" if "X: tea" in asked or "always X" in asked else "Y"))
else: print(os.listdir(os.getcwd()), asked)
"""


class CrewTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.player = self.folder / "player.py"
        self.player.write_text(PLAYER, encoding="utf-8")
        self.settings = self.folder / "crew.json"
        self.question = self.folder / "question.md"
        play = lambda program, model, question, empty: ([sys.executable, str(self.player)], question, {})
        for patch in (mock.patch.object(crew, "SETTINGS", self.settings), mock.patch.object(crew, "ASK", {"codex": play, "claude": play}),
                      mock.patch.object(crew, "find", lambda name: sys.executable)):
            patch.start()
            self.addCleanup(patch.stop)

    def run_crew(self, text, *given):
        self.question.write_bytes(text if isinstance(text, bytes) else text.encode("utf-8"))
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = crew.main([str(self.question), *given])
        return code, out.getvalue()

    def test_everyone_answers_from_an_empty_folder_and_the_answers_are_saved(self):
        code, said = self.run_crew("Which name, é?")
        self.assertEqual(code, 0)
        self.assertEqual(said.count("[] Which name, é?"), 2)
        self.assertIn("[] Which name, é?", (self.folder / "question-codex-1.md").read_text(encoding="utf-8"))

    def test_a_vote_that_follows_the_order_does_not_count(self):
        text = "WINNER?\nX: tea\nY: coffee\n"
        self.assertIn("codex: X\n", self.run_crew(text, "--swap")[1])
        self.assertIn("codex: undecided, it follows the order", self.run_crew("always X " + text, "--swap")[1])

    def test_only_a_chosen_letter_is_a_vote(self):
        for answer, letter in (("WINNER: Y", "Y"), ("**Winner:** x", "X"), ("WINNER: X or Y\nSorry. WINNER: Y", "Y"),
                               ("WINNER: X or Y", None), ("WINNER: X/Y (tie)", None), ("WINNER: X\nNo, WINNER: X/Y (tie)", None), ("WINNER: X and Y", None), ("WINNER: **X** & **Y**", None),
                               ("WINNER: X, because Y is dull", "X"), ("Both are fine", None), (None, None),
                               ("WINNER: Y\nWHY: Y is the clear winner. X could be anything.", "Y"), ("X is the winner", None)):
            with self.subTest(answer=answer):
                self.assertEqual(crew.vote(answer, 1), letter)
        self.assertEqual(crew.vote("WINNER: Y", 2), "X")

    def test_only_a_winner_is_a_vote(self):
        self.assertIsNone(crew.vote("RUNNER-UP: Y\nNONWINNER: X", 1))

    def test_swap_needs_both_lines(self):
        with self.assertRaises(SystemExit):
            self.run_crew("X: tea\n", "--swap")

    def test_no_answer_is_said_with_its_reason(self):
        code, said = self.run_crew("FAIL")
        self.assertEqual(code, 1)
        self.assertEqual(said.count("NO ANSWER: exit 1: limit reached"), 2)
        self.assertFalse((self.folder / "question-codex-1.md").exists())
        self.run_crew("Which name?")
        self.run_crew("FAIL")  # the answer from before must not pass for a new one
        self.assertIn("NO ANSWER", (self.folder / "question-codex-1.md").read_text(encoding="utf-8"))

    def test_a_tool_that_hangs_is_stopped(self):
        self.assertIn("NO ANSWER: no answer in 1 s", self.run_crew("SLEEP", "--only", "codex", "--limit", "1")[1])

    def test_a_tool_that_never_reads_a_long_question_is_stopped(self):
        start = time.monotonic()
        with mock.patch.dict(os.environ, CREW_TEST="deaf"):
            self.assertIn("NO ANSWER: no answer in 1 s", self.run_crew("long " * 40000, "--only", "codex", "--limit", "1")[1])
        self.assertLess(time.monotonic() - start, 15)

    def test_an_answer_does_not_wait_for_a_helper_left_behind(self):
        start = time.monotonic()
        self.assertIn("[] HELPER", self.run_crew("HELPER", "--only", "codex")[1])
        self.assertLess(time.monotonic() - start, 7)

    def test_an_answer_that_cannot_be_saved_does_not_hide_the_others(self):
        (self.folder / "question-codex-1.md").mkdir()
        code, said = self.run_crew("Which name?")
        self.assertEqual((code, said.count("[] Which name?"), said.count("NOT SAVED")), (0, 2, 1))

    def test_line_ends_are_saved_once(self):
        self.run_crew("LINES", "--only", "codex")
        self.assertEqual((self.folder / "question-codex-1.md").read_text(encoding="utf-8"), "one\ntwo\n")

    def test_a_question_as_windows_programs_save_it(self):
        text = "X: tea\r\nY: coffee\r\nWINNER?\r\n"
        self.assertIn("codex: X\n", self.run_crew(b"\xef\xbb\xbf" + text.encode("utf-8"), "--swap")[1])
        with self.assertRaisesRegex(SystemExit, "UTF-8"):
            self.run_crew(text.encode("utf-16"))
        with self.assertRaisesRegex(SystemExit, "gone.md"):
            crew.main([str(self.folder / "gone.md")])

    def test_a_limit_that_makes_no_sense_is_refused(self):
        for limit in ("0", "-5", "9999999"):
            with self.subTest(limit=limit), self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
                self.run_crew("Which name?", "--limit", limit)

    def test_who_is_away_missing_or_unwanted_is_not_asked(self):
        away = {"away": {"codex": "2027-01-31"}}
        self.assertEqual(list(crew.crew(away, today=datetime.date(2027, 1, 30))[0]), ["claude"])
        self.assertEqual(list(crew.crew(away, today=datetime.date(2027, 1, 31))[0]), ["codex", "claude"])
        self.assertEqual(list(crew.crew({}, without=["claude"])[0]), ["codex"])
        asked, left = crew.crew({"programs": {"codex": str(self.folder / "gone.exe")}})
        self.assertEqual((list(asked), left), (["claude"], ["codex: codex not found"]))

    def test_a_wrong_name_in_the_settings_is_refused(self):
        for given in ({"program": {}}, {"models": {"cloude": "x"}}, [], {"away": None}, {"models": {"claude": 5}},
                      {"away": {"codex": "31.01.2027"}}):
            self.settings.write_text(json.dumps(given), encoding="utf-8")
            with self.subTest(given=given), self.assertRaises(SystemExit):
                crew.settings()


class FindTest(unittest.TestCase):
    def test_a_program_in_the_current_folder_is_not_taken(self):
        name = "tool.exe" if os.name == "nt" else "tool"
        with tempfile.TemporaryDirectory() as here, tempfile.TemporaryDirectory() as there:
            for folder in (here, there):
                (Path(folder) / name).touch(mode=0o755)
            code = "import sys; sys.path.insert(0, sys.argv[1]); import crew; print(crew.find('tool'))"
            for path, found in ((there, str(Path(there) / name)), (os.pathsep.join([".", there]), str(Path(there) / name)), (".", "None")):
                with self.subTest(path=path):
                    run = subprocess.run([sys.executable, "-B", "-c", code, str(Path(crew.__file__).parent)], cwd=here,
                                         env={**os.environ, "PATH": path}, capture_output=True, text=True)
                    self.assertEqual(run.stdout.strip().lower(), found.lower(), run.stderr)


class LockTest(unittest.TestCase):
    def command(self, who):
        with tempfile.TemporaryDirectory() as folder:
            command, typed, env = crew.ASK[who]("tool", "model", "the question", Path(folder))
            files = {path.name: path.read_text(encoding="utf-8") for path in Path(folder).rglob("*.json")}
        return command, typed, env, files

    def test_every_tool_is_closed(self):
        command = self.command("claude")[0]
        self.assertEqual(command[command.index("--tools") + 1], "")
        self.assertTrue({"--safe-mode", "--strict-mcp-config"} <= set(command))
        command = self.command("codex")[0]
        self.assertEqual(command[command.index("-s") + 1], "read-only")
        self.assertTrue({"features.shell_tool=false", "features.unified_exec=false", 'web_search="disabled"'} <= set(command))
        command = self.command("gemini")[0]
        closed = json.loads(command[command.index("--settings") + 1])["permissions"]
        self.assertEqual(closed["allow"], [])
        self.assertTrue({"read_file(*)", "write_file(*)", "command(*)", "mcp(*)"} <= set(closed["deny"]))
        for who in ("deepseek", "hy4"):
            command, _, env, files = self.command(who)
            self.assertEqual(json.loads(files["opencode.json"])["permissions"], [{"action": "*", "resource": "*", "effect": "ask"}])
            self.assertIn("OPENCODE_CONFIG_DIR", env)
            self.assertNotIn("--auto", command)

    def test_only_codex_gets_attachments_and_its_tools_stay_closed(self):
        files = [Path("one.png"), Path("two.png")]
        with mock.patch.object(subprocess, "Popen", side_effect=OSError("stop")) as start:
            for who in crew.ASK:
                crew.ask(who, "tool", "model", "question", 5, files)
        self.assertEqual(start.call_count, 1)
        command = start.call_args.args[0]
        self.assertEqual(command[-5:], ["-i", str(files[0].resolve()), "-i", str(files[1].resolve()), "-"])
        self.assertIn("features.view_image=false", command)
        self.assertIn("features.shell_tool=false", command)

    def test_a_question_is_never_taken_for_an_option(self):
        seen = []
        with mock.patch.dict(crew.ASK, {}), mock.patch.object(crew.subprocess, "Popen", side_effect=lambda command, **_: seen.append(command) or 1 / 0):
            for who in ("gemini", "deepseek"):
                with self.assertRaises(ZeroDivisionError):
                    crew.ask(who, "tool", "model", "--auto is what?", 5)
        self.assertEqual([command[-1] for command in seen], ["\n--auto is what?"] * 2)

    def test_a_batch_file_never_gets_the_question_as_an_argument(self):
        with tempfile.TemporaryDirectory() as folder:
            batch = Path(folder) / "tool.cmd"
            batch.touch()
            for who in crew.ASK:
                in_argument = "the question" in self.command(who)[0]
                asked, left = crew.crew({"programs": {who: str(batch)}}, only=[who])
                self.assertEqual((list(asked), len(left)), ([], 1) if in_argument else ([who], 0), who)


if __name__ == "__main__":
    unittest.main()
