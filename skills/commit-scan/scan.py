"""Scan a change right before the git commit, and commit it only if nothing private is in it.

Reads the added lines, the names of added files and the commit message. Looks for the user's own private words,
email addresses, secret keys, credential files (by name, never opened) and control characters.
What it finds is printed masked: the word, address or key itself never reaches the screen.
"""

import argparse
import fnmatch
import os
import re
import subprocess
import sys
import unicodedata
from pathlib import Path
from typing import NamedTuple

os.environ["NoDefaultCurrentDirectoryInExePath"] = "1"  # Windows would start a git.exe that lies in the current folder
HOME = Path.home() / ".commit-scan"
HELP = """
the private word list (~/.commit-scan/words.txt), one word or name per line:
  anna          found in any case and inside other words: Anna, ANNA, annaNotes
  =anna         found in any case, but only as a whole word
  Rose          a capital letter: found only as Rose or ROSE, so "rose" stays free
  # text        a comment, also at the end of a line

the exceptions (~/.commit-scan/allowed.txt), one per line, "kind: regular expression":
  email: @mycompany\\.example$      email addresses that may stay
  word: hannah                     whole words that may stay although they hold a private word
  word-file: /LICENSE$             files where private words may stay
  email-file: /CONTRIBUTORS$       files where email addresses may stay
  secret-file: /tests/fakes\\.json$ files whose keys are not real
  control-file: \\.cast$            files that need control characters
  credential-file: /\\.npmrc$       files that only have the name of a credential file
A file is written as <folder of the repository>/<path in it>. A line that would allow far too much is ignored
and named in a warning. Both files are optional. Keep them outside every repository.

exit code: 0 clean (with --commit: committed), 1 findings, 2 wrong use, 3 the repository or the change
cannot be read, 4 nothing to scan, 5 git commit failed, 6 committed, but the finished commit holds something
that the scan would have stopped, or it could not be read again
"""

EMAIL = re.compile(r"(?<![\w.%+-])[\w.%+-]+@[\w.-]+\.[A-Za-z]{2,}")
# Not addresses of a person: placeholders, noreply, the login name of a git server, image sizes (@2x), package versions
EMAIL_FREE = re.compile(r"(?i)[@.]example\.(?:com|org|net)$|\.(?:example|test|invalid)$|@users\.noreply\.github\.com$"
                        r"|^no-?reply@|^git@|@\d+(?:\.\d+)?x\.[a-z]+$|@\d+\.\d+")
CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
SECRETS = {kind: re.compile(pattern) for kind, pattern in {
    "private key": r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY(?: BLOCK)?-----.*",
    "GitHub token": r"gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{40,}",
    "GitLab token": r"\bglpat-[A-Za-z0-9_-]{20,}",
    "sk- key": r"\bsk-(?=[A-Za-z_-]*\d)[A-Za-z0-9_-]{20,}",
    "Stripe key": r"\b[sr]k_live_[A-Za-z0-9]{16,}",
    "AWS key": r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b",
    "Google key": r"\bAIza[0-9A-Za-z_-]{35}|\bGOCSPX-[A-Za-z0-9_-]{20,}",
    "Slack token": r"\bxox[abcdeoprs]-[A-Za-z0-9-]{10,}",
    "npm token": r"\bnpm_[A-Za-z0-9]{36}\b",
    "PyPI token": r"\bpypi-[A-Za-z0-9_-]{50,}",
    "Hugging Face token": r"\bhf_[A-Za-z0-9]{30,}",
    "password in quotes": r"(?i)(?:password|passwd|passphrase|pwd)[\"']?\s*[:=]{1,3}\s*[\"'](?P<value>[^\"'\s•*]{6,})[\"']",
    "password of several words": r"(?<![A-Za-z0-9])(?:DB|DATABASE|POSTGRES|MYSQL|MONGO|REDIS|SMTP|MAIL|SSH|FTP|ROOT|ADMIN|KEYSTORE|VAULT|"
                                 r"BACKUP)_(?:PASSWORD|PASSWD|PASSPHRASE|PASS|PWD)[\"']?\s*[:=]\s*(?P<quote>[\"'])(?P<value>(?=\S+\s+\S)"
                                 r"(?![\"']\s*[+.,&)])(?!(?:(?!(?P=quote)).)*(?i:passw|passphrase|parola|\u015fifre|\byour\b))(?:(?!(?P=quote)).){6,})(?P=quote)",
    "key in quotes": r"(?i)(?:(?:api|auth|access|secret|private)[_-]?(?:key|token)|client[_-]?secret)[\"']?\s*[:=]{1,3}\s*"
                     r"[\"'](?P<value>(?=[^\"']*\d)[A-Za-z0-9_./+=-]{16,})[\"']",
    "password in an address": r"://[^/\s:@\"']{0,100}:(?P<value>[^/\s@\"']{3,100})@",
}.items()}
# $NAME, ${NAME}, $(command), <name>, {name}, %NAME%. A password can begin with these characters too.
PLACEHOLDER = re.compile(r"(?i)\$(?:[a-z_]+|[{(].*)|(?-i:\$[A-Z0-9_]+)|<.*>|\{.*\}|%\w+%|%[({].*|%[sdr]|your(?:[\s_.<-](?-i:[a-z0-9\s_.<>-]*|[A-Z0-9\s_.<>-]*)|(?:api|secret)?(?:password|pass|key|token|secret))?"
                         r"|(?:.*[\s_.-])?example(?:[\s_.-].*)?|.*(?-i:EXAMPLE(?:KEY)?)|[a-z_.-]*x{3}[x_.-]*|.*\.{3}|[\w-]{0,8}\.{3}[\w-]{0,8}|password|passwd|pass|secret|changeme")
CREDENTIAL_FILES = (".credentials.json", "credentials.json", ".git-credentials", ".npmrc", ".pypirc", ".netrc", "_netrc",
                    ".dev.vars", ".env", ".env.*", "key.properties", "id_rsa", "id_dsa", "id_ecdsa", "id_ed25519",
                    "*service-account*.json", "*service_account*.json", "*serviceaccount*.json", "*adminsdk*.json",
                    "*.pem", "*.key", "*.p12", "*.pfx", "*.ppk", "*.jks", "*.keystore", "*.kdbx")
SAMPLE_FILES = (".env.example", ".env.sample", ".env.template", ".env.dist")
BINARY_ENDINGS = set(".png .jpg .jpeg .gif .webp .avif .heic .ico .icns .bmp .tif .tiff .psd .ai .fig .pdf .zip .gz .xz .7z "
                     ".tar .jar .aab .apk .ipa .ttf .otf .woff .woff2 .mp3 .ogg .wav .mp4 .mov .webm .exe .dll .so .dylib "
                     ".bin .pyc .class .wasm .docx .xlsx .pptx".split())
LARGEST = 5 * 1024 * 1024
KINDS = ("email", "word", "word-file", "email-file", "secret-file", "control-file", "credential-file")
# An exception that covers one of these would switch the scan off nearly everywhere, so it is ignored.
PRIVATE_DOMAINS = ("gmail.com", "outlook.com", "hotmail.com", "icloud.com", "yahoo.com", "proton.me", "protonmail.com", "live.com",
                   "me.com", "gmx.de", "yandex.com")
ORDINARY_FILES = ("repo/src/index.js", "repo/src/app.ts", "repo/main.py", "repo/README.md", "repo/index.html", "repo/.env")
SAME_LETTER = str.maketrans({"İ": "i", "I": "i", "ı": "i"})
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


class GitError(Exception):
    pass


class ListError(Exception):
    """A list of the user cannot be read. The text names the list, not its folder: that holds the name of the account."""


class Finding(NamedTuple):
    where: str
    kind: str
    context: str


class Word(NamedTuple):
    line: int
    pattern: re.Pattern
    exact_case: bool


class Rules(NamedTuple):
    words: list
    allowed: dict
    warnings: list


def fold(text):
    """Lower case that keeps the length; the dotted and dotless i of Turkish count as one letter."""
    return text.translate(SAME_LETTER).lower()


def read_lines(path, name):
    """The lines of a list without comments, with their numbers; an absent file is an empty list."""
    try:
        text = unicodedata.normalize("NFC", path.read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        return []
    except OSError as error:
        raise ListError(f"{name} cannot be read ({error.strerror or 'error'})") from None
    except UnicodeDecodeError:
        raise ListError(f"{name} cannot be read (it is not UTF-8 text)") from None
    lines = ((number, re.split(r"(?:^|\s)#", line)[0].strip()) for number, line in enumerate(text.split("\n"), 1))
    return [(number, line) for number, line in lines if line]


def load_rules(words_path, allowed_path):
    words, plain, warnings = [], [], []
    for number, line in read_lines(words_path, "the word list"):
        whole, word = line.startswith("="), line.lstrip("=").strip()
        if len(word) < 2:
            warnings.append(f"line {number} of the word list is ignored: one letter would be found everywhere")
            continue
        exact = any(letter.isupper() for letter in word)
        spellings = {word, word.upper(), word.replace("i", "İ").upper()} if exact else {fold(word)}
        pattern = "(?:%s)" % "|".join(map(re.escape, sorted(spellings)))
        if whole:
            pattern = r"(?<![^\W_])" + pattern + r"(?![^\W_])"
        words.append(Word(number, re.compile(pattern), exact))
        plain.append(fold(word))

    allowed = {kind: [] for kind in KINDS}
    for number, line in read_lines(allowed_path, "the list of exceptions"):
        kind, _, text = (part.strip() for part in line.partition(":"))
        place = f"line {number} of the exceptions is ignored: "
        if kind not in allowed or not text:
            warnings.append(place + "it does not start with a known kind, see --help")
            continue
        try:
            pattern = re.compile(text, re.I)
        except re.error as error:
            warnings.append(f"{place}not a regular expression ({error})")
            continue
        if ((kind == "word" and any(pattern.fullmatch(word) for word in plain))
                or (kind == "email" and any(pattern.search("person@" + domain) for domain in PRIVATE_DOMAINS))
                or (kind.endswith("-file") and any(pattern.search(path) for path in ORDINARY_FILES))):
            warnings.append(place + "it would allow a private word, every address of a mail provider or ordinary files")
            continue
        allowed[kind].append(pattern)
    return Rules(words, allowed, warnings)


def grow(text, start, end, inside):
    """Widen a match over the neighbouring characters that belong to it."""
    while start > 0 and inside(text[start - 1]):
        start -= 1
    while end < len(text) and inside(text[end]):
        end += 1
    return start, end


def matches(text, rules):
    """Private words, addresses and secrets in one line, as (kind, start, end, matched text). A secret that overlaps
    another one has no kind: it is hidden, not reported."""
    folded, found = fold(text), []
    for word in rules.words:
        for match in word.pattern.finditer(text if word.exact_case else folded):
            found.append((f"private word (line {word.line} of the word list)", *match.span(), match.group()))
    for match in EMAIL.finditer(text):
        if not EMAIL_FREE.search(match.group()):
            found.append(("email address", *match.span(), match.group()))
    taken = []
    for kind, pattern in SECRETS.items():
        for match in pattern.finditer(text):
            start, end = match.span()
            if "value" in pattern.groupindex and PLACEHOLDER.fullmatch(match["value"]):
                continue
            overlaps = any(start < other_end and end > other_start for other_start, other_end in taken)
            taken.append((start, end))
            found.append(("" if overlaps else "secret: " + kind, start, end, match.group()))
    return found


def positions(text, found):
    """For every character, whether it belongs to a match or to the rest of its word or key."""
    hidden = [False] * len(text)
    for kind, first, last, _ in found:
        secret = not kind or kind.startswith("secret")
        if not secret and all(hidden[first:last]):  # its word is hidden already
            continue
        inside = (lambda letter: letter not in " \t\"'`<>()") if secret else str.isalnum
        first, last = grow(text, first, last, inside)
        hidden[first:last] = [True] * (last - first)
    return hidden


def mask(text, hidden, start=0, end=None):
    """The text from start to end without what is hidden."""
    end = len(text) if end is None else end
    parts = []
    for at in range(start, end):
        if not hidden[at]:
            parts.append(text[at] if text[at].isprintable() else " ")
        elif at == start or not hidden[at - 1]:
            parts.append("[***]")
    return "".join(parts).strip()


def hide(text, rules):
    text = unicodedata.normalize("NFC", text)
    return mask(text, positions(text, matches(text, rules)))


def scan_text(text, where, rules, path="", control=True):
    """Findings in one line. path is <folder of the repository>/<path>, for the exceptions of one file."""
    text = unicodedata.normalize("NFC", text)

    def free(kind, value=path):
        return bool(value) and any(pattern.search(value) for pattern in rules.allowed[kind])

    found = matches(text, rules)
    hidden = positions(text, found)
    findings, first, last, allowed = [], 0, 0, False
    for kind, start, end, value in found:
        if not kind:
            continue
        if kind.startswith("private word"):
            if not first <= start < end <= last:  # not in the same whole word as the match before
                first, last = grow(text, start, end, str.isalnum)
                allowed = any(pattern.fullmatch(fold(text[first:last])) for pattern in rules.allowed["word"])
            if allowed or free("word-file"):
                continue
        elif kind == "email address":
            if free("email", value) or free("email-file"):
                continue
        elif free("secret-file"):
            continue
        findings.append(Finding(where, kind, mask(text, hidden, max(0, start - 20), min(len(text), end + 20))))
    if control and not free("control-file"):
        for match in CONTROL.finditer(text):
            context = mask(text, hidden, max(0, match.start() - 20), min(len(text), match.end() + 20))
            findings.append(Finding(where, "control character 0x%02X" % ord(match.group()), context))
    return findings


def git(repo, *arguments, check=True, given=b""):
    result = subprocess.run(["git", "-c", "core.quotepath=off", "-C", str(repo), *arguments], capture_output=True,
                            input=given, creationflags=NO_WINDOW)
    if check and result.returncode:
        said = result.stderr.decode("utf-8", "replace").strip().splitlines()
        raise GitError(f"git {arguments[0]}: {said[0] if said else f'exit code {result.returncode}'}")
    return result.stdout


def names_in(output):
    return [name for name in output.decode("utf-8", "replace").split("\0") if name]


def unquote(name):
    """The file name of a diff header: git puts a tab behind a name with spaces and quotes a name with odd letters."""
    name = name.rstrip("\t")
    if not name.startswith('"'):
        return name
    codes = {"a": "\a", "b": "\b", "t": "\t", "n": "\n", "v": "\v", "f": "\f", "r": "\r"}
    return re.sub(r"\\([0-7]{3}|.)", lambda m: chr(int(m[1], 8)) if len(m[1]) == 3 else codes.get(m[1], m[1]), name[1:-1])


def added_in(diff):
    """(file, line number, text) of every added line. The counts in the hunk header say where a hunk ends, so an
    added line that itself begins with "++ " is not taken for the name of the next file."""
    name, number, old, new = None, 0, 0, 0
    for line in diff.decode("utf-8", "replace").split("\n"):
        if old > 0 or new > 0:
            if line.startswith("+"):
                if name is not None:
                    yield name, number, line[1:].rstrip("\r")
                number, new = number + 1, new - 1
            elif line.startswith("-"):
                old -= 1
            elif not line.startswith("\\"):
                number, old, new = number + 1, old - 1, new - 1
        elif line.startswith("+++ "):
            name = None if line == "+++ /dev/null" else unquote(line[4:])
            name = name[2:] if name else None
        elif line.startswith("@@ "):
            counts = re.match(r"@@ -\d+(?:,(\d+))? \+(\d+)(?:,(\d+))? @@", line)
            old, number, new = int(counts[1] or 1), int(counts[2]), int(counts[3] or 1)


def decode(data):
    """Text of a file, or None for real binary data. Text with a few stray bytes is still text."""
    if data[:2] in (b"\xff\xfe", b"\xfe\xff"):  # git calls UTF-16 binary, a Windows shell writes it
        return data.decode("utf-16", "replace")
    text = data.decode("utf-8", "replace")
    broken = text.count("\ufffd") + len(CONTROL.findall(text))
    return text if broken <= max(2, len(text) * 0.02) else None


def numbered(text):
    """The lines of a text with their numbers. Only a line feed ends a line, so no control character gets lost."""
    lines = text.split("\n")
    if not lines[-1]:
        lines.pop()
    return enumerate((line.rstrip("\r") for line in lines), 1)


def is_binary_name(name):
    return Path(name).suffix.lower() in BINARY_ENDINGS


def is_binary(name, start):
    """A name like picture.png and a beginning that is no text. The name alone is not enough: anybody can choose it."""
    return is_binary_name(name) and decode(start[:8192]) is None


def is_credential(name, folder, rules):
    base = name.rsplit("/", 1)[-1].lower()
    return (any(fnmatch.fnmatchcase(base, pattern) for pattern in CREDENTIAL_FILES) and base not in SAMPLE_FILES
            and not any(pattern.search(f"{folder}/{name}") for pattern in rules.allowed["credential-file"]))


def scan_name(name, folder, rules):
    return scan_text(name, "file name: " + hide(name, rules), rules, f"{folder}/{name}", control=False)


class Report(NamedTuple):
    findings: list
    lines: int
    names: int
    unread: list
    garbled: list  # files with lines that are not UTF-8: a word with such a letter in it is not recognised there
    changed: dict = {}  # name: (mode, content id, state) of every changed file


def last_commit(repo):
    """The commit that the next one builds on; before the first commit, the name that git has for an empty folder."""
    return (git(repo, "rev-parse", "-q", "--verify", "HEAD", check=False)
            or git(repo, "hash-object", "-t", "tree", "--stdin")).decode().strip()


def scan_change(repo, everything, rules, since=None, until="HEAD"):
    """Scan what `git commit` (or, with everything, `git commit -a`) would add; with since, what was committed after it.
    None if there is nothing."""
    what = [since, until] if since else [last_commit(repo)] if everything else ["--cached"]
    base = ["diff", *what, "--no-renames", "--no-relative"]
    raw = names_in(git(repo, *base, "--raw", "--no-abbrev", "-z"))  # ":<old mode> <mode> <old id> <id> <state>", name, ...
    contents = {name: tuple(details.split()[i] for i in (1, 3, 4)) for details, name in zip(raw[::2], raw[1::2])}
    changed = {name: state for name, (_, _, state) in contents.items()}
    if not changed:
        return None
    findings, unread = [], []
    for name, state in changed.items():
        if state == "A":
            findings += scan_name(name, repo.name, rules)
    credentials = [name for name in changed if is_credential(name, repo.name, rules)]
    findings += [Finding("file: " + hide(name, rules), "credential file in the commit", "not opened")
                 for name in credentials if changed[name] != "D"]

    # git is never asked for the content of a credential file. The other options undo personal diff settings.
    paths = ["--", ".", *(":(exclude,literal)" + name for name in credentials)]
    patch = [*base, "-U0", "--inter-hunk-context=0", "--no-color", "--no-ext-diff", "--no-textconv", "--submodule=short",
             "--src-prefix=a/", "--dst-prefix=b/"]
    diff = git(repo, *patch, *paths)
    lines = list(added_in(diff))
    # Only a change with a binary file in it needs the second look that says which file that is.
    numbers = names_in(git(repo, *base, "--no-textconv", "--numstat", "-z", *paths)) if b"\nBinary files " in diff else []
    # Git looks into a new file unless .gitattributes calls it binary: then a name like notes.png can hold any text.
    # A changed file is binary for git when only its old content was.
    named = "\0".join(name for *_, name in (entry.split("\t", 2) for entry in numbers) if is_binary_name(name) and changed[name] == "A")
    marks = names_in(git(repo, "check-attr", "-z", "--stdin", "diff", given=named.encode("utf-8"))) if named else []
    seen_by_git = {name for name, mark in zip(marks[::3], marks[2::3]) if mark in ("unspecified", "set")}
    for entry in numbers:
        added, _, name = entry.split("\t", 2)
        if added != "-" or changed[name] == "D":
            continue
        data = b"" if name in seen_by_git else (
            (repo / name).read_bytes() if everything else
            git(repo, "cat-file", "blob", (until + ":" if since else ":") + name))
        text = decode(data) if data and not is_binary(name, data) else None
        if text is None:
            unread.append(name)
        elif data[:2] in (b"\xff\xfe", b"\xfe\xff"):
            lines += [(name, number, line) for number, line in numbered(text)]
        else:
            lines += added_in(git(repo, *patch, "--text", "--", ":(literal)" + name))
    shown = {name: hide(name, rules) for name in {name for name, _, _ in lines}}
    for name, number, line in lines:
        findings += scan_text(line, f"{shown[name]}:{number}", rules, f"{repo.name}/{name}")
    garbled = list(dict.fromkeys(name for name, _, line in lines if "\ufffd" in line))
    return Report(findings, len(lines), len(changed), unread, garbled, contents)


def scan_tracked(repo, rules):
    """Scan the present content of every tracked file, not the old commits. None if there is no file."""
    findings, unread, garbled, lines, names = [], [], [], 0, 0
    for entry in names_in(git(repo, "ls-files", "-s", "-z")):
        details, name = entry.split("\t", 1)
        names += 1
        findings += scan_name(name, repo.name, rules)
        shown = hide(name, rules)
        if is_credential(name, repo.name, rules):
            findings.append(Finding("file: " + shown, "credential file is tracked", "not opened"))
            continue
        if details[:3] != "100":  # a link or a submodule: its content is not in this repository
            continue
        path = repo / name
        try:
            with path.open("rb") as file:
                start = file.read(8192)
                text = None if is_binary(name, start) or path.stat().st_size > LARGEST else decode(start + file.read())
        except OSError:
            text = None
        if text is None:
            unread.append(name)
            continue
        if "\ufffd" in text:
            garbled.append(name)
        for number, line in numbered(text):
            lines += 1
            findings += scan_text(line, f"{shown}:{number}", rules, f"{repo.name}/{name}")
    return Report(findings, lines, names, unread, garbled) if names else None


def author_notes(repo, rules):
    """What the commit will say about its author, without printing it."""
    ident = git(repo, "var", "GIT_AUTHOR_IDENT", check=False).decode("utf-8", "replace")
    person = re.match(r"(.*) <(.*)> ", ident)
    if not person:
        return ["git knows no author name and email address yet"]
    notes = []
    if any(kind.startswith("private word") for kind, *_ in matches(unicodedata.normalize("NFC", person[1]), rules)):
        notes.append("the author name of this commit holds a word from your list")
    if not EMAIL_FREE.search(person[2]) and not any(p.search(person[2]) for p in rules.allowed["email"]):
        notes.append("the author email of this commit is a normal address; everyone who gets the repository can read it")
    return notes


def show(report, rules, limit=100):
    for finding in report.findings[:limit]:
        print(f"  {finding.where}  {finding.kind}  \"{finding.context}\"")
    if len(report.findings) > limit:
        print(f"  and {len(report.findings) - limit} more")


def differences(scanned, made):
    """Names of the files that are not in the commit as they were scanned."""
    def same(before, after):  # git has no content id yet for a change that is not staged (--all)
        return before == after or bool(before and after and not before[1].strip("0") and before[2] == after[2])

    return [name for name in {**scanned, **made} if not same(scanned.get(name), made.get(name))]


def commit(repo, options, rules, scanned):
    """Commit, then scan the finished commit: a hook of the repository can change the files and the message on the way."""
    try:
        before = last_commit(repo)
        result = subprocess.run(["git", "-C", str(repo), "commit", *(["-a"] if options.all else []), "-F", "-"],
                                input=options.message_bytes, capture_output=True, creationflags=NO_WINDOW)
    except (GitError, OSError) as error:
        print(f"git commit could not be started, nothing was committed ({hide(str(error), rules)})")
        return 5
    if result.returncode:
        said = (result.stdout + result.stderr).decode("utf-8", "replace").strip()
        print(f"git commit failed (exit code {result.returncode}):\n" + "\n".join(hide(l, rules) for l in said.splitlines()))
        return 5
    # "[main 1a2b3c4] Add a page": from here on this commit is meant, not HEAD, which another program may have moved.
    said = re.search(rb"^\[[^\n]*? ([0-9a-f]{4,64})\] ", result.stdout, re.M)
    if not said:
        raise GitError("git did not name the commit it made")
    made = git(repo, "rev-parse", "-q", "--verify", said[1].decode() + "^{commit}").decode().strip()
    print("committed: " + made)
    report = scan_change(repo, False, rules, since=before, until=made) or Report([], 0, 0, [], [])
    other = differences(scanned.changed, report.changed)
    if other:
        print(f"note: the commit is not exactly what was scanned. A hook of this repository, or another program that staged files "
              f"at the same moment, changed: {', '.join(hide(name, rules) for name in other[:5])}{', ...' if other[5:] else ''}")
    for what, names, known in (("were not read", report.unread, scanned.unread), ("are not UTF-8", report.garbled, scanned.garbled)):
        added = [hide(name, rules) for name in names if name not in known]
        if added:
            print(f"note: a hook of this repository added files that {what}: {', '.join(added)}")
    for number, line in numbered(git(repo, "log", "-1", "--format=%B", made, "--").decode("utf-8", "replace")):
        report.findings.extend(scan_text(line, f"commit message, line {number}", rules))
    if not report.findings:
        return 0
    print(f"FINDINGS AFTER THE COMMIT: {len(report.findings)}. A hook of this repository, or another program that staged "
          "files at the same moment, changed the commit after the scan. Do not push it.")
    show(report, rules)
    return 6


def arguments():
    parser = argparse.ArgumentParser(description=__doc__, epilog=HELP, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--repo", type=Path, default=Path.cwd(), help="folder of the repository (default: this folder)")
    message = parser.add_mutually_exclusive_group()
    message.add_argument("--message", default="", help="the commit message, to scan it too")
    message.add_argument("--message-file", type=Path, help="a file with the commit message")
    parser.add_argument("--commit", action="store_true", help="commit with the message file if the scan is clean")
    parser.add_argument("--all", action="store_true", help="like git commit -a: also changes that are not staged")
    parser.add_argument("--every", action="store_true", help="scan every tracked file instead of a change")
    parser.add_argument("--words", type=Path, default=HOME / "words.txt", help="another private word list")
    parser.add_argument("--allowed", type=Path, default=HOME / "allowed.txt", help="another list of exceptions")
    options = parser.parse_args()
    if options.commit and (options.every or not options.message_file):
        parser.error("--commit needs --message-file and does not go with --every")
    if options.every and (options.all or options.message or options.message_file):
        parser.error("--every reads the tracked files, it takes no message and no --all")
    for path, given in ((options.words, "--words"), (options.allowed, "--allowed")):
        if path.parent != HOME and not path.is_file():
            parser.error(f"{given}: no such file")
    if options.message_file:
        try:
            data = options.message_file.read_bytes()
            wide = data[:2] in (b"\xff\xfe", b"\xfe\xff")
            options.message = data.decode("utf-16" if wide else "utf-8-sig", "replace")
            # These go to git, not the file: somebody may change it after the scan.
            options.message_bytes = options.message.encode("utf-8") if wide else data.removeprefix(b"\xef\xbb\xbf")
        except OSError as error:
            parser.error(f"--message-file cannot be read ({error.strerror})")
    return options


def main():
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    options = arguments()
    try:
        rules = load_rules(options.words, options.allowed)
    except ListError as error:
        print(error)
        return 2
    try:
        repo = Path(git(options.repo, "rev-parse", "--show-toplevel").decode("utf-8", "replace").strip()).resolve()
        report = scan_tracked(repo, rules) if options.every else scan_change(repo, options.all, rules)
    except (GitError, OSError) as error:
        print(f"not scanned, the repository or the change cannot be read ({hide(str(error), rules)})")
        return 3

    for warning in rules.warnings:
        print("warning: " + warning)
    for path in (options.words, options.allowed):
        if path.is_file() and path.resolve().is_relative_to(repo):
            print(f"warning: {path.name} is inside this repository; keep it outside, so that it is never committed")
    if report is None:
        print("nothing scanned: there is no tracked file" if options.every else
              "nothing scanned: no change is staged. Run `git add -- <paths>` first, then scan again.")
        return 4

    if options.every:
        print(f"read: {report.lines} lines in {report.names} tracked files of {hide(repo.name, rules)}, and the file names")
    else:
        print(f"read: {report.lines} added lines in {report.names} changed files of {hide(repo.name, rules)}, "
              f"the names of new files{', the commit message' if options.message else ''}")
        for number, line in numbered(options.message):
            report.findings.extend(scan_text(line, f"commit message, line {number}", rules))
        if not options.message:
            print("note: no commit message was given, so it was not scanned")
    print(f"looked for: {len(rules.words)} private words, email addresses, {len(SECRETS)} kinds of secret, "
          f"credential files, control characters")
    if not rules.words:
        print(f"note: names were not checked, there is no private word in {options.words.name}")
    if report.unread:
        names = ", ".join(hide(name, rules) for name in report.unread[:5])
        print(f"note: {len(report.unread)} binary or very large files were not read: {names}{', ...' if report.unread[5:] else ''}")
    if report.garbled:
        names = ", ".join(hide(name, rules) for name in report.garbled[:5])
        print(f"note: not UTF-8, so a private word with other letters than a to z can be missed: {names}"
              f"{', ...' if report.garbled[5:] else ''}")
    if not options.every:
        for note in author_notes(repo, rules):
            print("note: " + note)

    if report.findings:
        print(f"FINDINGS: {len(report.findings)}{'' if options.every else '. Nothing was committed.'}")
        show(report, rules)
        return 1
    print("clean: 0 findings" + (" in what was read" if report.unread else ""))
    if options.commit:
        try:
            return commit(repo, options, rules, report)
        except (GitError, OSError) as error:
            print(f"committed, but the finished commit could not be read again ({hide(str(error), rules)}). Do not push it yet.")
            return 6
    return 0


if __name__ == "__main__":
    sys.exit(main())
