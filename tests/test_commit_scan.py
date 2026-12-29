"""commit-scan: what it finds, what it hides, and that it commits only a clean change.

Every repository is made in a temporary folder, and every key is put together at run time: none of them is real.
"""

import importlib.util
import io
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

SCRIPT = Path(__file__).resolve().parent.parent / "skills" / "commit-scan" / "scan.py"
SPEC = importlib.util.spec_from_file_location("commit_scan", SCRIPT)
scan = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(scan)

NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
AT = "@"
MAIL = "jo.doe" + AT + "mail.com"
TOKEN = "ghp_" + "a1B2" * 9
KEYS = {
    "private key": "-----BEGIN RSA " + "PRIVATE KEY-----" + "MIIEabc",
    "GitHub token": TOKEN,
    "GitLab token": "glpat" + "-" + "x1" * 10,
    "sk- key": "sk" + "-" + "ant-" + "k3" * 14,
    "Stripe key": "sk" + "_live_" + "9z" * 10,
    "AWS key": "AKIA" + "Q" * 16,
    "Google key": "AIza" + "b" * 35,
    "Slack token": "xoxb" + "-" + "1" * 12,
    "npm token": "npm" + "_" + "c4" * 18,
    "PyPI token": "pypi" + "-" + "d5" * 30,
    "Hugging Face token": "hf" + "_" + "e6" * 17,
    "password in quotes": 'DB_PASSWORD = "' + 'hunter22"',
    "password of several words": "DB_PASS" + 'WORD = "two quiet rivers"',
    "key in quotes": '"client_secret": "' + "f7" * 12 + '"',
    "password in an address": "postgres://app:" + "s3cretpw" + AT + "db/main",
}


def rules(words="", allowed=""):
    with tempfile.TemporaryDirectory() as folder:
        for name, text in (("words.txt", words), ("allowed.txt", allowed)):
            (Path(folder) / name).write_text(text, encoding="utf-8")
        return scan.load_rules(Path(folder) / "words.txt", Path(folder) / "allowed.txt")


def kinds(text, given=None, **more):
    return [finding.kind for finding in scan.scan_text(text, "x", given or rules(), **more)]


class LineTest(unittest.TestCase):
    def test_every_kind_of_secret_is_found_once_and_masked(self):
        self.assertEqual(set(KEYS), set(scan.SECRETS))
        for kind, text in KEYS.items():
            with self.subTest(kind=kind):
                findings = scan.scan_text(f"left {text} right", "x", rules())
                self.assertEqual([finding.kind for finding in findings], ["secret: " + kind])
                self.assertIn("[***]", findings[0].context)
                match = scan.SECRETS[kind].search(text)
                hidden = match["value"] if "value" in match.re.groupindex else match.group()
                self.assertNotIn(hidden[-6:], findings[0].context)

    def test_many_findings_in_one_long_line(self):
        line = f"var a = '{MAIL}'; " * 1500
        start = time.monotonic()
        self.assertEqual(len(kinds(line)), 1500)
        self.assertLess(time.monotonic() - start, 5)

    def test_letters_of_other_languages_in_an_address(self):
        finding, = scan.scan_text("to anna.y\u0131ld\u0131z" + AT + "mail.com and more", "x", rules())
        self.assertEqual(finding.context, "to [***] and more")

    def test_a_password_that_looks_like_a_placeholder(self):
        for start in ("$uper5ecretPw", "%tr0ngPhrase", "{0pen5esame", "yourRealPassword9", "MyExamplePass9", "your-RealPassword9", "MyEXAMPLEPass9"):
            self.assertEqual(kinds('password = ' + f'"{start}"'), ["secret: password in quotes"], start)
        for free in ("$DB_PASSWORD1", "$password", "{password}", "%DB_PASS%", "<your password>", "$(cat file)", "{{ x.pw }}",
                     "your-password", "yourpassword", "YOUR_API_KEY_1", "your key here", "wJalrXUtnFEMIEXAMPLEKEY", "example-key-1"):
            self.assertEqual(kinds('password = ' + f'"{free}"'), [], free)

    def test_x_and_dots_inside_a_password_do_not_free_it(self):
        for real in ("R8xxx27!secure", "xxx9Qw!27", "Tr0ub4dor...and3"):
            self.assertEqual(kinds('password = ' + f'"{real}"'), ["secret: password in quotes"], real)
        for free in ("xxxxxxxx", "my-secret-xxx", "xxx-xxx-xxx", "AbC1...xyz", "s3cretBeginning..."):
            self.assertEqual(kinds('password = ' + f'"{free}"'), [], free)

    def test_a_password_with_spaces_is_found_only_behind_a_known_setting(self):
        for real in ("export SMTP_PASS" + "WORD='two quiet rivers'  # the password", 'PROD_DB_PASS' + 'WORD: "it\'s a quiet river"'):
            self.assertEqual(kinds(real), ["secret: password of several words"], real)
        for free in ('"password": ' + '"Enter your password"', 'ADMIN_PASSWORD = ' + '"Admin password"',
                     """line = 'DB_PASSWORD="' + value + '"'""", 'DB_PASSWORD = ' + '"${FROM_ENV:-not set here}"', 'WRONG_PASSWORD = ' + '"Please try again"'):
            self.assertEqual(kinds(free), [], free)

    def test_a_password_that_begins_with_a_token_is_hidden_whole(self):
        finding, = scan.scan_text('password = ' + f'"{TOKEN}(rest0fit)" end', "x", rules())
        self.assertEqual((finding.kind, finding.context), ("secret: GitHub token", '[***] end'))

    def test_placeholders_are_not_secrets(self):
        for text in ('password = ' + '"${DB_PASSWORD}"', 'password: ' + '"password"', "https://user:<token>" + AT + "host/x",
                     'api_key = "your-api-key-number-1"', "sk-" + "circle-fade-dot-container", 'type="password" name="field"'):
            with self.subTest(text=text):
                self.assertEqual(kinds(text), [])

    def test_only_addresses_of_people_are_found(self):
        self.assertEqual(kinds(f"write to {MAIL}"), ["email address"])
        for text in ("name@example.com", "a" + AT + "shop.test", "1+a" + AT + "users.noreply.github.com",
                     "git" + AT + "github.com:owner/repo.git", "logo" + AT + "2x.png", "left-pad" + AT + "1.3.0-beta.next",
                     "Co-Authored-By: Claude <noreply@anthropic.com>"):
            with self.subTest(text=text):
                self.assertEqual(kinds(text), [])

    def test_the_word_list_decides_case_and_whole_words(self):
        given = rules("mira   # a comment\n=ada\nRose\n# nobody\n\nx\nzo\u00eb\nirma")
        self.assertEqual(len(given.words), 5)
        self.assertEqual(len(given.warnings), 1)  # the single letter
        for text, found in {"call MIRA": 1, "miraNotes": 1, "ada wrote it": 1, "ada_notes": 1, "adapter": 0, "Rose": 1,
                            "ROSE": 1, "rose": 0, "nobody": 0, "ZOE\u0308": 1, "IRMA": 1, "\u0130rma": 1}.items():
            with self.subTest(text=text):
                self.assertEqual(len(kinds(text, given)), found)

    def test_a_finding_hides_everything_private_around_it(self):
        given = rules("mira\ndoe")
        findings = scan.scan_text(f"mirabelle doe {MAIL} {TOKEN}xyz", "x", given)
        self.assertEqual(len(findings), 5)
        for finding in findings:
            for private in ("mira", "belle", "doe", "jo.", "ghp", "a1B2", "xyz"):
                self.assertNotIn(private, finding.context)
        self.assertEqual(scan.hide("notes/mira-plan.md", given), "notes/[***]-plan.md")

    def test_control_characters_are_found(self):
        self.assertEqual(kinds("a\x00b\x1b"), ["control character 0x00", "control character 0x1B"])
        self.assertEqual(kinds("a\tb"), [])

    def test_exceptions(self):
        given = rules("anna", "word: hannah\nemail: @firm[.]org$\nword-file: /LICENSE$\nemail-file: /AUTHORS$\n"
                              "secret-file: /fakes[.]json$\ncontrol-file: [.]cast$")
        self.assertEqual(given.warnings, [])
        self.assertEqual(kinds("Hannah", given), [])
        self.assertEqual(len(kinds("Anna", given)), 1)
        self.assertEqual(kinds("info" + AT + "firm.org", given), [])
        for text, path, other in (("Anna", "app/LICENSE", "app/a.py"), (MAIL, "app/AUTHORS", "app/a.py"),
                                  (TOKEN, "app/fakes.json", "app/a.json"), ("\x1b", "app/demo.cast", "app/demo.txt")):
            with self.subTest(path=path):
                self.assertEqual(kinds(text, given, path=path), [])
                self.assertEqual(len(kinds(text, given, path=other)), 1)

    def test_exceptions_that_allow_too_much_are_ignored_with_a_warning(self):
        given = rules("anna", "word: an+a\nemail: .*\nemail: gmail\nsecret-file: .\nword-file: [.]js$\n"
                              "credential-file: [.]env$\nword: [\nnames: x\nword:\nemail: @protonmail[.]com$")
        self.assertEqual(len(given.warnings), 10)
        self.assertFalse(any(given.allowed.values()))
        self.assertNotIn("anna", " ".join(given.warnings))

    def test_a_very_long_line_does_not_take_long(self):
        start = time.perf_counter()
        self.assertEqual(kinds("a" * 100_000), [])
        self.assertEqual(len(kinds("a" * 50_000, rules("aa", "word: ab"))), 25_000)
        self.assertLess(time.perf_counter() - start, 5)


class DiffTest(unittest.TestCase):
    def test_an_added_line_that_looks_like_a_header_is_still_read(self):
        diff = "\n".join(["--- a/one.txt", "+++ b/one.txt", "@@ -1 +1,3 @@", "--- old", "+++ new", "+@@ -1 +1 @@", "+last",
                          "--- /dev/null", r'+++ "b/t\"wo.txt"', "@@ -0,0 +5 @@", "+x", r"\ No newline at end of file",
                          "--- /dev/null", "+++ b/with space.txt\t", "@@ -0,0 +1 @@", "+y", ""])
        self.assertEqual(list(scan.added_in(diff.encode("utf-8"))),
                         [("one.txt", 1, "++ new"), ("one.txt", 2, "@@ -1 +1 @@"), ("one.txt", 3, "last"),
                          ('t"wo.txt', 5, "x"), ("with space.txt", 1, "y")])

    def test_credential_files_are_known_by_name(self):
        given = rules("", "credential-file: /web/[.]npmrc$")
        for name in (".env", "a/.ENV.local", "keys/server.pem", "id_rsa", "app-service-account-1.json", ".npmrc"):
            self.assertTrue(scan.is_credential(name, "app", given), name)
        for name in (".env.example", "environment.py", "a/keyboard.json", "web/.npmrc"):
            self.assertFalse(scan.is_credential(name, "app", given), name)


@unittest.skipUnless(shutil.which("git"), "git is not installed")
class RepositoryTest(unittest.TestCase):
    def test_binary_notice(self):
        self.write({"notes.txt": TOKEN.encode("utf-16")})
        git = scan.git

        def translated(*args, **kwargs):
            return git(*args, **kwargs).replace(b"Binary files ", b"Binaerdateien ")

        with mock.patch.object(scan, "git", translated):
            self.assertIn("secret: GitHub token", self.run_scan()[1])

    @classmethod
    def setUpClass(cls):
        temporary = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temporary.cleanup)
        cls.empty = Path(temporary.name) / "app"
        subprocess.run(["git", "init", "-q", "--template=", str(cls.empty)], check=True, creationflags=NO_WINDOW)

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.home = Path(temporary.name).resolve()
        (self.home / "gitconfig").write_text("[user]\n name = Dev\n email = dev@example.com\n[diff]\n noprefix = true\n",
                                             encoding="utf-8")
        environment = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
        environment.update(HOME=str(self.home), USERPROFILE=str(self.home), GIT_CONFIG_NOSYSTEM="1",
                           GIT_CONFIG_GLOBAL=str(self.home / "gitconfig"))
        for patcher in (mock.patch.dict(os.environ, environment, clear=True),
                        mock.patch.object(scan, "HOME", self.home / ".commit-scan")):
            patcher.start()
            self.addCleanup(patcher.stop)
        self.repo = self.home / "app"
        shutil.copytree(self.empty, self.repo)
        self.message = self.home / "message.txt"
        self.message.write_text("Add a page\n", encoding="utf-8")

    def git(self, *arguments):
        result = subprocess.run(["git", "-C", str(self.repo), *arguments], capture_output=True, creationflags=NO_WINDOW)
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout.decode("utf-8")

    def write(self, files, stage=True):
        for name, content in files.items():
            path = self.repo / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content if isinstance(content, bytes) else content.encode("utf-8"))
        if stage:
            self.git("add", "-f", "--", *files)

    def words(self, text, name="words.txt"):
        (self.home / ".commit-scan").mkdir(exist_ok=True)
        (self.home / ".commit-scan" / name).write_text(text, encoding="utf-8")

    def run_scan(self, *arguments, repo=None):
        out, err = (io.TextIOWrapper(io.BytesIO(), encoding="utf-8") for _ in range(2))
        with mock.patch.multiple(sys, stdout=out, stderr=err,
                                 argv=[str(SCRIPT), "--repo", str(repo or self.repo), *map(str, arguments)]):
            try:
                code = scan.main()
            except SystemExit as stop:
                code = stop.code
        out.seek(0)
        return code, out.read()

    def commit(self, *more):
        return self.run_scan("--message-file", self.message, "--commit", *more)

    def commits(self):
        log = self.repo / ".git" / "logs" / "HEAD"
        return len(log.read_text(encoding="utf-8").splitlines()) if log.exists() else 0

    def test_wide_text_with_a_binary_ending(self):
        self.write({"notes.bin": TOKEN.encode("utf-16")})
        code, said = self.run_scan()
        self.assertEqual(code, 1, said)
        self.assertIn("secret: GitHub token", said)

    def test_as_a_program(self):
        """The one test that starts Python: the exit code and the word list in the home folder arrive."""
        self.words("mira\n")
        self.write({"page.md": "for Mira\n"})
        result = subprocess.run([sys.executable, "-B", str(SCRIPT), "--repo", str(self.repo)], capture_output=True,
                                creationflags=NO_WINDOW)
        self.assertEqual((result.returncode, result.stderr), (1, b""))
        self.assertIn(b'page.md:1  private word (line 1 of the word list)  "for [***]"', result.stdout)

    def test_a_clean_change_is_committed(self):
        self.write({"page.md": "hello\nworld\n"})
        code, said = self.run_scan("--message", "Add a page")
        self.assertEqual((code, self.commits()), (0, 0), said)  # without --commit it only scans
        self.assertNotIn("committed", said)
        code, said = self.commit()
        self.assertEqual((code, self.commits()), (0, 1), said)
        self.assertIn("read: 2 added lines in 1 changed files", said)
        self.assertIn("names were not checked", said)
        self.assertIn("committed: " + self.git("rev-parse", "HEAD").strip(), said)
        self.assertNotIn("not exactly what was scanned", said)
        self.assertEqual(self.git("log", "-1", "--format=%B").strip(), "Add a page")

    def test_a_bracket_in_the_message_is_not_the_name_of_the_commit(self):
        self.write({"page.md": "hello\n"})
        self.message.write_text("[fix deadbeef] Add a page\n", encoding="utf-8")
        code, said = self.commit()
        self.assertEqual(code, 0, said)
        self.assertIn("committed: " + self.git("rev-parse", "HEAD").strip(), said)

    def test_a_commit_that_git_does_not_name_is_not_called_clean(self):
        self.write({"page.md": "hello\n"})
        real = scan.subprocess.run

        def silent(command, **how):
            done = real(command, **how)
            return subprocess.CompletedProcess(command, done.returncode, b"", done.stderr) if "commit" in command else done
        with mock.patch.object(scan.subprocess, "run", silent):
            code, said = self.commit()
        self.assertEqual((code, self.commits()), (6, 1), said)
        self.assertIn("did not name the commit", said)
        self.assertNotIn("committed: ", said)

    def hook(self, name, line):
        path = self.repo / ".git" / "hooks" / name
        path.parent.mkdir(exist_ok=True)
        path.write_text("#!/bin/sh\n" + line + "\n", encoding="utf-8", newline="\n")
        path.chmod(0o755)

    def test_what_a_hook_adds_is_found_after_the_commit(self):
        self.words("mira\n")
        self.write({"page.md": "hello\n"})
        self.hook("pre-commit", f"echo 'write to {MAIL}' >> page.md && git add page.md")
        code, said = self.commit()
        self.assertEqual((code, self.commits()), (6, 1), said)
        self.assertIn("page.md:2  email address", said)
        self.hook("pre-commit", "exit 0")
        self.hook("prepare-commit-msg", 'echo "for Mira" > "$1"')
        self.write({"other.md": "hello\n"})
        code, said = self.commit()
        self.assertEqual(code, 6, said)
        self.assertNotIn("Mira", said)
        self.hook("prepare-commit-msg", 'echo "Signed" >> "$1"')
        self.hook("pre-commit", "printf '\\000\\001\\002' > made.bin && git add made.bin")
        self.write({"third.md": "hello\n"})
        code, said = self.commit()
        self.assertEqual(code, 0, said)
        self.assertIn("a hook of this repository added files that were not read: made.bin", said)

    def test_a_clean_file_that_came_in_after_the_scan_is_named(self):
        self.write({"page.md": "hello\n"})
        self.hook("pre-commit", "echo fine > other.md && git add other.md")
        code, said = self.commit()
        self.assertEqual((code, self.commits()), (0, 1), said)
        self.assertRegex(said, "note: the commit is not exactly what was scanned.* changed: other.md")

    def test_only_the_commit_that_was_made_can_be_taken_back(self):
        """The way of the skill: with the printed id, git refuses when another commit came on top."""
        self.write({"page.md": "hello\n"})
        self.git("commit", "-qm", "old")
        self.write({"page.md": "again\n"})
        self.hook("post-commit", "test -e .git/once || { touch .git/once; git commit -q --allow-empty -m other; }")
        code, said = self.commit()
        self.assertEqual((code, self.commits()), (0, 3), said)
        made = said.split("committed: ")[1].split()[0]
        self.assertEqual(made, self.git("rev-parse", "HEAD~1").strip())
        back = ["git", "-C", str(self.repo), "update-ref", "HEAD", made + "~1", made]
        self.assertNotEqual(subprocess.run(back, capture_output=True, creationflags=NO_WINDOW).returncode, 0)
        self.git("reset", "-q", "--soft", made)
        self.git(*back[3:])
        self.assertEqual(self.git("log", "--format=%s").split(), ["old"])
        self.assertEqual(self.git("diff", "--cached", "--name-only").split(), ["page.md"])

    def test_a_commit_that_cannot_be_started_is_not_called_committed(self):
        self.write({"page.md": "hello\n"})
        for error in (scan.GitError("git rev-parse: gone"), OSError("no memory")):
            with mock.patch.object(scan, "last_commit", side_effect=error):
                code, said = self.commit()
            self.assertEqual((code, self.commits()), (5, 0), said)
            self.assertIn("nothing was committed", said)
            self.assertNotIn("\ncommitted", said)

    def test_a_list_that_cannot_be_read_does_not_name_its_folder(self):
        (self.home / ".commit-scan" / "words.txt").mkdir(parents=True)
        code, said = self.run_scan()
        self.assertEqual(code, 2)
        self.assertIn("the word list cannot be read", said)
        self.assertNotIn(self.home.name, said)

    def test_a_finished_commit_that_cannot_be_read_again(self):
        self.words("app\n")
        self.write({"page.md": "hello\n"})
        self.hook("post-commit", "mv .git/HEAD .git/HEAD.old")
        code, said = self.commit()
        self.assertEqual((code, self.commits()), (6, 1), said)
        self.assertIn("could not be read again", said)
        self.assertNotIn("/app", said)

    @unittest.skipUnless(os.name == "nt", "only Windows starts programs from the current folder")
    def test_a_git_in_the_current_folder_is_not_started(self):
        self.write({"page.md": "hello\n"})
        shutil.copy(Path(os.environ["SystemRoot"]) / "System32" / "whoami.exe", self.home / "git.exe")
        environment = {key: value for key, value in os.environ.items() if key.lower() != "nodefaultcurrentdirectoryinexepath"}
        result = subprocess.run([sys.executable, "-B", str(SCRIPT), "--repo", str(self.repo)], capture_output=True,
                                cwd=self.home, env=environment, creationflags=NO_WINDOW)
        self.assertEqual(result.returncode, 0, result.stdout)

    def test_a_message_file_written_by_windows(self):
        for name, data in {"a.md": b"\xef\xbb\xbfAdd caf\xc3\xa9\n", "b.md": "Add caf\u00e9\n".encode("utf-16")}.items():
            self.write({name: "hello\n"})
            self.message.write_bytes(data)
            self.assertEqual(self.commit()[0], 0)
            self.assertEqual(self.git("log", "-1", "--format=%B").strip(), "Add caf\u00e9")

    def test_a_file_that_is_not_utf_8_is_named(self):
        self.words("ay\u015fe\n")
        self.write({"old.txt": "Ay\u015fe and a line that is long enough to be text for certain, also with one odd letter\n".encode("cp1254")})
        self.assertIn("note: not UTF-8, so a private word with other letters than a to z can be missed: old.txt", self.run_scan()[1])

    def test_all_before_the_first_commit(self):
        self.write({"page.md": "hello\n"})
        self.write({"page.md": f"hello\n{MAIL}\n"}, stage=False)
        code, said = self.commit("--all")
        self.assertEqual((code, self.commits()), (1, 0), said)

    def test_nothing_is_committed_when_something_is_found(self):
        self.words("mira\n")
        self.write({"ok.md": "fine\n", "notes/mira.md": f"one\n{TOKEN}\n{MAIL}\n"})
        self.message.write_text("Add a page\n\nas Mira asked\n", encoding="utf-8")
        code, said = self.commit()
        self.assertEqual((code, self.commits()), (1, 0), said)
        self.assertIn("FINDINGS: 4. Nothing was committed.", said)
        for place in ("notes/[***].md:2  secret: GitHub token", "notes/[***].md:3  email address",
                      "file name: notes/[***].md", "commit message, line 3"):
            self.assertIn(place, said)
        for private in ("mira", "Mira", TOKEN[:8], "jo.doe"):
            self.assertNotIn(private, said)

    def test_only_added_lines_count(self):
        """What was private before may stay for this scan, and it may leave: a line, a file, a credential file."""
        old = f"{MAIL}\nkeep\n"
        self.write({"stays.md": old, "line.md": old, "file.md": old, ".env": f"A={TOKEN}\n"})
        self.git("commit", "-qm", "old")
        self.write({"stays.md": old + "new\n", "line.md": "keep\n"})
        self.git("rm", "-q", "--cached", "file.md", ".env")
        code, said = self.commit()
        self.assertEqual((code, self.commits()), (0, 2), said)
        self.assertIn("read: 1 added lines in 4 changed files", said)

    def test_nothing_staged_is_not_clean(self):
        self.write({"page.md": "hello\n"}, stage=False)
        code, said = self.commit()
        self.assertEqual(code, 4)
        self.assertNotIn("clean", said)

    def test_a_folder_without_a_repository(self):
        (self.home / "empty").mkdir()
        code, said = self.run_scan(repo=self.home / "empty")
        self.assertEqual(code, 3)
        self.assertNotIn("clean", said)
        self.assertEqual(self.run_scan(repo=self.home / "absent")[0], 3)

    def test_wrong_use(self):
        for arguments in (["--commit"], ["--commit", "--message", "x"], ["--every", "--commit", "--message-file", self.message],
                          ["--message-file", self.home / "absent.txt"], ["--words", self.home / "absent.txt"]):
            self.assertEqual(self.run_scan(*arguments)[0], 2, arguments)

    def test_all_reads_and_commits_changes_that_are_not_staged(self):
        self.write({"page.md": "hello\n"})
        self.git("commit", "-qm", "old")
        self.write({"page.md": f"hello\n{MAIL}\n"}, stage=False)
        self.assertEqual(self.commit()[0], 4)
        self.assertEqual(self.commit("--all")[0], 1)
        self.write({"page.md": "hello\nagain\n"}, stage=False)
        code, said = self.commit("--all")
        self.assertEqual((code, self.commits()), (0, 2))
        self.assertNotIn("not exactly what was scanned", said)

    def test_a_credential_file_stops_the_commit_and_is_not_opened(self):
        self.write({".env": f"A={TOKEN}\n", "a b/.env.example": f"A={TOKEN}\n"})
        code, said = self.commit()
        self.assertEqual((code, self.commits()), (1, 0))
        self.assertIn("file: .env  credential file in the commit", said)
        self.assertIn("a b/.env.example:1  secret: GitHub token", said)
        self.assertIn("FINDINGS: 2.", said)

    def test_text_that_git_takes_for_binary_is_read(self):
        self.write({"odd.txt": b"x" * 200 + b"\x00\n" + MAIL.encode() + b"\n",
                    "wide.txt": f"one\r\n{MAIL}\r\n".encode("utf-16"),
                    "data.bin": bytes(range(256)) * 4, "data": bytes(range(256)) * 4})
        code, said = self.commit()
        self.assertEqual(code, 1)
        for text in ("odd.txt:1  control character 0x00", "odd.txt:2  email address", "wide.txt:2  email address",
                     "FINDINGS: 3.", "2 binary or very large files were not read: data, data.bin"):
            self.assertIn(text, said)
        self.git("rm", "-q", "--cached", "odd.txt", "wide.txt")
        self.assertIn("clean: 0 findings in what was read", self.run_scan()[1])

    def test_text_with_the_name_of_a_picture_is_read(self):
        picture = b"\x89PNG\r\n\x1a\n" + bytes(range(256)) * 40
        self.write({".gitattributes": "*.png -diff\n", "notes.png": f"one\n{TOKEN}\n", "real.png": picture, "photo.jpg": picture})
        for arguments in ((), ("--every",)):
            code, said = self.run_scan(*arguments)
            self.assertEqual(code, 1, said)
            for text in ("notes.png:2  secret: GitHub token", "FINDINGS: 1", "2 binary or very large files were not read: photo.jpg, real.png"):
                self.assertIn(text, said)

    def test_text_that_replaced_a_picture_is_read(self):
        self.write({"notes.png": bytes(range(256)) * 40})
        self.git("commit", "-qm", "old")
        self.write({"notes.png": f"one\n{TOKEN}\n"})
        code, said = self.run_scan()
        self.assertEqual(code, 1, said)
        self.assertIn("notes.png:2  secret: GitHub token", said)

    def test_a_file_name_is_masked_once_not_for_every_line(self):
        self.words("mira\n")
        self.write({"mira.md": "hello\n" * 499 + MAIL + "\n"})
        with mock.patch.object(scan, "hide", wraps=scan.hide) as hide:
            said = self.run_scan()[1]
        self.assertIn("  [***].md:500  email address", said)
        self.assertLess(hide.call_count, 20)

    def test_a_failed_git_commit_is_reported(self):
        self.write({"page.md": "hello\n"})
        self.message.write_text("\n", encoding="utf-8")
        code, said = self.commit()
        self.assertEqual((code, self.commits()), (5, 0), said)

    def test_every_tracked_file(self):
        self.assertEqual(self.run_scan("--every")[0], 4)
        self.write({"page.md": "hello\n"})
        code, said = self.run_scan("--every")
        self.assertEqual(code, 0)
        self.assertIn("read: 1 lines in 1 tracked files", said)
        self.write({"old.md": f"a\x0cb\n{MAIL}\n", "server.pem": "x\n"})
        self.git("commit", "-qm", "old")
        code, said = self.run_scan("--every")
        self.assertEqual(code, 1)
        for text in ("old.md:1  control character 0x0C", "old.md:2  email address", "file: server.pem", "FINDINGS: 3"):
            self.assertIn(text, said)

    def test_notes_about_the_author_and_a_list_inside_the_repository(self):
        self.words("mira\n")
        self.write({"page.md": "hello\n"})
        with (self.repo / ".git" / "config").open("a", encoding="utf-8") as config:
            config.write(f"[user]\n name = Mira\n email = {MAIL}\n")
        inside = self.repo / "words.txt"
        inside.write_text("mira\n", encoding="utf-8")
        code, said = self.run_scan("--words", inside)
        self.assertEqual(code, 0, said)
        for text in ("author name of this commit holds", "author email of this commit is a normal", "keep it outside"):
            self.assertIn(text, said)
        self.assertNotIn(MAIL, said)


if __name__ == "__main__":
    unittest.main()
