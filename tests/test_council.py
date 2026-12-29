"""Try the council and outside hill climb judges without calling an AI."""
import contextlib
import io
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import council
import crew

try:
    from PIL import Image
except ImportError:
    Image = None

GOOD = {"strong": 9, "middle": 6, "weak": 3}


class CouncilTest(unittest.TestCase):
    def test_plain_file(self):
        self.put(climb__work="middle")
        (self.f / "climb/work.md").rename(self.f / "climb/work")
        self.run_it("score")
        self.assertIn("NOT BETTER", self.run_it("score"))

    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.f = Path(t.name)
        judges = tempfile.TemporaryDirectory()  # what a judge by hand gets
        self.addCleanup(judges.cleanup)
        for patch in (mock.patch.object(tempfile, "tempdir", judges.name),
                      mock.patch.object(crew, "settings", return_value={}),
                      mock.patch.object(crew, "find", side_effect=lambda tool: None if tool == "agy" else sys.executable),
                      mock.patch.object(crew, "ask", self.ask)):
            patch.start()
            self.addCleanup(patch.stop)
        self.put(task="Say hello.", criteria="- short\n- kind\n- clear\n")
        self.points, self.seen = {}, {}

    def ask(self, who, program, model, text, limit, pictures=()):
        self.seen[who] = (text, list(pictures))
        if who in self.points and self.points[who] is None:
            return None, "limit"
        if "SCORE" not in text:
            said = f"Hello from a maker\n---\nI am {who}"
        elif pictures:
            said = "\n".join(f"SCORE {n}: 5" if "once" in text else f"SCORE {n}: 5 5 5" for n in range(1, 13))
        else:
            said = ""
            for letter, body in re.findall(r"===== VERSION (\d+) =====\n(.*?)\n=====", text, re.S):
                n = self.points.get(who, GOOD.get(body.strip(), 5))
                said += f"**SCORE {letter}:** {n}/10" + ("" if "once" in text else f" {n}/10 {n}/10") + f"\nBEST {letter}: its tone\nFAULT {letter}: none\n"
        return said, None

    def put(self, **texts):
        for name, text in texts.items():
            path = self.f / name.replace("__", "/").replace("_2", "-2")
            path = path.with_suffix(".md")
            path.parent.mkdir(exist_ok=True)
            path.write_text(text, encoding="utf-8")

    def run_it(self, step, *more, host="claude"):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            council.main([step, str(self.f), "--host", host, *more])
            if step == "score" and "then run table" in out.getvalue():
                council.table(self.f)
        return out.getvalue()

    def test_a_half_point_is_not_five(self):
        self.assertEqual(council.scores("SCORE 1: .5 .5 .5", {"1": "a"}, 3), {"a": 0.5})

    def test_no_version_is_silently_replaced(self):
        self.put(versions__codex="weak")
        (self.f / "versions/codex.txt").write_text("strong", encoding="utf-8")
        with self.assertRaisesRegex(SystemExit, "codex"):
            self.run_it("score")

    def test_bad_text_does_not_cost_a_round(self):
        self.put(climb__work="middle")
        (self.f / "climb/work.md").write_bytes(b"\xff")
        with self.assertRaisesRegex(SystemExit, "UTF-8"):
            self.run_it("score")
        self.assertIn("round-1", self.climb("middle"))

    def test_a_rule_inside_the_work_is_not_the_separator(self):
        work = "Title\n----------------\nBody"
        with mock.patch.object(crew, "ask", return_value=(work, None)):
            self.run_it("make")
        self.assertEqual((self.f / "versions/codex.md").read_text(encoding="utf-8"), work + "\n")

    def test_a_divider_inside_the_work_stays(self):
        with mock.patch.object(crew, "ask", return_value=("One\n---\nTwo\n---\nI tried this.", None)):
            self.run_it("make")
        self.assertEqual((self.f / "versions/codex.md").read_text(encoding="utf-8"), "One\n---\nTwo\n")

    def test_make_saves_the_version_without_the_reasons(self):
        self.assertIn("claude: give", self.run_it("make"))
        self.assertEqual((self.f / "versions/codex.md").read_text(encoding="utf-8"), "Hello from a maker\n")
        self.assertNotIn("score", self.seen["codex"][0].lower(), "a maker never hears of points")

    def test_the_best_is_first_and_nobody_is_named(self):
        self.put(versions__codex="weak", versions__claude="strong", versions__hy4="middle")
        said = self.run_it("score")
        self.assertLess(said.index(". claude\n"), said.index(". hy4\n"))
        self.assertLess(said.index(". hy4\n"), said.index(". codex\n"))
        for text, _ in self.seen.values():
            self.assertNotRegex(text.lower(), "codex|claude|hy4|deepseek")

    def test_points_for_the_own_work_do_not_count(self):
        self.put(versions__codex="weak", versions__codex_2="weak", versions__claude="strong", versions__hy4="middle")
        row = next(line for line in self.run_it("score").splitlines() if "| codex-2 |" in line)
        self.assertIn("| (3.0) | 3.0 | 3.0 |", row)

    def test_a_strict_judge_does_not_lift_its_own_work(self):
        self.put(versions__codex="weak", versions__claude="strong", versions__hy4="middle")
        self.points["codex"] = 0
        said = self.run_it("score")
        self.assertLess(said.index(". claude\n"), said.index(". codex\n"))

    def climb(self, text):
        self.put(climb__work=text)
        return self.run_it("score")

    def test_a_climb_compares_with_the_best_so_far(self):
        said = self.climb("middle")
        self.assertIn("| 6.0 | 6.0 | 6.0 | 6.0 |", said)
        self.assertIn("not yet for codex, deepseek, hy4", said)
        self.assertNotIn("claude:", said, "Claude made the work and does not judge it")
        said = self.climb("weak")
        self.assertIn("NOT BETTER", said)
        self.assertIn("round-1/work/new.md. Go on from that one", said)
        self.assertNotIn("STOP", said)
        self.assertIn("middle", self.seen["codex"][0], "the best version stands beside the new one")
        said = self.climb("strong")
        self.assertIn("middle", self.seen["codex"][0], "still the best one and not the last one")
        self.assertIn("BETTER: 9.0, the best before it 6.0", said)
        self.assertIn("reached by every judge", said)
        self.assertNotIn("STOP", said)

    def test_a_climb_ends_after_three_rounds(self):
        self.assertEqual(["STOP" in self.climb(t) for t in ("weak", "middle", "middle")], [False, False, True])

        with self.assertRaisesRegex(SystemExit, "STOP"):
            self.climb("strong")

    def test_a_round_that_decided_nothing_is_no_base(self):
        self.points.update(codex=None, hy4=None)
        self.assertIn("TOO FEW", self.climb("strong"))
        self.points = {}
        self.assertNotIn("strong", (self.climb("middle"), self.seen["codex"][0])[1])

    def test_the_best_is_found_again_after_a_win_and_a_loss(self):
        self.climb("weak")
        self.climb("middle")
        said = self.climb("weak")
        self.assertIn("round-2/work/new.md. Go on from that one", said)

    def test_the_target_is_for_the_version_that_won(self):
        self.climb("middle")
        self.put(climb__work="strong")
        self.run_it("score")
        numbers = council.json.loads((self.f / "round-2/key.json").read_text())["judges"]
        for judge, new, before in (("codex", 9, 10), ("deepseek", 9, 9.5), ("hy4", 9, 8.5)):
            points = {"new": new, "before": before}
            (self.f / f"round-2/{judge}-said.md").write_text("\n".join(f"SCORE {n}: {points[m]} {points[m]} {points[m]}" for n, m in numbers[judge].items()), encoding="utf-8")
        said = self.run_it("table")
        self.assertIn("NOT BETTER", said)
        self.assertIn("not yet for hy4", said)

    def test_one_named_judge_is_enough_for_a_climb(self):
        self.put(climb__work="strong")
        self.assertIn("reached by every judge", self.run_it("score", "--only", "codex"))
        self.assertEqual(list(self.seen), ["codex"])

    @unittest.skipUnless(Image, "needs Pillow")
    def test_picture_climb_only_sends_to_named_judge(self):
        (self.f / "climb").mkdir()
        Image.new("RGB", (40, 30), "red").save(self.f / "climb/work.png")
        said = self.run_it("score", "--only", "codex")
        self.assertNotIn("give", said)
        self.assertEqual(list(self.seen), ["codex"])
        self.assertEqual(len(self.seen["codex"][1]), 1)
        self.run_it("score", "--only", "codex")
        self.assertEqual(len(self.seen["codex"][1]), 2)

    def test_custom_host_and_selection(self):
        self.assertIn("editor: give", self.run_it("make", host="editor"))
        self.seen.clear()
        said = self.run_it("score", "--only", "claude", "--only", "codex", "--without", "codex", host="editor")
        self.assertNotIn("editor: give", said)
        self.assertEqual(list(self.seen), ["claude"])

    def test_host_does_not_call_itself(self):
        self.assertIn("codex: give", self.run_it("make", host="codex"))
        self.assertNotIn("codex", self.seen)
        self.assertIn("claude", self.seen)
        self.assertIn("codex: give", self.run_it("score", host="codex"))
        self.assertNotIn("codex", self.seen)

    def test_settings_and_options_reach_the_runner(self):
        crew.settings.return_value = {"models": {"codex": "chosen"}, "away": {"hy4": "2999-01-01"}}
        with mock.patch.object(crew, "ask", wraps=self.ask) as ask:
            said = self.run_it("make", "--without", "deepseek", "--limit", "7")
        self.assertIn("hy4: away", said)
        self.assertEqual(ask.call_count, 1)
        self.assertEqual(ask.call_args.args[:3], ("codex", sys.executable, "chosen"))
        self.assertEqual(ask.call_args.args[4], 7)

    def test_text_works_without_pillow(self):
        with mock.patch.dict(sys.modules, {"PIL": None}):
            self.run_it("make")
            self.run_it("score")
            (self.f / "climb").mkdir()
            (self.f / "climb/work.png").touch()
            with self.assertRaisesRegex(SystemExit, "pip install Pillow"):
                self.run_it("score")

    def test_missing_and_broken_answers_are_no_score(self):
        self.put(climb__work="middle")
        self.points.update(codex=None, hy4="eleven")
        said = self.run_it("score")
        self.assertIn("NO ANSWER: limit", said)
        self.assertIn("No usable answer: hy4", said)
        self.assertIn("TOO FEW", said)

    @unittest.skipUnless(Image, "needs Pillow")
    def test_pictures_go_only_to_those_who_see_them(self):
        crew.find.side_effect = None
        crew.find.return_value = sys.executable
        (self.f / "versions").mkdir()
        for name in ("codex", "gemini"):
            Image.new("RGBA", (40, 30), "red").save(self.f / f"versions/{name}.png")
        said = self.run_it("score")
        self.assertEqual(list(self.seen), ["codex"])
        self.assertEqual([p.name for p in self.seen["codex"][1]], ["1.png", "2.png"])
        self.assertIn("gemini: give", said)

    def test_an_answer_saved_by_hand_counts(self):
        self.put(versions__codex="weak", versions__claude="strong")
        self.run_it("score")
        gets = (self.f / "round-1/claude-gets.md").read_text(encoding="utf-8")
        letter = re.search(r"VERSION (\d+) =====\nweak", gets)[1]
        (self.f / "round-1/claude-said.md").write_text(f"SCORE {letter}: 1 1 1", encoding="utf-8")
        self.assertIn("| 1.0 |", self.run_it("table"))

    @unittest.skipUnless(Image, "needs Pillow")
    def test_many_pictures_go_on_sheets_and_come_back_in_order(self):
        (self.f / "versions").mkdir()
        for i in range(1, 15):
            Image.new("RGBA", (40, 40), "blue").save(self.f / f"versions/codex-{i}.png")
        self.run_it("score", "--small")
        self.assertEqual([p.name for p in self.seen["codex"][1]], ["1.png", "2.png"])
        (self.f / "round-1/claude-said.md").write_text("\n".join(f"SCORE {n}: {n / 2}" for n in range(1, 15)), encoding="utf-8")
        said = self.run_it("table")
        best = council.json.loads((self.f / "round-1/key.json").read_text())["judges"]["claude"]["14"]
        self.assertIn(best, next(line for line in said.splitlines() if "| 7.0 |" in line))
        with Image.open(self.f / "round-1/ranked.png") as sheet:
            self.assertEqual(sheet.size, (1700, 1130))

    def test_strictness_is_evened_out(self):
        self.assertEqual({m: round(n, 1) for m, n in council.even({"a": {"x": 4, "y": 6, "w": 5}, "b": {"x": 8, "y": 10, "z": 9}}).items()}, {"x": 6.0, "y": 8.0, "w": 7.0, "z": 7.0})
        self.assertEqual(council.even({"a": {"x": 9}, "b": {"x": 5, "y": 7, "z": 6}}), {"x": 7, "y": 7, "z": 6})

    def test_only_a_full_line_of_scores_from_0_to_10_counts(self):
        both = {"1": "a", "2": "b"}
        self.assertEqual(council.scores("SCORE 1: -10 9 8\nSCORE 2: 9 9 9", both, 3), {"b": 9})
        self.assertEqual(council.scores("SCORE 1:\nSCORE 2: 9 9", both, 3), {})
        self.assertEqual(council.scores("- **SCORE 1:** 9/10, 8.5/10, 8 / 10\nSCORE 2 | 7 | 7 | 7", both, 3), {"a": 8.5, "b": 7})

    def test_the_target_is_remembered(self):
        self.put(climb__work="middle")
        self.points = dict.fromkeys(("codex", "deepseek", "hy4"), 8)
        self.run_it("score", "--target", "8")
        self.assertIn("Target 8: reached", self.run_it("table"))

    def test_nobody_to_judge_is_said(self):
        crew.find.side_effect = None
        crew.find.return_value = None
        self.put(climb__work="middle")
        with self.assertRaisesRegex(SystemExit, "nobody"):
            self.run_it("score")
        self.assertFalse((self.f / "round-1").exists())

    @unittest.skipUnless(Image, "needs Pillow")
    def test_pictures_hide_their_maker_and_stay_as_they_were_scored(self):
        from PIL.PngImagePlugin import PngInfo
        (self.f / "versions").mkdir()
        made_by = PngInfo()
        made_by.add_text("Software", "Gemini")
        for name in ("codex", "gemini"):
            Image.new("RGB", (40, 30), "red").save(self.f / f"versions/{name}.png", pnginfo=made_by)
        self.run_it("score")
        for shown in self.f.glob("round-1/codex/*"):
            self.assertNotIn(b"Gemini", shown.read_bytes())
        for path in (self.f / "versions").iterdir():
            path.write_bytes(b"changed")
        self.assertIn("ranked.png", self.run_it("table"))

    def test_a_judge_by_hand_gets_a_folder_with_nothing_else(self):
        self.put(versions__codex="weak", versions__hy4="strong")
        said = self.run_it("score")
        folder = Path(re.search(r"claude: give (.+?)/gets\.md", said)[1])
        self.assertEqual([p.name for p in folder.iterdir()], ["gets.md"])
        self.assertNotIn(self.f.name, str(folder))
        (self.f / "round-1/claude-said.md").write_text("SCORE 1: 5 5 5", encoding="utf-8")
        self.run_it("table")
        self.assertIn("5.0", (self.f / "round-1/table.md").read_text(encoding="utf-8"))

    def test_a_drawing_after_someone_elses_idea_belongs_to_both(self):
        self.assertTrue(council.own("codex", "hy4+codex-2") and council.own("hy4", "hy4+codex-2"))
        self.assertFalse(council.own("claude", "hy4+codex-2"))

    def test_a_version_with_one_judge_is_marked(self):
        self.put(versions__codex="weak", versions__hy4="strong", versions__deepseek="middle")
        self.points.update(hy4=None)
        said = self.run_it("score")
        self.assertIn("ONE JUDGE ONLY: codex, deepseek", said.replace("deepseek, codex", "codex, deepseek"))

    def test_the_most_disagreed_is_named(self):
        self.put(versions__claude="strong", versions__hy4="middle")
        self.points["codex"] = 2
        self.assertIn("MOST DISAGREED: claude, from 2.0 to 9.0", self.run_it("score"))


if __name__ == "__main__":
    unittest.main()
