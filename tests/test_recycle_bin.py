"""recycle-bin: what is refused, what counts as proof, and which exit code follows.

The bin is a stand-in inside a temporary folder, so a normal run leaves nothing in the real one. The two tests that
talk to the real Windows move only try what Windows must refuse. RECYCLE_BIN_REAL_TEST=1 adds a real move of one small
file, which stays in the bin of the drive that holds the temporary folder.
"""

import ctypes
import functools
import importlib.util
import io
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

SCRIPT = Path(__file__).resolve().parent.parent / "skills" / "recycle-bin" / "recycle.py"
WINDOWS = sys.platform == "win32"
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
RAW = "\\\\?\\"


def load():
    spec = importlib.util.spec_from_file_location("recycle", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    sys.modules["recycle"] = module  # dataclasses look their module up
    spec.loader.exec_module(module)
    return module


recycle = load()
protected_folders = functools.cache(recycle.protected_folders)  # asked once, since Windows takes a moment to answer


class OtherSystemsTest(unittest.TestCase):
    def test_says_in_one_line_that_it_is_for_windows(self):
        code = "import runpy, sys; sys.platform = 'linux'; sys.argv = ['x', 'some-file']; runpy.run_path(%r, run_name='__main__')"
        run = subprocess.run([sys.executable, "-B", "-c", code % str(SCRIPT)], capture_output=True, text=True,
                             creationflags=NO_WINDOW)
        self.assertEqual((run.returncode, len(run.stdout.splitlines()), run.stderr), (1, 1, ""))
        self.assertIn("Windows only", run.stdout)


@unittest.skipUnless(WINDOWS, "the Recycle Bin is part of Windows")
class RecycleTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(prefix="recycle-bin-test-")
        self.addCleanup(folder.cleanup)
        self.root = os.path.realpath(folder.name)
        self.keep_file = os.path.join(self.root, "keep.txt")
        self.replace(recycle, "protected_folders", protected_folders)

    def replace(self, target, name, value):
        patch = mock.patch.object(target, name, value)
        patch.start()
        self.addCleanup(patch.stop)

    def make(self, name, files=("a.txt",)):
        """A folder with files, each holding its own name."""
        top = os.path.join(self.root, name)
        os.mkdir(top)
        for file in files:
            path = top + "\\" + file.replace("/", "\\")
            os.makedirs(RAW + os.path.dirname(path), exist_ok=True)
            with open(RAW + path, "w", encoding="utf-8") as opened:
                opened.write(file)
        return top

    def problems(self, *paths, **options):
        """What the check says; this never moves anything."""
        found = recycle.make_plan(paths, keep_file=self.keep_file, **options)[1]
        return "\n".join(f"{what}: {why}" for what, why in found)

    def junction(self, link, target):
        subprocess.run(["cmd", "/c", "mklink", "/J", link, target], capture_output=True, check=True, creationflags=NO_WINDOW)
        self.addCleanup(lambda: os.path.lexists(link) and os.rmdir(link))


class RefusalTest(RecycleTest):
    def test_an_ordinary_item_passes(self):
        items, problems = recycle.make_plan([self.make("plain", ["a.txt", "sub/b.txt"])], keep_file=self.keep_file)
        self.assertEqual((problems, items[0].content), ([], (2, 1, len("a.txt") + len("sub/b.txt"))))

    def test_places_that_windows_and_the_user_need(self):
        documents = next(folder for folder in recycle.windows_bin.known_folders() if folder.lower().endswith("documents"))
        home = os.path.expanduser("~")
        windows = os.environ["SystemRoot"]
        protected, closed = protected_folders()
        for path in ("C:\\", documents, home, os.path.dirname(home), os.path.join(os.path.dirname(home), "somebody"), windows,
                     os.path.join(windows, "System32", "x.dll"), os.path.join(os.environ["ProgramFiles"], "Program", "x"),
                     "C:\\$Recycle.Bin\\x", "D:\\project\\.git", "D:\\project\\.git\\objects"):
            with self.subTest(path=path):
                self.assertTrue(recycle.protection(path, protected, closed, []))
        self.assertIsNone(recycle.protection(os.path.join(home, "project", "old"), protected, closed, []))

    def test_paths_that_would_mean_another_item(self):
        self.make("kept")
        for text, reason in {"//server/share/x": "network", RAW + self.root: "network or device", self.root + "\\kept.": "dot",
                             self.root + "\\nul": "reserved", self.root + "\\kept\\...": "dot", self.root + "/kept/....": "dot", self.root + "\\k*": "not expanded",
                             self.root + "\\none": "not found", self.root + "\\kept\\a.txt:stream": "plain"}.items():
            with self.subTest(text=text):
                self.assertIn(reason, self.problems(text))

    def test_a_path_is_as_long_as_windows_counts_it(self):
        name = chr(0x1F33F) * 60  # one sign, but two for Windows
        folder = self.make("deep", [f"{name}/{name}.txt"])
        self.assertLess(len(f"{folder}/{name}/{name}.txt"), 259)
        self.assertIn("a path inside has", self.problems(folder))

    def test_a_link_is_not_followed(self):
        target, holder = self.make("target"), self.make("holder")
        self.junction(os.path.join(holder, "link"), target)
        self.assertIn("1 link ", self.problems(holder))
        self.assertIn("1 link ", self.problems(os.path.join(holder, "link")))
        self.assertIn(f"another name for {target}\\a.txt", self.problems(os.path.join(holder, "link", "a.txt")))
        self.assertEqual(recycle.inspect(holder).files, 1)

    def test_credential_files_are_named_and_need_a_yes(self):
        top = self.make("app", ["x/.env", ".env.example", "node_modules/p/cert.pem", "node_modules/p/.env", "id_rsa"])
        problems = self.problems(top)
        self.assertIn("3 credential files", problems)
        self.assertIn("p\\.env", problems)
        self.assertNotIn("cert.pem", problems)
        self.assertIn("x\\.env", problems)
        self.assertIn("id_rsa", problems)
        self.assertEqual(self.problems(top, allow_credentials=True), "")
        many = self.problems(self.make("keys", [f"{number}.pem" for number in range(12)]))
        self.assertTrue(all(f"\\{number}.pem" in many for number in range(12)), many)
        self.assertIn("1 credential file ", self.problems(os.path.join(top, "id_rsa")))

    def test_the_keep_list(self):
        top = self.make("work", ["photos/a.jpg"])
        inner = os.path.join(top, "photos")
        for text, encoding in ((f"# mine\n\n{inner}\n", "utf-8"), (f'"{inner}"', "utf-16"), (inner.replace("\\", "/"), "utf-8-sig")):
            Path(self.keep_file).write_text(text, encoding=encoding)
            for path in (top, inner, os.path.join(inner, "a.jpg")):
                with self.subTest(encoding=encoding, path=path):
                    self.assertIn("keep list", self.problems(path))
            self.assertEqual(self.problems(self.make("free-" + encoding)), "")

    def test_a_keep_list_that_cannot_be_understood_stops_everything(self):
        top = self.make("work")
        for data, reason in ((b"photos\n", "line 1"), (b"D:\\\xfcber\n", "UTF-8")):
            Path(self.keep_file).write_bytes(data)
            self.assertIn(reason, self.problems(top))

    def test_what_the_bin_cannot_hold(self):
        offline = self.make("cloud")
        self.assertTrue(ctypes.windll.kernel32.SetFileAttributesW(os.path.join(offline, "a.txt"), 0x1000))
        self.assertIn("not on this disk", self.problems(offline))
        odd = self.make("odd", ["ends-with-dot.", "nul"])
        self.assertIn("2 names that Windows cannot move", self.problems(odd))
        os.rename(f"{RAW}{odd}\\nul", f"{RAW}{odd}\\n")  # the clean-up of this test could not remove it
        os.rename(f"{RAW}{odd}\\ends-with-dot.", f"{RAW}{odd}\\e")

    def test_an_item_inside_another_one_and_the_same_item_twice(self):
        top = self.make("outer", ["in/a.txt"])
        self.assertIn("give only the outer folder", self.problems(top, os.path.join(top, "in")))
        self.assertEqual(len(recycle.make_plan([top, top.upper()], keep_file=self.keep_file)[0]), 1)

    def test_room_in_the_bin(self):
        def room(size, capacity, used, is_off=False):
            state = recycle.windows_bin.BinState(capacity, used, is_off, False)
            return " ".join(why for _, why in recycle.room_problems("D:", [recycle.Item("D:\\x", size=size)], state))
        self.assertEqual(room(10, 100, 90), "")
        self.assertIn("oldest items", room(11, 100, 90))
        self.assertIn("larger than the whole bin", room(101, 100, 0))
        self.assertIn("switched off", room(1, 100, 0, is_off=True))


class MoveTest(RecycleTest):
    """The steps around the move, with a bin in the temporary folder that writes records like the ones of Windows."""

    def test_no_short_name(self):
        top = self.make("top", ["long.txt"])
        with (mock.patch.object(recycle, "LONGEST_PATH", len(top) + 2),
              mock.patch.object(recycle.string, "ascii_lowercase", "a"),
              mock.patch.object(os.path, "lexists", return_value=True),
              self.assertRaises(OSError)):
            recycle.shorten(top, mock.Mock())

    def setUp(self):
        super().setUp()
        self.bin = os.path.join(self.root, "bin")
        os.mkdir(self.bin)
        self.log = []
        self.replace(recycle, "PROOF_SECONDS", 0)
        self.replace(recycle.windows_bin, "bin_folder", lambda drive: self.bin)
        self.replace(recycle.windows_bin, "move_to_bin", self.put_in_bin)
        self.replace(recycle.find_lock, "holders", lambda path: ["held by a program"])

    def put_in_bin(self, path, origin=None):
        number = len(os.listdir(self.bin))
        text = ((origin or path) + "\0").encode("utf-16-le")
        record = (2).to_bytes(8, "little") + bytes(16) + (len(text) // 2).to_bytes(4, "little") + text
        Path(self.bin, f"$I{number}").write_bytes(record)
        os.rename(path, os.path.join(self.bin, f"$R{number}"))

    def move(self, *paths, **options):
        """(exit code, what was printed)"""
        items, problems = recycle.make_plan(paths, keep_file=self.keep_file, **options)
        self.assertEqual(problems, [])
        with redirect_stdout(io.StringIO()) as printed:
            code = recycle.move_all(items, lambda step, **details: self.log.append((step, details)))
        return code, printed.getvalue()

    def test_a_renamed_file_stays(self):
        top = self.make("top", ["longer.txt", "a"])
        item = recycle.inspect(top)
        os.rename(Path(top, "a"), Path(top, "b"))
        self.assertFalse(recycle.move(item, self.bin, mock.Mock()).changed)
        self.assertTrue(Path(top, "b").exists())

    def test_no_proof_if_the_bin_cannot_be_read(self):
        top = self.make("top", [])
        item = recycle.inspect(top)
        self.put_in_bin(top)
        with mock.patch.object(os, "scandir", side_effect=PermissionError()):
            self.assertIsNone(recycle.find_proof(item, self.bin, set()))

    def test_moved_and_proven(self):
        first, second = self.make("first", ["ü/ş.txt"]), os.path.join(self.make("second"), "a.txt")
        code, printed = self.move(first, second)
        self.assertEqual(code, 0)
        self.assertIn("ALL PROVEN: 2 items", printed)
        self.assertFalse(os.path.exists(first) or os.path.exists(second))
        self.assertEqual([(step, details["path"], details["problem"]) for step, details in self.log],
                         [("move", first, None), ("move", second, None)])

    def test_gone_without_proof(self):
        def deleted(path):
            os.rename(path, path + "-gone")

        def wrong_record(path):
            self.put_in_bin(path, origin=path + "2")

        def lost_content(path):
            os.remove(os.path.join(path, "a.txt"))
            self.put_in_bin(path)
        for number, broken in enumerate((deleted, wrong_record, lost_content)):
            with self.subTest(broken.__name__), mock.patch.object(recycle.windows_bin, "move_to_bin", broken):
                code, printed = self.move(self.make(f"top{number}"))
                self.assertEqual(code, 2)
                self.assertIn("tell the user now", printed)

    def test_nothing_more_is_moved_after_a_loss(self):
        first, second = self.make("lost"), self.make("next")
        with mock.patch.object(recycle.windows_bin, "move_to_bin", lambda path: os.rename(path, path + "-gone")):
            code, printed = self.move(first, second)
        self.assertEqual(code, 2)
        self.assertIn("NOT DONE: 2 of 2", printed)
        self.assertIn(f"{second}: not tried", printed)
        self.assertTrue(os.path.exists(second))

    def test_an_old_record_of_the_same_path_is_no_proof(self):
        self.move(self.make("again"))
        top = self.make("again")
        with mock.patch.object(recycle.windows_bin, "move_to_bin", lambda path: os.rename(path, path + "-gone")):
            self.assertEqual(self.move(top)[0], 2)

    def test_refused_by_windows(self):
        stays, goes = self.make("stays"), self.make("goes")

        def refuse(path):
            if path == stays:
                raise recycle.windows_bin.NotMoved("in use")
            self.put_in_bin(path)
        with mock.patch.object(recycle.windows_bin, "move_to_bin", refuse):
            code, printed = self.move(stays)
            self.assertEqual(code, 1)
            self.assertIn("in use; still in its place, unchanged\n      held by a program", printed)
            self.assertIn("Nothing changed.", printed)
            self.assertEqual(self.move(stays, goes)[0], 2)

    def test_a_move_that_stops_half_way(self):
        def half(path):
            os.remove(os.path.join(path, "a.txt"))
            raise recycle.windows_bin.NotMoved("in use")
        with mock.patch.object(recycle.windows_bin, "move_to_bin", half):
            code, printed = self.move(self.make("top", ["a.txt", "b.txt"]))
        self.assertEqual(code, 2)
        self.assertIn("not the same as before", printed)

    def test_long_names(self):
        def names(path):
            return {name for _, folders, files in os.walk(RAW + path) for name in folders + files}
        top = self.make("long", ["n" * 120 + "/" + "m" * 120 + "/report.txt"])
        before = names(top)
        self.assertIn("Windows deletes for good above 259", self.problems(top))
        with mock.patch.object(recycle.windows_bin, "move_to_bin", side_effect=recycle.windows_bin.NotMoved("in use")):
            self.assertEqual(self.move(top, shorten_names=True)[0], 1)
        self.assertEqual(names(top), before)
        self.log.clear()
        self.assertEqual(self.move(top, shorten_names=True)[0], 0)
        moved = os.path.join(self.bin, "$R0")
        self.assertLessEqual(len(top) + len(recycle.inspect(moved).longest) - len(moved), 259)
        renames = [details for step, details in self.log if step == "rename"]
        self.assertTrue(renames and all(len(entry["new"]) < len(entry["old"]) for entry in renames))

    def test_a_log_that_fails_leaves_no_name_short(self):
        top = self.make("long", ["/".join(letter * 120 for letter in "nmo") + "/report.txt"])
        before, log = recycle.inspect(top), mock.Mock(side_effect=[None, OSError("disk full"), OSError("disk full")])
        with self.assertRaises(OSError):
            recycle.shorten(top, log)
        self.assertEqual((log.call_count, recycle.inspect(top)), (3, before))


    def test_one_held_name_does_not_keep_the_others_short(self):
        top = self.make("long", ["/".join(letter * 120 for letter in "nmo") + "/report.txt"])
        renamed = recycle.shorten(top, mock.Mock())
        self.assertGreater(len(renamed), 1)
        real, held = os.rename, recycle.RAW + renamed[-1][1]
        with mock.patch.object(recycle.os, "rename", side_effect=lambda a, b: real(a, b) if a != held else (_ for _ in ()).throw(PermissionError("held"))):
            recycle.put_names_back(renamed, mock.Mock())
        names = os.listdir(top)
        self.assertEqual(len(names), 1)
        self.assertEqual(sum(len(name) == 120 for _, folders, _ in os.walk(recycle.RAW + top) for name in folders), 3 - 1)

    def test_an_item_that_changed_after_the_check_stays(self):
        for name in ("new.txt", "a.txt"):  # one more file, and another file of the same name and size
            top = self.make("photos-" + name)
            items, _ = recycle.make_plan([top], False, False)
            Path(top, name).write_text("late!", encoding="utf-8")
            os.utime(Path(top, name), (1, 1))
            with self.subTest(name), mock.patch.object(recycle.windows_bin, "move_to_bin") as moved:
                outcome = recycle.move(items[0], self.root, mock.Mock())
                self.assertFalse(moved.called)
                self.assertIn("changed after the check", outcome.problem)


class ConnectedTest(RecycleTest):
    def test_a_page_and_its_folder_are_two_items(self):
        self.assertTrue(recycle.windows_bin.MOVE_FLAGS & 0x2000, "Windows would take page_files along with page.htm")

    def test_the_size_of_a_file_with_two_names(self):
        top, other = self.make("linked"), os.path.join(self.root, "other.txt")
        os.link(os.path.join(top, "a.txt"), other)
        with open(other, "a", encoding="utf-8") as file:
            file.write("x" * 5000)
        self.assertEqual(recycle.inspect(top).size, 5000 + len("a.txt"))

    def test_comments_and_slips_in_the_keep_list(self):
        top = self.make("photos")
        odd = self.make("Music #1")
        for line, refused in {f"{top}  # mine": "on the user's keep list", f'"{top}" # mine': "on the user's keep list",
                              f"{top}\\*": "name the folder itself", odd: ""}.items():
            Path(self.keep_file).write_text(line, encoding="utf-8")
            with self.subTest(line=line):
                self.assertRegex(self.problems(top), refused or "^$")
        self.assertIn("on the user's keep list", self.problems(odd))


class WindowsTest(RecycleTest):
    """The real Windows, with items that it must not move."""

    def test_a_permanent_delete_is_stopped(self):
        folders = "d" * 100 + "/" + "e" * 60 + "/"
        top = os.path.join(self.root, "long")
        self.make("long", [folders + "f" * max(1, 260 - len(top) - 1 - len(folders))])
        self.assertGreaterEqual(len(recycle.inspect(top).longest), 260)
        with self.assertRaisesRegex(recycle.windows_bin.NotMoved, "for good"):
            recycle.windows_bin.move_to_bin(top)
        self.assertEqual(recycle.inspect(top).files, 1)

    def test_nothing_is_asked_of_windows_without_the_safe_settings(self):
        real, asked = recycle.windows_bin._call, []

        def call(obj, index, *args, types=()):
            asked.append(index)
            return real(obj, index) if index == 2 else -1 if index == 5 else 0
        with mock.patch.object(recycle.windows_bin, "_call", call), self.assertRaises(recycle.windows_bin.NotMoved):
            recycle.windows_bin.move_to_bin(self.make("top"))
        self.assertIn(5, asked)
        self.assertFalse({18, 21} & set(asked), asked)

    def test_a_setting_that_cannot_be_read_is_not_taken_for_missing(self):
        with mock.patch.object(recycle.windows_bin.winreg, "OpenKey", side_effect=PermissionError), self.assertRaises(OSError):
            recycle.windows_bin.bin_state("C:")

    def test_an_item_in_use_stays_and_the_program_is_named(self):
        top = self.make("used")
        with open(os.path.join(top, "a.txt")):
            with self.assertRaises(recycle.windows_bin.NotMoved):
                recycle.windows_bin.move_to_bin(top)
            self.assertIn(f"(process {os.getpid()}, ", "\n".join(recycle.find_lock.holders(top)))
        self.assertEqual(recycle.inspect(top).files, 1)

    @unittest.skipUnless(sys.maxsize > 2 ** 32, "needs 64-bit Python")
    def test_a_working_folder_is_found(self):
        top = self.make("used", ["sub/a.txt"])
        child = subprocess.Popen([sys.executable, "-c", "print(1, flush=True); input()"], cwd=os.path.join(top, "sub"),
                                 stdin=subprocess.PIPE, stdout=subprocess.PIPE, creationflags=NO_WINDOW)
        try:
            child.stdout.readline()
            self.assertRegex("\n".join(recycle.find_lock.holders(top)), rf"process {child.pid}, .*working folder")
        finally:
            child.communicate(b"\n")
        self.assertEqual(recycle.find_lock.holders(top), [recycle.find_lock.NOTHING_FOUND])


class CommandTest(RecycleTest):
    def run_script(self, *arguments):
        home = os.path.join(self.root, "users", "me")
        os.makedirs(home, exist_ok=True)
        return subprocess.run([sys.executable, "-B", str(SCRIPT), *arguments], capture_output=True, text=True, encoding="utf-8",
                              cwd=self.root, env={**os.environ, "USERPROFILE": home}, creationflags=NO_WINDOW)

    def test_a_dry_run_changes_nothing(self):
        top, log = self.make("ağaç"), os.path.join(self.root, "log.jsonl")
        run = self.run_script("--dry-run", "--log", log, top)
        self.assertEqual((run.returncode, run.stderr), (0, ""))
        self.assertIn(f"folder: {top}\n      1 file, 0 folders", run.stdout)
        self.assertIn("DRY RUN, nothing was changed: 1 item", run.stdout)
        self.assertEqual((os.listdir(top), os.path.exists(log)), (["a.txt"], False))

    def test_a_refusal_and_a_wrong_command_exit_with_1(self):
        top, link = self.make("top", ["a.txt", ".env"]), os.path.join(self.root, "link")
        self.junction(link, top)
        moved = mock.Mock()
        self.replace(recycle.windows_bin, "move_to_bin", moved)
        for arguments, text in (([top], "REFUSED"), ([], "nothing was changed"), (["--shorten-names", top], "--log"),
                                (["--log", os.path.join(top, "log"), top], "the log is inside"),
                                (["--log", os.path.join(link, "log"), top], "the log is inside"),
                                (["--allow-credentials", "--log", os.path.join(self.root, "none", "log"), top], "log cannot")):
            printed = io.TextIOWrapper(io.BytesIO(), encoding="utf-8")
            with (self.subTest(arguments=arguments), redirect_stdout(printed), redirect_stderr(printed),
                  mock.patch.dict(os.environ, USERPROFILE=self.root)):
                try:
                    code = recycle.main(arguments)
                except SystemExit as stop:
                    code = stop.code
                printed.seek(0)
                self.assertEqual(code, 1)
                self.assertIn(text, printed.read())
        moved.assert_not_called()

    @unittest.skipUnless(os.environ.get("RECYCLE_BIN_REAL_TEST") == "1", "RECYCLE_BIN_REAL_TEST=1 puts one file into the real bin")
    def test_a_real_move(self):
        path, log = os.path.join(self.root, f"recycle-bin-trial-{time.time_ns()}.txt"), os.path.join(self.root, "log.jsonl")
        Path(path).write_text("made by the tests of the recycle-bin skill", encoding="utf-8")
        run = self.run_script("--log", log, path)
        self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
        self.assertFalse(os.path.exists(path))
        self.assertTrue(json.loads(Path(log).read_text(encoding="utf-8"))["record"].startswith("$I"))

    @unittest.skipUnless(os.environ.get("RECYCLE_BIN_REAL_TEST") == "1", "RECYCLE_BIN_REAL_TEST=1 puts one file into the real bin")
    def test_a_real_move_of_a_page_leaves_its_folder(self):
        name = f"recycle-bin-trial-{time.time_ns()}"
        folder, page = self.make(name + "_files"), os.path.join(self.root, name + ".htm")
        Path(page).write_text("<p>made by the tests of the recycle-bin skill", encoding="utf-8")
        run = self.run_script(page)
        self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
        self.assertEqual((os.path.exists(page), os.path.exists(os.path.join(folder, "a.txt"))), (False, True))


if __name__ == "__main__":
    unittest.main()
