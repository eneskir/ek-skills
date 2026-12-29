"""Move files and folders to the Windows Recycle Bin instead of deleting them, and prove that they arrived.

    python recycle.py --dry-run <path> [<path> ...]    check and show the plan, change nothing
    python recycle.py <path> [<path> ...]              check again, move, prove

    --log FILE            add one JSON line for each step to FILE
    --allow-credentials   the user has seen the names of the credential files inside and still wants them moved
    --shorten-names       shorten long names inside a folder so that Windows can move it; needs --log for the old names

Paths in ~/.recycle-bin-keep.txt, one per line, are never moved. Exit code: 0 everything is proven to be in the bin
(or the dry run found nothing against it), 1 refused and nothing changed, 2 something changed but not everything is
proven. The bin is never emptied and nothing is deleted for good.
"""

import argparse
import datetime
import fnmatch
import itertools
import json
import os
import re
import stat
import string
import sys
import time
import traceback
from dataclasses import dataclass, field
from pathlib import Path
from typing import NamedTuple

if sys.platform == "win32":
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import find_lock
    import windows_bin

KEEP_FILE = "~/.recycle-bin-keep.txt"
LONGEST_PATH = 259  # one more, and Windows deletes for good instead of using the bin (measured on Windows 11)
PROOF_SECONDS = 10  # Windows sometimes writes the record a moment after the move
SHOWN = 8
RAW = "\\\\?\\"  # reads names as they are on the disk, long ones too
NAME_SURROGATE = 0x20000000  # the bit every kind of link has in its reparse tag
NOT_ON_THIS_DISK = 0x1000 | 0x40000 | 0x400000  # offline, recall on open, recall on read
CREDENTIALS = [".env", ".env.*", ".dev.vars", ".dev.vars.*", "credentials.json", ".credentials.json", ".git-credentials",
               ".npmrc", ".pypirc", ".netrc", "_netrc", "key.properties", "*.pem", "*.key", "*.p12", "*.pfx", "*.ppk",
               "*.jks", "*.keystore", "*.kdbx", "id_rsa", "id_dsa", "id_ecdsa", "id_ed25519", "*service-account*.json",
               "*service_account*.json", "*serviceaccount*.json"]
NOT_CREDENTIALS = ["*.example", "*.sample", "*.template"]
DOWNLOADED = {"node_modules", "site-packages"}  # packages bring public certificates and sample keys
OWN_EVEN_THERE = {".env", ".env.local"}  # written by hand while somebody tries out a package


@dataclass
class Item:
    path: str
    is_folder: bool = False
    files: int = 0
    folders: int = 0
    size: int = 0
    times: int = 0  # all times of change added up: shows a file that was replaced by one of the same size
    longest: str = ""
    names: set = field(default_factory=set)
    links: list = field(default_factory=list)
    credentials: list = field(default_factory=list)
    unreadable: list = field(default_factory=list)
    elsewhere: list = field(default_factory=list)
    odd_names: list = field(default_factory=list)
    repositories: list = field(default_factory=list)

    @property
    def content(self):
        return self.files, self.folders, self.size

    @property
    def drive(self):
        return self.path[:2].upper()


class Outcome(NamedTuple):
    item: Item
    record: str | None  # the proof: name of the item's record in the bin
    changed: bool
    problem: str | None


def key(path):
    return os.path.normcase(path).rstrip("\\")


def units(path):
    """The length of a path as Windows counts it: an emoji is two."""
    return len(path.encode("utf-16-le", "surrogatepass")) // 2


def is_same_or_inside(path, folder):
    return key(path) == key(folder) or key(path).startswith(key(folder) + "\\")


def is_credential(name):
    name = name.lower()
    return (any(fnmatch.fnmatchcase(name, pattern) for pattern in CREDENTIALS)
            and not any(fnmatch.fnmatchcase(name, pattern) for pattern in NOT_CREDENTIALS))


def is_odd(name):
    """A name that Windows changes on the way (ends with a dot or a space, or is reserved such as nul)."""
    return os.path.abspath("C:\\" + name) != "C:\\" + name


def is_link(info):
    return bool(info.st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT and info.st_reparse_tag & NAME_SURROGATE)


def inspect(path):
    """Count and measure an item without following links or opening a file."""
    item = Item(path, longest=path)

    def look(path, info, in_packages):
        """True when the path is a folder to go into."""
        item.longest = max(item.longest, path, key=units)
        if is_odd(os.path.basename(path)):
            item.odd_names.append(path)
        if is_link(info):
            item.links.append(path)
            return False
        if stat.S_ISDIR(info.st_mode):
            return True
        item.files += 1
        item.size += info.st_size
        item.times += info.st_mtime_ns
        if info.st_file_attributes & NOT_ON_THIS_DISK:
            item.elsewhere.append(path)
        if is_credential(os.path.basename(path)) and (not in_packages or os.path.basename(path).lower() in OWN_EVEN_THERE):
            item.credentials.append(path)
        return False

    item.is_folder = look(path, os.lstat(RAW + path), False)
    waiting = [(path, False)] if item.is_folder else []
    while waiting:
        folder, in_packages = waiting.pop()
        try:
            # The size in a folder listing can be old: a hard link, a file that is being written. lstat asks the file.
            entries = [(entry.name, entry.stat(follow_symlinks=False) if entry.is_dir(follow_symlinks=False)
                        else os.lstat(entry.path)) for entry in os.scandir(RAW + folder)]
        except OSError:
            item.unreadable.append(folder)
            continue
        for name, info in entries:
            if name.lower() == ".git":
                item.repositories.append(folder)
            inner = folder + "\\" + name
            item.names.add(inner)
            if look(inner, info, in_packages):
                item.folders += 1
                waiting.append((inner, in_packages or name.lower() in DOWNLOADED))
    return item


def locate(text):
    """(full path, None) of an existing item on a disk of this computer, or (text, why not)."""
    if text.replace("/", "\\").startswith("\\\\"):
        return text, "a network or device path has no Recycle Bin; give a plain path such as D:\\folder\\file"
    names = [name for name in re.split(r"[\\/]", text) if name not in ("", ".", "..")]
    if any(is_odd(name) for name in names if not re.fullmatch("[A-Za-z]:", name)):
        return text, "a name in it ends with a dot or a space or is reserved (nul); Windows would look at another item"
    path = os.path.abspath(text)
    if not re.match(r"[A-Za-z]:\\[^:]*$", path):
        return text, "not a plain file or folder"
    if not windows_bin.is_fixed_drive(path[:2]):
        return path, "not on a fixed disk of this computer; Windows has no Recycle Bin there and would delete it for good"
    if not os.path.lexists(path):
        return path, "not found" + (" (name each item; * and ? are not expanded)" if re.search(r"[*?]", path) else "")
    if not is_link(os.lstat(path)):
        real = os.path.realpath(path)
        if key(real) != key(path):
            return path, f"this is another name for {real}; check that this is what the user meant and give that path"
        path = real
    return path, None


def protected_folders():
    """(folders that may not be moved themselves, folders whose content may not be moved either)"""
    system = {os.environ[name] for name in ("SystemRoot", "ProgramFiles", "ProgramFiles(x86)", "ProgramW6432")
              if os.environ.get(name)}
    own = {os.environ[name] for name in ("ProgramData", "PUBLIC", "TEMP", "TMP", "OneDrive", "OneDriveConsumer",
                                         "OneDriveCommercial") if os.environ.get(name)}
    everything = system | own | windows_bin.known_folders() | {os.path.expanduser("~")}
    return tuple({os.path.realpath(folder) for folder in folders if not folder.startswith("\\\\")}
                 for folders in (everything, system))


def kept_path(line):
    """The path on a line of the keep list. " #" starts a comment, unless a folder with that name, "Music #1", exists."""
    def full(text):
        return os.path.expandvars(os.path.expanduser(text.strip().strip('"')))

    return full(line) if os.path.lexists(full(line)) else full(re.split(r"\s#", line)[0])


def read_keep_list(file):
    """(paths, problems). A line that cannot be understood is a problem, since it was written to protect something."""
    try:
        data = Path(file).expanduser().read_bytes()
    except FileNotFoundError:
        return [], []
    except OSError as error:
        return [], [f"cannot be read ({error.strerror})"]
    try:
        text = data.decode("utf-16" if data[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8-sig")
    except UnicodeDecodeError:
        return [], ["is not UTF-8 text; save it as UTF-8"]
    paths, problems = [], []
    for number, line in enumerate(text.splitlines(), 1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        path = kept_path(line)
        if re.search(r'[*?"<>|]', path):
            problems.append(f'line {number} holds one of the characters * ? " < > |, which no path has; name the folder itself')
        elif re.match(r"[A-Za-z]:[\\/]", path):
            paths += {os.path.abspath(path), os.path.realpath(path)}
        else:
            problems.append(f"line {number} is not a full path such as D:\\folder")
    return paths, problems


def protection(path, protected, closed, keep):
    """Why this place may not be moved, or None."""
    parts = key(path).split("\\")
    if len(parts) == 1:
        return "a whole drive is never moved"
    if parts[1] in ("$recycle.bin", "system volume information"):
        return "this belongs to Windows"
    if ".git" in parts:
        return "a .git folder holds the history of a project; it is not moved alone or in part"
    for folder in closed:
        if is_same_or_inside(path, folder):
            return f"inside {folder}, which belongs to Windows or to installed programs"
    for folder in protected:
        if is_same_or_inside(folder, path):
            return f"is or contains {folder}, a folder that Windows or the user account needs"
    homes = os.path.dirname(os.path.expanduser("~"))
    if key(os.path.dirname(path)) == key(homes):
        return "the home folder of a user account"
    for kept in keep:
        if is_same_or_inside(path, kept) or is_same_or_inside(kept, path):
            return f"{kept} is on the user's keep list ({KEEP_FILE})"
    if is_same_or_inside(os.getcwd(), path):
        return "this command was started inside it; run it from another folder"
    return None


def some(paths):
    return ", ".join(paths[:SHOWN]) + (f" and {len(paths) - SHOWN} more" if len(paths) > SHOWN else "")


def count(number, noun):
    return f"{number} {noun}{'' if number == 1 else 's'}"


def content_problems(item, allow_credentials, shorten_names):
    if item.links:
        yield f"holds {count(len(item.links), 'link')} (junction or symlink) to another place: {some(item.links)}"
    if item.unreadable:
        yield f"{count(len(item.unreadable), 'folder')} inside cannot be read: {some(item.unreadable)}"
    if item.elsewhere:
        yield (f"holds {count(len(item.elsewhere), 'file')} whose content is not on this disk (online only), so the bin would "
               f"not keep it: {some(item.elsewhere)}")
    if item.odd_names:
        yield (f"holds {count(len(item.odd_names), 'name')} that Windows cannot move, because it ends with a dot or a space "
               f"or is reserved (nul): {some(item.odd_names)}")
    if item.credentials and not allow_credentials:
        yield (f"{count(len(item.credentials), 'credential file')} by name: {', '.join(item.credentials)}\n      Show the user "
               "these names; if they still want it moved, run again with --allow-credentials")
    if units(item.path) > LONGEST_PATH:
        yield f"its path has {units(item.path)} characters; Windows deletes for good above {LONGEST_PATH}"
    elif units(item.longest) > LONGEST_PATH and not shorten_names:
        yield (f"a path inside has {units(item.longest)} characters; Windows deletes for good above {LONGEST_PATH}. "
               f"--shorten-names with --log FILE makes long names inside shorter: {item.longest}")


def room_problems(drive, items, state):
    size = sum(item.size for item in items)
    if state.is_off:
        yield drive, "the Recycle Bin is switched off on this drive; Windows would delete for good"
        return
    too_large = [item for item in items if item.size > state.capacity]
    for item in too_large:
        yield item.path, f"larger than the whole bin of {drive} ({amount(item.size)} of {amount(state.capacity)}); " \
                         "Windows would delete it for good"
    if not too_large and state.used + size > state.capacity:
        yield drive, (f"no room in the bin ({amount(state.used)} used and {amount(size)} more, limit {amount(state.capacity)}); "
                      "Windows would delete the oldest items in it for good. Only the user empties the bin")


def amount(size):
    for unit in ("bytes", "KB", "MB", "GB"):
        if size < 1024 or unit == "GB":
            return count(size, "byte") if unit == "bytes" else f"{size:.1f} {unit}"
        size /= 1024


def make_plan(texts, allow_credentials=False, shorten_names=False, keep_file=KEEP_FILE):
    """(items, problems); a problem is (what, why) and stops everything."""
    protected, closed = protected_folders()
    keep, keep_problems = read_keep_list(keep_file)
    items, problems = {}, [(str(keep_file), problem) for problem in keep_problems]
    for text in texts:
        path, problem = locate(text)
        problem = problem or protection(path, protected, closed, keep)
        if problem:
            problems.append((path, problem))
        elif key(path) not in items:
            items[key(path)] = inspect(path)
    items = list(items.values())
    for item in items:
        outer = next((other.path for other in items if other is not item and is_same_or_inside(item.path, other.path)), None)
        if outer:
            problems.append((item.path, f"already inside {outer} on this list; give only the outer folder"))
        problems += [(item.path, problem) for problem in content_problems(item, allow_credentials, shorten_names)]
    return items, problems


def print_plan(items):
    print("PLAN")
    for item in items:
        inside = f"{count(item.files, 'file')}, {count(item.folders, 'folder')}, " if item.is_folder else ""
        print(f"  {'folder' if item.is_folder else 'file'}: {item.path}\n"
              f"      {inside}{amount(item.size)}, longest path {units(item.longest)} characters")
        if item.repositories:
            print(f"      git repository inside, commits that were never pushed go with it: {some(item.repositories)}")
        if item.credentials:
            print(f"      credential files by name: {', '.join(item.credentials)}")


def check_room(items):
    problems = []
    for drive in sorted({item.drive for item in items}):
        there = [item for item in items if item.drive == drive]
        try:
            state = windows_bin.bin_state(drive)
        except OSError as error:
            problems.append((drive, f"Windows does not tell how much its Recycle Bin holds ({error.strerror})"))
            continue
        print(f"  Recycle Bin of {drive} holds {amount(state.capacity)}{' (estimate)' if state.is_estimate else ''}, "
              f"{amount(state.used)} used, {amount(sum(item.size for item in there))} to add")
        problems += room_problems(drive, there, state)
    return problems


def shorten(top, log):
    """Rename the longest names inside until every path fits. Returns [(old, new)]; puts all back when it cannot."""
    renamed = []
    try:
        while units(longest := inspect(top).longest) > LONGEST_PATH:
            names = longest[len(top) + 1:].split("\\")
            for at in sorted(range(len(names)), key=lambda number: -units(names[number])):
                folder = "\\".join([top, *names[:at]])
                old = folder + "\\" + names[at]
                ending = "" if os.path.isdir(RAW + old) else os.path.splitext(names[at])[1]
                letters = ("".join(two) for size in (1, 2, 3) for two in itertools.product(string.ascii_lowercase, repeat=size))
                choices = (folder + "\\" + short + ending for short in letters)
                new = next((path for path in choices if not os.path.lexists(RAW + path)), None)
                if new and units(new) < units(old):
                    break
            else:
                raise OSError("no name inside can be made shorter")
            log("rename", old=old, new=new)
            os.rename(RAW + old, RAW + new)
            renamed.append((old, new))
    except OSError:
        put_names_back(renamed, log)
        raise
    return renamed


def put_names_back(renamed, log):
    done, held = [], []
    for old, new in reversed(renamed):
        try:
            os.rename(RAW + new, RAW + old)
            done.append((old, new))
        except OSError as error:  # the others still get their names back
            held.append((new, error))
    for new, error in held:
        print(f"  this name stayed short: {new} ({error.strerror}). The old name is in the log.")
    for old, new in done:  # only now: a log that cannot be written must not keep a name short
        log("rename", old=new, new=old)


def find_proof(item, folder, known_records):
    """The name of the new record in the bin that names this item and has the same content beside it, or None."""
    until = time.monotonic() + PROOF_SECONDS
    while True:
        for name in windows_bin.record_names(folder) - known_records:
            origin = windows_bin.original_path(os.path.join(folder, name))
            if origin and key(origin) == key(item.path):
                try:
                    there = inspect(os.path.join(folder, "$R" + name[2:]))
                    if not there.unreadable and not there.links and there.content == item.content:
                        return name
                except OSError:
                    pass  # the content is not there yet
        if time.monotonic() > until:
            return None
        time.sleep(0.25)


def move(item, folder, log):
    if inspect(item.path) != item:
        return Outcome(item, None, False, "it changed after the check, so it was not moved; check it again")
    known_records, renamed = windows_bin.record_names(folder), []
    try:
        if units(item.longest) > LONGEST_PATH:
            renamed = shorten(item.path, log)
            print(f"  {count(len(renamed), 'name')} inside made shorter: {item.path}")
        windows_bin.move_to_bin(item.path)
    except (windows_bin.NotMoved, OSError) as error:
        answer = str(error)
    else:
        answer = "Windows reported success"
    if not os.path.lexists(item.path):
        record = find_proof(item, folder, known_records)
        return Outcome(item, record, True, None if record else
                       f"{answer}, but it is neither in its place nor proven in the bin; tell the user now and look for "
                       "it in the bin")
    put_names_back(renamed, log)
    changed = inspect(item.path) != item
    state = "still in its place, but its content is not the same as before" if changed else "still in its place, unchanged"
    try:
        holders = find_lock.holders(item.path)
    except OSError:
        holders = []
    return Outcome(item, None, changed, "\n      ".join([f"{answer}; {state}", *holders]))


def move_all(items, log):
    folders = {drive: windows_bin.bin_folder(drive) for drive in {item.drive for item in items}}
    outcomes = []
    for item in items:
        outcome = move(item, folders[item.drive], log)
        outcomes.append(outcome)
        if outcome.record:
            print(f"  proven in the bin ({outcome.record}): {item.path}")
        log("move", path=item.path, files=item.files, folders=item.folders, size=item.size, record=outcome.record,
            problem=outcome.problem)
        if outcome.problem and outcome.changed:  # the next item could get lost in the same way
            break
    failed = [outcome for outcome in outcomes if outcome.problem]
    if not failed:
        print(f"ALL PROVEN: {count(len(items), 'item')} in the Recycle Bin, "
              f"{amount(sum(item.size for item in items))}")
        return 0
    print(f"NOT DONE: {len(items) - len(outcomes) + len(failed)} of {count(len(items), 'item')}")
    for outcome in failed:
        print(f"  {outcome.item.path}: {outcome.problem}")
    for item in items[len(outcomes):]:
        print(f"  {item.path}: not tried, because of the problem before it")
    if any(outcome.changed for outcome in outcomes):
        return 2
    print("Nothing changed.")
    return 1


class Parser(argparse.ArgumentParser):
    def error(self, message):  # argparse would exit with 2, which means "something changed" here
        self.exit(1, f"{message}; nothing was changed\n{self.format_usage()}")


def main(arguments=None):
    if sys.platform != "win32":
        print("This script is for Windows only; nothing was changed.")
        return 1
    sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
    parser = Parser(description="Move items to the Windows Recycle Bin and prove that they arrived.")
    parser.add_argument("paths", nargs="+")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--log", metavar="FILE")
    parser.add_argument("--allow-credentials", action="store_true")
    parser.add_argument("--shorten-names", action="store_true")
    options = parser.parse_args(arguments)
    if options.shorten_names and not options.log:
        parser.error("--shorten-names needs --log FILE, or the old names would be lost")

    if options.log and is_odd(os.path.basename(options.log)):
        parser.error("the log needs an ordinary file name; nul keeps nothing")

    items, problems = make_plan(options.paths, options.allow_credentials, options.shorten_names)
    if options.log and any(is_same_or_inside(os.path.realpath(options.log), item.path) for item in items):
        problems.append((options.log, "the log is inside an item on the list"))
    print_plan(items)
    for path in dict.fromkeys(read_keep_list(KEEP_FILE)[0]):
        if not os.path.lexists(path):
            print(f"  note: the keep list ({KEEP_FILE}) names {path}, which does not exist; is it written right?")
    problems += check_room(items)
    if problems:
        print("REFUSED, nothing was changed:")
        for what, why in problems:
            print(f"  {what}: {why}")
        return 1
    if options.dry_run:
        print(f"DRY RUN, nothing was changed: {count(len(items), 'item')} can be moved")
        return 0

    try:
        log_file = open(options.log or os.devnull, "a", encoding="utf-8", errors="backslashreplace")
    except OSError as error:
        parser.error(f"the log cannot be written: {error}")

    def log(step, **details):
        now = datetime.datetime.now().isoformat(timespec="seconds")
        log_file.write(json.dumps({"time": now, "step": step, **details}, ensure_ascii=False) + "\n")
        log_file.flush()

    try:
        with log_file:
            return move_all(items, log)
    except Exception:
        traceback.print_exc()
        print("The script stopped half way: look at each item and at the bin.")
        return 2


if __name__ == "__main__":
    sys.exit(main())
