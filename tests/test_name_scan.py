"""name-scan: what it looks up, how it reads a page, and that a failed lookup never counts as clean.

No test uses the network: the answers are made up here, in the form that the real sites gave in a trial by hand.
"""

import email.utils
import importlib.util
import io
import json
import sys
import tempfile
import time
import unittest
import urllib.parse
from pathlib import Path
from unittest import mock

SCRIPT = Path(__file__).resolve().parent.parent / "skills" / "name-scan" / "scan.py"
SPEC = importlib.util.spec_from_file_location("name_scan", SCRIPT)
scan = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(scan)


def heading(level, text):
    return f'<div class="mw-heading mw-heading{level}"><h{level} id="x">{text}</h{level}></div>'


def form_of(text, target, language):
    return (f'<li><span class="form-of-definition">{text} of <span class="form-of-definition-link"><i class="mention">'
            f'<a href="/wiki/{urllib.parse.quote(target)}#{language}" title="{target}">{target}</a></i></span></span></li>')


PAGES = {
    "gorp": '<div class="mw-parser-output">' + heading(2, "German") + heading(3, "Noun")
            + '<p><span class="headword-line"><strong class="Latn headword">gorp</strong></span></p>'
            + '<ol><li>(<i>colloquial</i>) <a href="/wiki/dung">dung</a><ul><li><b>2003</b>, a quotation</li></ul>'
              '<dl><dd><span class="nyms">Synonym: other</span></dd></dl></li>'
              '<li>a heap<sup>1</sup><ol><li>a small heap</li></ol></li></ol>'
            + '<div class="NavFrame"><ol><li>hidden translation</li></ol></div>'
            + heading(2, "Danish") + heading(3, "Verb") + "<ol>" + form_of("imperative", "gorpe", "Danish") + "</ol>"
            + heading(3, "References") + '<ol class="references"><li>a book</li></ol></div>',
    "gorpe": "<div>" + heading(2, "Danish") + heading(3, "Verb") + "<ol><li>to swim</li></ol>"
             + heading(2, "Dutch") + heading(3, "Noun") + "<ol><li>not asked for</li></ol></div>",
    "görp": "<div>" + heading(2, "Turkish") + heading(3, "Noun") + "<ol><li>an accent apart</li></ol></div>",
    "горп": "<div>" + heading(2, "Russian") + heading(3, "Noun")
            + '<p><span class="headword-line"><strong>горп</strong> (<span class="headword-tr tr">gorp</span>)</span></p>'
              "<ol><li>an insult</li></ol>" + heading(3, "Verb")
            + '<p><span class="headword-line"><strong>горп</strong> (<span class="headword-tr tr">gorop</span>)</span></p>'
              "<ol><li>another reading</li></ol></div>",
    "table": "<div>" + heading(2, "Japanese") + heading(3, "Etymology 1") + '<table class="wikitable ja-see"><tr><td><dl>'
             "<dd><span>[noun]</span> feces</dd><dd>Alternative spellings</dd></dl></td></tr></table></div>",
    "bare": "<div>" + heading(2, "Dutch") + "<p>See elsewhere.</p></div>",
}


def answer(value, status=200, **headers):
    return status, {key.replace("_", "-"): text for key, text in headers.items()}, json.dumps(value).encode("utf-8")


class Net:
    """Stands in for the network and the clock. The first answers can be set, then it behaves like the dictionary."""

    def __init__(self, *first, pages=PAGES, urban=()):
        self.first, self.pages, self.urban = list(first), pages, list(urban)
        self.asked, self.slept = [], []

    def fetch(self, url):
        self.asked.append(url)
        if self.first:
            reply = self.first.pop(0)
            if isinstance(reply, Exception):
                raise reply
            if reply is not None:
                return reply
        parts = urllib.parse.urlsplit(url)
        values = dict(urllib.parse.parse_qsl(parts.query))
        if parts.netloc == "api.urbandictionary.com":
            return answer({"list": self.urban})
        if values["action"] == "parse":
            page = values["page"]
            if page not in self.pages:
                return answer({"error": {"code": "missingtitle"}})
            return answer({"parse": {"title": page, "text": self.pages[page]}})
        if "titles" in values:
            return answer({"query": {"pages": [{"title": title, **({} if title in self.pages else {"missing": True})}
                                               for title in values["titles"].split("|")]}})
        key = values["srsearch"].rpartition(":")[2].strip('"')
        hits = [{"title": title, "snippet": f'{title} • (<span class="searchmatch">{key}</span>) &amp; more'}
                for title, text in self.pages.items()
                if (scan.fold(title) == key if "intitle" in values["srsearch"] else f">{key}<" in text)]
        return answer({"query": {"search": hits, "searchinfo": {"totalhits": len(hits)}}})

    def __enter__(self):
        self.patches = [mock.patch.object(scan, "fetch", self.fetch), mock.patch.object(scan.time, "sleep", self.slept.append)]
        for patch in self.patches:
            patch.start()
        return self

    def __exit__(self, *_):
        for patch in self.patches:
            patch.stop()


def run(*arguments):
    out, err = (io.TextIOWrapper(io.BytesIO(), encoding="utf-8") for _ in range(2))
    with mock.patch.multiple(sys, stdout=out, stderr=err, argv=[str(SCRIPT), *arguments]):
        try:
            code = scan.main()
        except SystemExit as stop:
            code = stop.code
    out.seek(0)
    return code, out.read()


class SpellingTest(unittest.TestCase):
    def test_a_name_is_looked_up_in_every_form(self):
        titles, keys = scan.spellings("Night Owl")
        for form in ("Night Owl", "night owl", "NightOwl", "nightowl", "Nightowl", "night-owl", "NIGHTOWL", "night", "Owl"):
            self.assertIn(form, titles)
        self.assertEqual(keys, ["nightowl", "night", "owl"])
        self.assertEqual(scan.spellings("NightOwl")[1], keys)
        self.assertEqual(scan.spellings("Concert A")[1], ["concerta", "concert"])
        self.assertEqual(scan.spellings("Vriso"), (["Vriso", "vriso", "VRISO"], ["vriso"]))

    def test_the_plain_form_ignores_accents_case_and_signs(self):
        for text, plain in {"Ka-Pi": "kapi", "kapı": "kapi", "KAPİ": "kapi", "Zoë": "zoe", "Łódź": "lodz", "ß": "ss",
                            "AC/DC": "acdc", "Web3": "web3", "горп": "горп"}.items():
            self.assertEqual(scan.fold(text), plain)


class PageTest(unittest.TestCase):
    def test_meanings_come_without_examples_and_translations(self):
        found = scan.read_page("gorp", PAGES["gorp"])
        self.assertEqual([(m.language, m.part, m.text) for m in found],
                         [("German", "noun", "(colloquial) dung"), ("German", "noun", "a heap"),
                          ("German", "noun", "a small heap"), ("Danish", "verb", "imperative of gorpe")])
        self.assertEqual(found[3].leads_to, ("gorpe", "Danish"))

    def test_the_latin_spelling_belongs_to_its_own_word(self):
        self.assertEqual([m.readings for m in scan.read_page("горп", PAGES["горп"])], [("gorp",), ("gorop",)])

    def test_a_table_that_shows_the_main_spelling_is_read(self):
        self.assertEqual([m.text for m in scan.read_page("table", PAGES["table"])], ["[noun] feces"])


class NameTest(unittest.TestCase):
    def test_everything_about_one_name(self):
        with Net() as net:
            code, said = run("Gorp")
        self.assertEqual(code, 1)
        for line in ("looked up: Gorp, gorp, GORP", "[!] gorp, German, noun: (colloquial) dung",
                     "[!] горп (gorp), Russian, noun: an insult", "    görp, Turkish: an accent apart",
                     "    gorp, Danish: imperative of gorpe", "    gorpe, Danish: to swim", "result: 7 meanings found, 2 marked"):
            self.assertIn(line, said)
        for line in ("another reading", "not asked for", "a quotation", "hidden translation", "NOT MEASURED"):
            self.assertNotIn(line, said)
        self.assertEqual(len(net.asked), len(set(net.asked)))
        self.assertEqual(net.slept, [scan.PAUSE] * len(net.asked))

    def test_nothing_found_is_not_called_clean(self):
        with Net():
            code, said = run("Zelvaro")
        self.assertEqual(code, 0)
        self.assertIn("result: nothing found. That is no proof", said)

    def test_a_page_that_cannot_be_read_is_shown(self):
        with Net():
            code, said = run("Bare")
        self.assertEqual(code, 1)
        self.assertIn("[?] bare: the page exists, but no meaning could be read", said)

    def test_what_was_not_compared_in_other_scripts_is_said(self):
        hit = {"title": "зел", "snippet": "зел (zelvaro)"}
        with Net(None, None, answer({"query": {"search": [hit], "searchinfo": {"totalhits": 60}}}), pages={"зел": "<div></div>"}):
            code, said = run("Zelvaro")
        self.assertEqual(code, 1)
        self.assertIn('note: "zelvaro" in other scripts: only the first 1 of 60 pages were compared', said)
        self.assertIn("[?] зел: the page exists, but no meaning could be read", said)

    def test_characters_that_no_title_can_hold(self):
        with Net():
            code, said = run("Gorp#")
            self.assertEqual(code, 1)
            self.assertIn('looked up as "Gorp"', said)
            code, said = run("!?")
            self.assertEqual(code, 2)
            self.assertIn("NOT MEASURED: the name holds no letter", said)

    def test_too_many_pages_are_not_silently_dropped(self):
        with Net(), mock.patch.object(scan, "MOST_PAGES", 1):
            code, said = run("Gorp")
        self.assertEqual(code, 2)
        self.assertIn("NOT MEASURED: 1 more pages were not read: görp", said)

    def test_everything_goes_to_the_json_file(self):
        with tempfile.TemporaryDirectory() as folder, Net():
            target = Path(folder) / "out.json"
            self.assertEqual(run("Gorp", "Zelvaro", "--json", str(target))[0], 1)
            rows = json.loads(target.read_text(encoding="utf-8"))
        self.assertEqual([(row["name"], len(row["meanings"]), row["failed"]) for row in rows], [("Gorp", 7, []), ("Zelvaro", 0, [])])

    def test_a_json_file_that_cannot_be_written_is_not_a_meaning(self):
        with tempfile.TemporaryDirectory() as folder, Net():
            try:
                code, said = run("Zelvaro", "--json", folder)  # the folder exists, so the path check passes; writing a folder fails
            except OSError:
                self.fail("a --json path that cannot be written raises, and the process then exits 1, which means a meaning was found")
        self.assertEqual(code, 64, said)

    def test_wrong_use_is_not_mistaken_for_a_failed_lookup(self):
        with Net() as net:
            for arguments in ([], [" "], ["x" * 101], ["a", "--json", "absent-folder/out.json"]):
                self.assertEqual(run(*arguments)[0], 64, arguments)
        self.assertEqual(net.asked, [])


class FailureTest(unittest.TestCase):
    def test_missing_page(self):
        with Net(None, None, None, answer({"error": {"code": "missingtitle"}}), pages={"word": "text"}):
            code, text = run("word")
        self.assertEqual(code, 2, text)
        self.assertIn("NOT MEASURED", text)

    def test_a_failed_lookup_is_not_measured(self):
        busy = answer({"error": {"code": "cirrussearch-too-busy-error"}})
        for what, replies in {"refused": [answer({}, 403)], "broken": [answer({}, 500)] * 4,
                              "no network": [OSError("no route")] * 4, "no JSON": [(200, {}, b"<html>")] * 4,
                              "busy": [busy] * 4, "unknown error": [answer({"error": {"code": "badvalue"}})],
                              "no list": [answer({"query": {}})], "a list": [answer([])] * 4,
                              "search": [None, answer({"query": {}})]}.items():
            with self.subTest(what=what), Net(*replies):
                code, said = run("Zelvaro")
                self.assertEqual(code, 2)
                self.assertIn("result: not measured, 1 lookups are missing.", said)
                self.assertIn("do not call these names clean: Zelvaro", said)
                self.assertNotIn("nothing found", said)

    def test_an_answer_that_cannot_be_read_is_not_measured(self):
        for what, net in {"cut off": Net(EOFError("cut off")), "an empty entry": Net(urban=[None])}.items():
            with self.subTest(what=what), net:
                code, said = run("Zelvaro", "--urban")
                self.assertEqual(code, 2)
                self.assertRegex(said, "NOT MEASURED: (an answer could not be read|.*another form)")

    def test_the_main_word_of_an_english_form_is_read_too(self):
        page = lambda text: "<div>" + heading(2, "English") + heading(3, "Noun") + "<ol>" + text + "</ol></div>"
        with Net(pages={"grunks": page(form_of("plural", "grunk", "English")), "grunk": page("<li>(<i>derogatory</i>) an insult</li>")}):
            code, said = run("Grunks")
        self.assertEqual(code, 1)
        self.assertIn("an insult", said)

    def test_a_broken_slang_answer_keeps_the_dictionary_warning(self):
        with Net(urban=[None]):
            code, said = run("Gorp", "--urban")
        self.assertEqual(code, 2)
        self.assertIn("[!] gorp, German, noun", said)

    def test_what_was_found_is_shown_beside_the_failure(self):
        with Net(None, answer({}, 403)):
            code, said = run("Gorp", "Zelvaro")
        self.assertEqual(code, 2)
        self.assertIn("[!] gorp, German, noun", said)
        self.assertTrue(said.rstrip().endswith("clean: Gorp"), said)

    def test_it_waits_as_long_as_the_site_asks(self):
        later = email.utils.formatdate(time.time() + 60, usegmt=True)
        with Net(answer({}, 429, Retry_After="17"), answer({"error": {"code": "maxlag"}}, Retry_After="9"),
                 answer({}, 503)) as net:
            self.assertEqual(run("Zelvaro")[0], 0)
        self.assertEqual(net.slept[:6], [scan.PAUSE, 17, scan.PAUSE, 9, scan.PAUSE, 4 * scan.FIRST_WAIT])
        self.assertEqual(scan.seconds_to_wait({}), None)
        self.assertIn(scan.seconds_to_wait({"Retry-After": later}), range(55, 63))

    def test_a_long_pause_ends_the_questions(self):
        with Net(answer({}, 429, Retry_After="3600")) as net:
            code, said = run("Gorp", "Zelvaro")
        self.assertEqual((code, len(net.asked)), (2, 1))
        self.assertIn("the site asks for a pause of 3600 seconds", said)
        self.assertIn("clean: Gorp, Zelvaro", said)

    def test_two_failures_in_a_row_end_the_questions(self):
        with Net(*[OSError("no route")] * 100) as net:
            code, _ = run("Gorp", "Zelvaro")
        self.assertEqual((code, len(net.asked)), (2, 2 * scan.TRIES))


class RequestTest(unittest.TestCase):
    def test_every_request_says_who_asks(self):
        with mock.patch.object(scan.urllib.request, "urlopen", side_effect=OSError("stopped")) as urlopen:
            with self.assertRaises(OSError):
                scan.fetch(scan.WIKTIONARY)
        sent = dict(urlopen.call_args.args[0].header_items())
        self.assertRegex(sent["User-agent"], r"^ek-skills-name-scan/[^ ]+ Python-urllib/[^ ]+$")
        self.assertEqual(sent["Accept-encoding"], "gzip")

    def test_an_answer_that_cannot_be_unpacked_is_no_answer(self):
        for body in (scan.gzip.compress(b"{}" * 99)[:-12], b"no gzip"):
            reply = mock.MagicMock(status=200, headers={"Content-Encoding": "gzip"})
            reply.__enter__.return_value = reply
            reply.read.return_value = body
            with mock.patch.object(scan.urllib.request, "urlopen", return_value=reply), self.assertRaises(OSError):
                scan.fetch(scan.WIKTIONARY)

    def test_the_dictionary_is_the_only_site_without_the_option(self):
        with Net() as net:
            run("Gorp")
        self.assertEqual({urllib.parse.urlsplit(url).netloc for url in net.asked}, {"en.wiktionary.org"})
        self.assertTrue(all("maxlag=5" in url for url in net.asked))

    def test_slang_only_with_the_option_and_only_the_same_word(self):
        entries = [{"word": "zelvaro", "definition": "a [stupid] person"}, {"word": "zelvaros", "definition": "near miss"}]
        with Net(urban=entries):
            self.assertEqual(run("Zelvaro")[0], 0)
            code, said = run("Zelvaro", "--urban")
        self.assertEqual(code, 1)
        self.assertIn("[!] zelvaro, English slang, Urban Dictionary, anyone can write there: a stupid person", said)
        self.assertNotIn("near miss", said)
        with Net(urban=entries), mock.patch.object(scan, "URBAN", "https://en.wiktionary.org/w/api.php?action=parse&page="):
            self.assertEqual(run("Zelvaro", "--urban")[0], 2)


if __name__ == "__main__":
    unittest.main()
