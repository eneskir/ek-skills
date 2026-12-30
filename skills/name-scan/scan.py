"""Look up what a candidate name already means in other languages, before anybody proposes it.

Asks the public API of the English Wiktionary, which explains words of all languages in English. Every name is looked
up as written, in lower case, capitalised, joined and hyphenated, with accents ("kuso" finds "kūsō"), word by word, and
as the Latin spelling of a word in another script ("vriso" finds "βρίσω"). A lookup that failed is reported as
"not measured" and never counts as clean.

The names are sent to en.wiktionary.org, and with --urban also to Urban Dictionary. Nothing else is sent.
"""

import argparse
import gzip
import html
import json
import re
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
import zlib
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from http.client import HTTPException
from pathlib import Path
from typing import NamedTuple

WIKTIONARY = "https://en.wiktionary.org"
URBAN = "https://api.urbandictionary.com/v0/define?term="
# Names the tool and nothing about the person who runs it.
USER_AGENT = f"ek-skills-name-scan/1.0 Python-urllib/{sys.version_info[0]}.{sys.version_info[1]}"
PAUSE = 1  # seconds before every request; requests are never sent side by side
TRIES = 4
FIRST_WAIT = 5  # seconds after a refusal that names no time of its own; doubles each time
LONGEST_WAIT = 120
# Answers of the API that mean "ask again later". Everything else it calls an error stays one.
BUSY = {"maxlag", "ratelimited", "readonly", "cirrussearch-too-busy-error"}
MOST_PAGES, MOST_SCRIPTS, MOST_FOLLOWED = 40, 5, 12  # for each name

HEADINGS = {"h2", "h3", "h4", "h5", "h6"}
NOT_A_MEANING = {"ul", "ol", "dl", "table", "style", "script", "sup"}  # examples, quotations and synonyms in a meaning
VOID = {"area", "br", "col", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}
# Letters that have no accent to take off.
PLAIN = str.maketrans({"ı": "i", "ł": "l", "ø": "o", "đ": "d", "ð": "d", "þ": "th", "æ": "ae", "œ": "oe"})
# Words in an explanation that are worth a first look. Only a hint: a bad meaning can do without them.
HINT = re.compile(r"(?i)\b(?:vulgar|offensive|derogatory|pejorative|slur|taboo|obscene|insult\w*|swear\w*|curse[ds]?|"
                  r"penis|vagina|vulva|clitoris|testicles?|scrotum|anus|buttocks|arse(?:hole)?|ass(?:hole)?|breasts?|boobs?|tits?|"
                  r"sex|sexual\w*|intercourse|copulat\w+|masturbat\w+|orgasm|semen|fuck\w*|cunt|dick|cock|porn\w*|"
                  r"shit\w*|crap|excrement|f(?:a?e|æ)ces|dung|manure|urin\w+|piss\w*|fart\w*|vomit\w*|snot|mucus|pus|stink\w*|"
                  r"prostitut\w+|whores?|sluts?|bastards?|idiots?|fools?|stupid|moron|ugly|coward\w*|"
                  r"dirt|dirty|filth\w*|garbage|rubbish|trash|rotten|corpses?|death|dead|die[sd]?|dying|kill\w*|murder\w*|"
                  r"suicide|genocide|nazi\w*|war|terror\w*|disease\w*|illness|sick\w*|cancer|plague|tumou?rs?|syphilis|"
                  r"poison\w*|drugs?|heroin|cocaine|cannabis|devil|demon|hell|damn\w*)\b")


class Failed(Exception):
    """A lookup without an answer. It says nothing about the name."""


class Meaning(NamedTuple):
    page: str
    language: str
    part: str
    text: str
    readings: tuple = ()  # Latin spellings that the page gives for a word in another script
    leads_to: tuple = ()  # (page, language) of the word that this one is only a form of


class Node:
    def __init__(self, tag, attributes=()):
        self.tag, self.attributes, self.children = tag, dict(attributes), []
        self.classes = set((self.attributes.get("class") or "").split())

    def find(self, test):
        for child in self.children:
            if isinstance(child, Node):
                if test(child):
                    yield child
                yield from child.find(test)

    def text(self, skip=frozenset()):
        parts = [child if isinstance(child, str) else "" if child.tag in skip or "nyms" in child.classes else child.text(skip)
                 for child in self.children]
        return "".join(parts)


class Tree(HTMLParser):
    def __init__(self, source):
        super().__init__()
        self.root = Node("root")
        self.open = [self.root]
        self.feed(source)
        self.close()

    def handle_starttag(self, tag, attributes):
        node = Node(tag, attributes)
        self.open[-1].children.append(node)
        if tag not in VOID:
            self.open.append(node)

    def handle_startendtag(self, tag, attributes):
        self.open[-1].children.append(Node(tag, attributes))

    def handle_endtag(self, tag):
        for at in range(len(self.open) - 1, 0, -1):
            if self.open[at].tag == tag:
                del self.open[at:]
                break

    def handle_data(self, data):
        self.open[-1].children.append(data)


def tidy(text):
    return " ".join(text.split())


def fold(text):
    """Letters and digits only, lower case, without accents: the same for "Ka-Pi", "kápí" and "kapi"."""
    text = unicodedata.normalize("NFKD", unicodedata.normalize("NFKC", text).casefold().translate(PLAIN))
    return "".join(letter for letter in text if letter.isalnum())


def is_latin(text):
    return all("LATIN" in unicodedata.name(letter, "") for letter in text if letter.isalpha())


def fetch(url):
    """(status, headers, body) of one GET request. Raises OSError when no answer arrives."""
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept-Encoding": "gzip"})
    try:
        with urllib.request.urlopen(request, timeout=30) as answer:
            status, headers, body = answer.status, answer.headers, answer.read()
    except urllib.error.HTTPError as error:
        with error:
            return error.code, error.headers, b""
    except HTTPException as error:
        raise OSError(f"the answer broke off ({type(error).__name__})") from error
    try:
        return status, headers, gzip.decompress(body) if headers.get("Content-Encoding") == "gzip" else body
    except (EOFError, zlib.error) as error:
        raise OSError(f"the answer cannot be unpacked ({type(error).__name__})") from error


def seconds_to_wait(headers):
    """What the site asks for in Retry-After, as a number of seconds or as a date; None without it."""
    value = (headers.get("Retry-After") or "").strip()
    if value.isdigit():
        return int(value)
    try:
        return max(0, int(parsedate_to_datetime(value).timestamp() - time.time()) + 1)
    except (TypeError, ValueError, IndexError):
        return None


class Site:
    """One site, asked one question at a time. Waits when told to, and stops asking when it does not help."""

    def __init__(self):
        self.answers, self.failures, self.closed = {}, 0, ""

    def ask(self, url):
        if url not in self.answers:
            if self.closed:
                raise Failed(self.closed)
            try:
                self.answers[url] = self._ask(url)
                self.failures = 0
            except Failed as failure:
                self.failures += 1
                if self.failures == 2:
                    self.closed = self.closed or f"not asked any more after two failures in a row ({failure})"
                raise
        return self.answers[url]

    def _ask(self, url):
        wait, trouble = FIRST_WAIT, ""
        for attempt in range(TRIES):
            time.sleep(PAUSE)
            asked = None
            try:
                status, headers, body = fetch(url)
                asked = seconds_to_wait(headers)
                if status == 200:
                    answer = json.loads(body)
                    trouble = answer.get("error", {}).get("code", "")
                    if trouble not in BUSY:
                        return answer
                elif status in (429, 500, 502, 503, 504):
                    trouble = f"HTTP {status}"
                else:
                    raise Failed(f"HTTP {status}")
            except (OSError, ValueError, AttributeError) as error:
                trouble = f"no usable answer: {error}"
            if (asked or 0) > LONGEST_WAIT:
                self.closed = f"the site asks for a pause of {asked} seconds"
                raise Failed(self.closed)
            if attempt < TRIES - 1:
                time.sleep(wait if asked is None else asked)
                wait *= 2
        raise Failed(trouble)


class Wiktionary(Site):
    def api(self, **values):
        values.update(format="json", formatversion="2", maxlag="5")
        answer = self.ask(f"{WIKTIONARY}/w/api.php?{urllib.parse.urlencode(values)}")
        if "error" in answer and answer["error"].get("code") != "missingtitle":
            raise Failed(f"the site answered: {answer['error'].get('code')}")
        return answer

    def existing(self, titles):
        """Those of the titles that have a page. A title without an answer is a failure, not an absent page."""
        found = []
        for start in range(0, len(titles), 50):
            batch = titles[start:start + 50]
            query = self.api(action="query", titles="|".join(batch)).get("query", {})
            changed = {entry["from"]: entry["to"] for entry in query.get("normalized", [])}
            pages = {page["title"]: page for page in query.get("pages", [])}
            for title in batch:
                page = pages.get(changed.get(title, title))
                if page is None or page.get("invalid"):
                    raise Failed(f'no answer for "{title}"')
                if not page.get("missing"):
                    found.append(page["title"])
        return found

    def search(self, query):
        answer = self.api(action="query", list="search", srsearch=query, srnamespace="0", srlimit="50", srprop="snippet",
                          srinfo="totalhits")
        try:
            return answer["query"]["search"], answer["query"]["searchinfo"]["totalhits"]
        except KeyError as error:
            raise Failed("the search gave no result list") from error

    def meanings(self, title):
        """Every meaning on a page that the dictionary listed."""
        answer = self.api(action="parse", page=title, prop="text", redirects="1", disableeditsection="1", disabletoc="1",
                          disablelimitreport="1")
        if "error" in answer:
            raise Failed("page missing")
        try:
            return read_page(str(answer["parse"]["title"]), answer["parse"]["text"])
        except (AttributeError, KeyError, TypeError) as error:
            raise Failed(f'the page "{title}" came without its text') from error


def read_page(page, source):
    """The meanings on a dictionary page: a heading for the language, one for the kind of word, a numbered list."""
    meanings, state = [], {"language": "", "part": "", "readings": ()}

    def add(node, text):
        links = [link for form in node.find(lambda n: "form-of-definition-link" in n.classes)
                 for link in form.find(lambda n: n.tag == "a" and (n.attributes.get("href") or "").startswith("/wiki/"))]
        leads_to = ()
        if links:
            target, _, section = urllib.parse.unquote(links[0].attributes["href"][6:]).replace("_", " ").partition("#")
            leads_to = (target, section or state["language"])
        meanings.append(Meaning(page, state["language"], state["part"].lower(), text, state["readings"], leads_to))

    def add_item(item):
        text = tidy(item.text(NOT_A_MEANING))
        if text:
            add(item, text)
        for child in item.children:
            if isinstance(child, Node) and child.tag == "ol":
                add_list(child)

    def add_list(items):
        for item in items.children:
            if isinstance(item, Node) and item.tag == "li":
                add_item(item)

    def visit(node):
        for child in node.children:
            if isinstance(child, str) or "NavFrame" in child.classes:
                continue
            if child.tag in HEADINGS:
                state.update(part=tidy(child.text()), readings=())
                if child.tag == "h2":
                    state.update(language=state["part"], part="")
            elif child.tag == "ol":
                if "references" not in child.classes:
                    add_list(child)
            elif child.tag == "table":
                # Japanese and Chinese pages show the meanings of the main spelling in a table.
                if any(name.endswith("-see") for name in child.classes):
                    for item in child.find(lambda n: n.tag == "dd"):
                        text = tidy(item.text(NOT_A_MEANING))
                        if text.startswith("["):
                            add(item, text)
            elif child.tag in ("div", "section"):
                visit(child)
            else:
                spelled = [tidy(n.text()) for n in child.find(lambda n: "headword-tr" in n.classes)]
                state["readings"] += tuple(filter(None, spelled))

    visit(Tree(source).root)
    return meanings


def split_name(name):
    """The words of a name: "Night-Owl app" and "NightOwl App" both give Night, Owl and app."""
    name = "".join(" " + letter if before.islower() and letter.isupper() else letter
                   for before, letter in zip(" " + name, name))
    return [word for word in re.split(r"[\s_-]+", name) if word]


def spellings(name):
    """(titles to look up, keys to search for). A key is the plain form shared by all spellings of a word."""
    words = split_name(name)
    parts = [word for word in words if len(fold(word)) > 2] if len(words) > 1 else []
    titles = [name, *(joint.join(words) for joint in ("", " ", "-")), *parts]
    titles = [form for title in titles for form in (title, title.lower(), title.capitalize(), title.upper())]
    keys = [key for key in map(fold, ["".join(words), *parts]) if key]
    return list(dict.fromkeys(titles)), list(dict.fromkeys(keys))


def reads_as(text, key):
    """Whether a Latin spelling such as "kuso, kūso" names the key."""
    return any(fold(piece) == key for piece in re.split(r"[\s,;/]+", text))


class Result(NamedTuple):
    name: str
    looked_up: list
    meanings: list
    unread: list  # pages that exist but hold nothing this script can read
    notes: list
    failed: list


def scan_name(name, wiktionary, urban=None):
    result = Result(name, [], [], [], [], [])
    asked = tidy(re.sub(r'[#<>\[\]{}|_:"\x00-\x1f\x7f\ufffd]', " ", unicodedata.normalize("NFC", name)))
    if asked != tidy(name):
        result.notes.append(f'looked up as "{asked}": the dictionary has no titles with the characters left out')
    if not fold(asked):
        result.failed.append("the name holds no letter or digit that can be looked up")
        return result
    titles, keys = spellings(asked)
    words = split_name(asked)
    if short := [word for word in words if len(fold(word)) <= 2 and len(words) > 1]:
        result.notes.append(f"not looked up on its own, because it is short: {', '.join(short)}. Give it as a name of its own to look it up")
    result.looked_up.extend(titles)
    found = {}

    def attempt(what, lookup, *arguments):
        try:
            return lookup(*arguments)
        except Failed as failure:
            result.failed.append(f"{what}: {failure}")
            return None

    def read(title):
        """The meanings on a page; a page is read once and then remembered."""
        if title not in found:
            found[title] = attempt(f'page "{title}"', wiktionary.meanings, title)
            if found[title] == []:
                result.unread.append(title)
        return found[title] or []

    pages = attempt("spellings", wiktionary.existing, titles) or []
    scripts = []
    for key in keys:
        hits, total = attempt(f'accents of "{key}"', wiktionary.search, f'intitle:"{key}"') or ([], 0)
        pages += [hit["title"] for hit in hits if fold(hit["title"]) == key]
        if total > len(hits):
            result.notes.append(f'other spellings of "{key}": only the first {len(hits)} of {total} titles were compared')
        if key.isascii() and not key.isdigit():
            hits, total = attempt(f'other scripts for "{key}"', wiktionary.search, f'"{key}"') or ([], 0)
            if total > len(hits):
                result.notes.append(f'"{key}" in other scripts: only the first {len(hits)} of {total} pages were compared')
            likely = [hit["title"] for hit in hits if not is_latin(hit["title"]) and any(
                reads_as(group, key) for group in re.findall(r"\(([^()]*)\)", html.unescape(re.sub(r"<[^>]*>", "", hit["snippet"]))))]
            scripts += [(title, key) for title in likely[:MOST_SCRIPTS]]
            if len(likely) > MOST_SCRIPTS:
                result.notes.append(f'"{key}" in other scripts: not read: {", ".join(likely[MOST_SCRIPTS:])}')

    pages = list(dict.fromkeys(pages))
    if len(pages) > MOST_PAGES:
        result.failed.append(f"{len(pages) - MOST_PAGES} more pages were not read: {', '.join(pages[MOST_PAGES:])}")
    for title in pages[:MOST_PAGES]:
        result.meanings.extend(read(title))
    for title, key in scripts:
        if title not in pages:
            result.meanings.extend(meaning for meaning in read(title) if any(reads_as(text, key) for text in meaning.readings))

    # "Plural of X" says little when nobody here knows X: read X too, English words last.
    targets = sorted((meaning.leads_to for meaning in result.meanings if meaning.leads_to), key=lambda target: target[1] == "English")
    targets = [target for target in dict.fromkeys(targets) if target[0] not in found]
    for title, language in targets[:MOST_FOLLOWED]:
        result.meanings.extend(meaning for meaning in read(title) if meaning.language == language)
    if len(targets) > MOST_FOLLOWED:
        result.notes.append("main words not read: " + ", ".join(f"{t} ({l})" for t, l in targets[MOST_FOLLOWED:]))

    for term in dict.fromkeys([asked, "".join(split_name(asked))]) if urban else ():
        answer = attempt(f'Urban Dictionary "{term}"', urban.ask, URBAN + urllib.parse.quote(term, safe=""))
        if answer is None:
            continue
        entries = answer.get("list") if isinstance(answer, dict) else None
        if not isinstance(entries, list) or not all(isinstance(entry, dict) and isinstance(entry.get("word"), str)
                                                    and isinstance(entry.get("definition"), str) for entry in entries):
            result.failed.append(f'Urban Dictionary "{term}": the answer has another form than expected')
            continue
        same = [entry for entry in entries if fold(entry["word"]) == fold(term)]
        result.meanings.extend(Meaning(entry["word"], "English slang", "Urban Dictionary, anyone can write there",
                                       tidy(re.sub(r"[\[\]]", "", entry["definition"]))) for entry in same[:5])
    return result


def shorten(text, limit):
    return text if len(text) <= limit else text[:limit - 3].rstrip() + "..."


def show(result):
    print(f"\n## {result.name}\nlooked up: {', '.join(result.looked_up) or 'nothing'}")
    marked = list(dict.fromkeys(meaning for meaning in result.meanings if HINT.search(meaning.text)))
    rest = {}
    for meaning in result.meanings:
        if meaning not in marked:
            rest.setdefault((meaning.page, meaning.language, meaning.readings), []).append(meaning)
    for meaning in marked:
        print(f"[!] {heading(meaning)}, {meaning.part}: {shorten(meaning.text, 200)}")
    for meanings in rest.values():
        texts = dict.fromkeys(meaning.text for meaning in meanings)
        print(f"    {heading(meanings[0])}: {'; '.join(shorten(text, 300) for text in texts)}")
    for title in result.unread:
        print(f"[?] {title}: the page exists, but no meaning could be read from it. Open it.")
    for note in result.notes:
        print("note: " + note)
    for failure in result.failed:
        print("NOT MEASURED: " + failure)
    if any(len(meaning.text) > (200 if meaning in marked else 300) for meaning in result.meanings):
        print("note: a line that ends with ... is cut; --json FILE holds it whole")
    if result.unread and not result.meanings:
        verdict = f"{len(result.unread)} pages could not be read. Open them before you judge the name."
    elif result.meanings:
        verdict = f"{len(set(result.meanings))} meanings found, {len(marked)} marked [!]. Read all of them."
    else:
        verdict = ("nothing found in the results that were compared" if result.notes else "nothing found") + ". That is no proof that the name is free of bad meanings."
    if result.failed:
        verdict = f"not measured, {len(result.failed)} lookups are missing. " + (verdict if result.meanings or result.unread else "")
    print("result: " + verdict.strip(), flush=True)


def heading(meaning):
    spelled = f" ({', '.join(dict.fromkeys(meaning.readings))})" if meaning.readings else ""
    return f"{meaning.page}{spelled}, {meaning.language}"


class Parser(argparse.ArgumentParser):
    def error(self, message):  # argparse would leave with 2, which means "not measured" here
        self.print_usage(sys.stderr)
        self.exit(64, f"{self.prog}: {message}\n")


def main():
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    parser = Parser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter,
                    epilog="exit code: 0 nothing found, 1 at least one meaning found or page to open, 2 at least one lookup "
                           "failed (not measured), 64 wrong use")
    parser.add_argument("names", nargs="+", metavar="name", help="a candidate; put a name with spaces in quotes")
    parser.add_argument("--urban", action="store_true",
                        help="also ask Urban Dictionary for English slang. Unofficial: the site documents no public API, "
                             "so this can stop working at any time")
    parser.add_argument("--json", type=Path, metavar="FILE", help="also write everything, unshortened, to this file")
    options = parser.parse_args()
    names = list(dict.fromkeys(map(tidy, options.names)))
    if not all(0 < len(name) <= 100 for name in names):
        parser.error("a name must have 1 to 100 characters")
    if options.json and not options.json.resolve().parent.is_dir():
        parser.error("the folder of the --json file does not exist")

    wiktionary, urban = Wiktionary(), Site() if options.urban else None
    results = []
    for name in names:
        try:
            results.append(scan_name(name, wiktionary, urban))
        except Exception as error:  # Python would leave with 1, which means "a meaning was found" here
            results.append(Result(name, [], [], [], [], [f"an answer could not be read ({type(error).__name__}: {error})"]))
        show(results[-1])
    print(f"\nSource: English Wiktionary, CC BY-SA 4.0. The page of a word is {WIKTIONARY}/wiki/<word>"
          + (". Slang: Urban Dictionary, unofficial" if urban else ""))
    if options.json:
        rows = [{**result._asdict(), "meanings": [meaning._asdict() for meaning in result.meanings]} for result in results]
        try:
            options.json.write_text(json.dumps(rows, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        except OSError as error:  # an uncaught error leaves with 1, which means "a meaning was found"
            print(f"the --json file could not be written: {error}", file=sys.stderr)
            return 64
    missing = [result.name for result in results if result.failed]
    if missing:
        print("NOT MEASURED, do not call these names clean: " + ", ".join(missing))
        return 2
    return 1 if any(result.meanings or result.unread for result in results) else 0


if __name__ == "__main__":
    sys.exit(main())
