"""check.py of language-scan: what it lets through and what it stops."""

import contextlib
import importlib.util
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

CHECK = Path(__file__).resolve().parent.parent / "skills" / "language-scan" / "check.py"
spec = importlib.util.spec_from_file_location("language_scan_check", CHECK)
check = importlib.util.module_from_spec(spec)
spec.loader.exec_module(check)
GOOD = {"id": "1", "where": "card", "text": "Draw it as if it is late for work", "lang": "en",
        "intended": "draw a creature in a hurry", "reading": "draw something in a hurry", "result": "ok"}


class CheckTest(unittest.TestCase):
    def test_boolean(self):
        self.assertEqual(self.run_check([GOOD], [GOOD["text"], {"text": False}])[0], 2)

    def run_check(self, record, texts=None):
        with tempfile.TemporaryDirectory() as folder:
            paths = []
            for name, data in (("record.json", record), ("now.json", texts)):
                if data is not None:
                    path = Path(folder, name)
                    path.write_text(data if isinstance(data, str) else json.dumps(data), encoding="utf-8")
                    paths += ["--texts", str(path)] if name == "now.json" else [str(path)]
            screen = io.TextIOWrapper(io.BytesIO(), encoding="cp1252")
            with mock.patch("sys.argv", ["check.py", *paths]), contextlib.redirect_stdout(screen):
                code = check.main()
            screen.flush()
        return code, screen.buffer.getvalue().decode("utf-8")

    def test_records(self):
        fixed = dict(GOOD, result="fixed", was="Make it late for work")
        cases = [
            ("read and fine", [GOOD], 0),
            ("fixed", [fixed], 0),
            ("kept for a real reason", [dict(GOOD, result="kept", why="The user chose this line")], 0),
            ("a zero is a text", [dict(GOOD, text=0)], 0),
            ("no reading", [dict(GOOD, reading=" ")], 1),
            ("an empty list is no reading", [dict(GOOD, reading=[])], 1),
            ("false is no reading", [dict(GOOD, reading=False)], 1),
            ("a list with nothing in it is no reading", [dict(GOOD, reading=[""])], 1),
            ("no result", [dict(GOOD, result="")], 1),
            ("fixed without the old text", [dict(fixed, was="")], 1),
            ("fixed, but nothing changed", [dict(fixed, was=GOOD["text"])], 1),
            ("kept without a reason", [dict(GOOD, result="kept")], 1),
            ("kept because the page explains it", [dict(GOOD, result="kept", why="The page text explains it")], 1),
            ("the same id twice", [GOOD, GOOD], 1),
            ("an empty record", [], 2),
            ("not a list", {"id": "1"}, 2),
            ("a row that is a string", ["text"], 2),
            ("not JSON", "{", 2),
        ]
        for name, record, code in cases:
            with self.subTest(name):
                self.assertEqual(self.run_check(record)[0], code)

    def test_a_person_speaks_as_i_on_their_own_page(self):
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(check, "NAMES", Path(folder, "names.txt")):
            self.assertIn("were not looked for", self.run_check([dict(GOOD, text="Ada Lee made this")])[1])
            check.NAMES.write_text("Ada\nAda Lee\n", encoding="utf-8")
            for text, code in (("Ada Lee made this", 1), ("<a href='/'>Ada Lee</a> made this", 1), ("Ada Lee bu kamerayı yaptı", 1), ("Ada Lee a créé ceci", 1),
                               ("Follow Ada for more", 1), ("I'm Ada Lee. I made this", 0), ("I’m Ada Lee and I made this", 0), ("Ben Ada Lee ve bunu yaptım", 0),
                               ("Benim adım Ada Lee ve bunu yaptım", 0), ("Je m'appelle Ada Lee et je dessine", 0), ("Mein Name ist Ada Lee und ich zeichne", 0),
                               ("Ada Lee", 0), ("Ada Lee, designer", 0), ("© 2026 Ada Lee", 0), ("Photo by Ada Lee for a poster", 0), ("Canada made this", 0)):
                with self.subTest(text):
                    self.assertEqual(self.run_check([dict(GOOD, text=text)])[0], code)
            self.assertEqual(self.run_check([dict(GOOD, text="Ada Lee made this", result="kept", why="A newspaper wrote it")])[0], 0)

    def test_a_name_list_that_cannot_be_read_is_not_a_finding(self):
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(check, "NAMES", Path(folder, "names.txt")):
            check.NAMES.write_text("Ada Lee", encoding="utf-16")
            code, output = self.run_check([GOOD])
            self.assertEqual((code, "names.txt is not UTF-8" in output), (2, True), output)
            check.NAMES.unlink()
            check.NAMES.mkdir()  # Windows calls a folder "permission denied"
            self.assertEqual(self.run_check([GOOD])[0], 2)

    def test_texts_as_they_are_now(self):
        self.assertEqual(self.run_check([GOOD], [GOOD["text"], {"text": GOOD["text"]}])[0], 0)
        for bare in ({"label": "Delete everything"}, None, [GOOD["text"]]):
            code, output = self.run_check([GOOD], [GOOD["text"], bare])
            self.assertEqual((code, "entry 2 is neither" in output), (2, True), output)
        code, output = self.run_check([GOOD], [GOOD["text"], "Late für die Arbeit, geç kaldı"])
        self.assertEqual(code, 1)
        self.assertIn("geç kaldı", output)
        self.assertEqual(self.run_check([GOOD], [])[0], 2)
        self.assertEqual(self.run_check([GOOD], [" ", {"text": ""}])[0], 2)


if __name__ == "__main__":
    unittest.main()
