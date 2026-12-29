"""look.py finds every planted slip, says nothing about a clean page, and leaves nothing behind."""

import contextlib
import io
import os
import struct
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
from pathlib import Path

import look

ROOT = Path(__file__).resolve().parent.parent
PAGES = ROOT / "tests" / "pages"
SKILL = ROOT / "skills" / "attention-to-detail"
ICON = '<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24"><path d="M2 2h20v20H2z"/></svg>'


def size(picture):
    return struct.unpack(">II", picture.read_bytes()[16:24])


class PartsTest(unittest.TestCase):
    def test_missing_pattern(self):
        with contextlib.redirect_stderr(io.StringIO()) as said, self.assertRaises(SystemExit):
            look.main([str(PAGES / "clean.html"), str(PAGES / "*.nothing")])
        self.assertIn("no file matches", said.getvalue())

    def test_frames_of_every_length(self):
        for length, head in ((5, 2), (125, 2), (126, 4), (70000, 10)):
            made = look.frame(b"x" * length)
            self.assertEqual(made[0], 0x81)
            self.assertEqual(made[1], 128 + {2: length, 4: 126, 10: 127}[head])
            if head > 2:
                self.assertEqual(int.from_bytes(made[2:head], "big"), length)
            mask, body = made[head:head + 4], made[head + 4:]
            self.assertEqual(bytes(b ^ mask[i % 4] for i, b in enumerate(body)), b"x" * length)

    def test_moved(self):
        before = {"a": [0, 0, 10, 10, 1], "b": [0, 20, 10, 10, 1], "c": [0, 40, 5, 5, 1], "box": [0, 0, 50, 50, 0], "lit": [0, 0, 9, 9, 0]}
        after = {"a": [0, 0, 10.2, 10, 1], "b": [12, 20, 10, 10, 1], "d": [0, 0, 1, 1, 1], "box": [9, 0, 50, 50, 0], "e": [0, 0, 9, 9, 0], "lit": [0, 0, 9, 9, 1]}
        self.assertEqual(look.moved(before, after), ["  b: left 0 to 12", "  gone: c", "  new: d"])

    def test_reading_a_picture(self):
        """Every way a row can be packed, by hand: 2 by 5, all rows the same colours."""
        import struct
        import zlib
        a, b = (10, 20, 30), (200, 100, 50)
        step = [y - x for x, y in zip(a, b)]
        rows = [[0, *a, *b], [1, *a, *step], [2] + [0] * 6, [3, *(v - v // 2 for v in a), *(y - (x + y) // 2 for x, y in zip(a, b))], [4] + [0] * 6]
        part = lambda kind, body: struct.pack(">I", len(body)) + kind + body + bytes(4)
        png = bytes(8) + part(b"IHDR", struct.pack(">IIBBBBB", 2, 5, 8, 2, 0, 0, 0)) + part(b"IDAT", zlib.compress(bytes(v & 255 for row in rows for v in row)))
        self.assertEqual(look.pixels_of(png), [a, b] * 5)

    def test_width_of_an_svg(self):
        with tempfile.TemporaryDirectory() as folder:
            icon = Path(folder) / "a.svg"
            for head, wide in (('<svg viewBox="0 0 24 20">', 24), ('<svg width="16" viewBox="0 0 24 20">', 0), ("<svg>", 0),
                               ('<svg stroke-width="2" viewBox="0 0 32 32">', 32)):
                icon.write_text(head, encoding="utf-8")
                self.assertEqual(look.own_width(icon), wide, head)

    def test_wrong_calls_say_why(self):
        for given in (["missing.html"], [str(PAGES / "clean.html"), str(PAGES / "slips.html")], ["*.nothing"],
                      [str(PAGES / "clean.html"), "--times", "100"]):
            with self.subTest(given=given), contextlib.redirect_stderr(io.StringIO()) as said, self.assertRaises(SystemExit) as end:
                look.main(given)
            self.assertEqual(end.exception.code, 2)
            self.assertIn("error:", said.getvalue())

    def test_browser_by_hand(self):
        self.assertEqual(look.find_browser({"LOOK_BROWSER": "mine"}), "mine")


@unittest.skipUnless(look.find_browser(), "needs Chrome, Edge, Brave or Chromium")
class BrowserTest(unittest.TestCase):
    def look(self, *given, code=0):
        with tempfile.TemporaryDirectory() as folder:
            done = subprocess.run([sys.executable, "-B", str(SKILL / "look.py"), *map(str, given), "--out", folder],
                                  capture_output=True, text=True, encoding="utf-8", timeout=240, env={**os.environ, "PYTHONUTF8": "1"})
            self.assertEqual(done.returncode, code, done.stderr)
            return done.stdout + done.stderr, {p.name: size(p) for p in Path(folder).glob("*.png")}

    def test_every_planted_slip(self):
        said, _ = self.look(PAGES / "slips.html", "--measure")
        for line in ("left 42: #note", "13 between", "height 38: #copy", "#share \"Share\": what is inside sits", "corner 11",
                     "rgb(238, 238, 238)", "#name \"Copenhagen harbour\"", "cut off at the side",
                     'i "Four nights" starts 3 lower than in the others'):
            with self.subTest(line=line):
                self.assertIn(line, said)

    def test_a_clean_page(self):
        self.assertIn("Nothing almost matches.", self.look(PAGES / "clean.html", "--measure")[0])

    def test_what_is_no_slip(self):
        """Text for screen readers, words in a sentence, a type scale, shortened names and centred text are left alone."""
        self.assertIn("Nothing almost matches.", self.look(PAGES / "decided.html", "--measure")[0])

    def test_web_components_and_frames(self):
        said, _ = self.look(PAGES / "parts.html", "--measure")
        self.assertIn("13 between", said)
        self.assertIn("inside 1 frame.", said)

    def test_the_same_kind_far_apart(self):
        said, _ = self.look(PAGES / "parts.html", "--measure")
        self.assertRegex(said, "#odd .*is 34 high, 36 in others")
        self.assertRegex(said, "#askew .*has 22 inside at the left, 24 in others")

    def test_a_page_that_asks(self):
        said, _ = self.look(PAGES / "parts.html", "--do", "click:#ask", "--moved")
        self.assertIn("The page asked: Sure?", said)
        self.assertIn("#ask: width", said)

    def test_a_broken_picture(self):
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / "broken.svg").write_text("not a picture", encoding="utf-8")
            self.assertIn("broken.svg", self.look(Path(folder) / "broken.svg", code=2)[0])

    def test_the_tour(self):
        """Everything the tour is there for, planted once each in one page."""
        said, pictures = self.look(PAGES / "tour.html", "--width", "1000", "--tour")
        for line in ("the page is 125 wider than the window", "no sign of focus on 1.\n  #find\n", "pointing at #grow", "#grow: width 80 to 84",
                     "#last \"Three\": its ground sticks out", "#save: width 140 to 90", "the page turned dark or light",
                     "#find, what is typed: contrast 1", "#logo: hardly visible now, 0% of it stands out", "nothing moved: #quiet"):
            self.assertIn(line, said)
        for start in ("pressed-", "at-375"):
            self.assertTrue([name for name in pictures if name.startswith(start)], start)

    def test_the_tour_presses_nothing_real(self):
        """A page from a server may hold real data."""
        import functools
        import http.server
        import threading
        quiet = type("Quiet", (http.server.SimpleHTTPRequestHandler,), {"log_message": lambda *a: None})
        with http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(quiet, directory=str(PAGES))) as server:
            threading.Thread(target=server.serve_forever, daemon=True).start()
            said, _ = self.look(f"http://127.0.0.1:{server.server_address[1]}/tour.html", "--tour")
            server.shutdown()
        self.assertIn("Buttons were not pressed", said)
        self.assertNotIn("#save: width", said)

    def page(self, body, *given, code=0):
        """The same look at a small page written here."""
        with tempfile.TemporaryDirectory() as folder:
            made = Path(folder) / "page.html"
            made.write_text(f'<!doctype html><html lang="en"><meta charset="utf-8"><title>Page</title>{body}', encoding="utf-8")
            return self.look(made, *given, code=code)[0]

    def test_what_a_third_reader_found(self):
        said = self.page("""<style>body{margin:20px}#row{direction:rtl;display:flex}#row b{width:60px;height:30px;background:#123;margin-left:16px}</style>
            <div id="row"><b></b><b id="off" style="margin-left:18px"></b><b></b><b></b></div>
            <div id="short" style="width:100px;overflow:hidden;white-space:nowrap"><span><strong>Words that need far more than that</strong></span></div>
            <p id="gone" style="color:#000;opacity:.2">Almost gone</p><div style="opacity:.3;background:#fff"><p id="under">Faded with its box</p></div>
            <p id="fine" style="opacity:.9">Still easy to read</p>""", "--measure")
        for line in ("18 between", "#short", "cut off at the side", "#gone", "contrast 1.6", "#under"):
            self.assertIn(line, said)
        self.assertNotIn("#fine", said)

    def test_two_buttons_of_one_kind_are_both_pressed(self):
        said = self.page("""<style>.b{padding:8px}</style><button class="b" onclick="this.style.width='300px'">Save</button>
            <p><button class="b" onclick="this.style.width='400px'">Drop</button></p>
            <p><input type="button" class="b" value="Keep" onclick="this.style.width='500px'"></p>
            <p><input type="button" class="b" value="Copy" onclick="this.style.width='600px'"></p>""", "--tour")
        self.assertRegex(said, "width [0-9.]+ to 500")
        self.assertRegex(said, "width [0-9.]+ to 600")
        self.assertRegex(said, "width [0-9.]+ to 300")
        self.assertRegex(said, "width [0-9.]+ to 400")

    def test_a_wide_sheet_is_not_cut_off(self):
        with tempfile.TemporaryDirectory() as folder:
            icon = Path(folder) / "big.svg"
            icon.write_text(ICON.replace('width="24" height="24"', 'width="1200" height="100"'), encoding="utf-8")
            self.assertGreater(len(self.look(icon)[1]), 1)

    def test_other_files_are_not_replaced(self):
        with tempfile.TemporaryDirectory() as folder, contextlib.redirect_stderr(io.StringIO()) as said:
            icon, sheet = Path(folder) / "a.svg", Path(folder) / "sheet.html"
            icon.write_text(ICON, encoding="utf-8")
            sheet.write_text("mine", encoding="utf-8")
            self.assertEqual(look.main([str(icon), "--out", folder]), 2)
            self.assertIn("holds other files", said.getvalue())
            self.assertEqual(sheet.read_text(encoding="utf-8"), "mine")
            for _ in range(2):  # its own folder may be used again
                self.assertEqual(look.main([str(icon), "--out", str(Path(folder) / "new")]), 0)
            (Path(folder) / "new" / "photo.png").write_bytes(b"mine")
            (Path(folder) / "new" / "report.md").write_text("mine", encoding="utf-8")
            self.assertEqual(look.main([str(icon), "--out", str(Path(folder) / "new")]), 2)
            self.assertIn("photo.png", said.getvalue())

    def test_the_tour_sends_nothing_twice(self):
        import http.server
        import threading
        sent = []

        class Site(http.server.BaseHTTPRequestHandler):
            def do_POST(self):
                sent.append(self.path)
                self.send_response(204)
                self.end_headers()

            def do_GET(self):
                self.send_response(200)
                self.send_header("Content-Type", "text/html")
                self.end_headers()
                self.wfile.write(b"""<button id="order" onclick="fetch('/order', {method: 'POST'})">Order</button>""")

            def log_message(self, *_):
                pass

        with http.server.ThreadingHTTPServer(("127.0.0.1", 0), Site) as server:
            threading.Thread(target=server.serve_forever, daemon=True).start()
            said, _ = self.look(f"http://127.0.0.1:{server.server_address[1]}/", "--do", "click:#order", "--tour")
            server.shutdown()
        self.assertIn("Buttons were not pressed", said)
        self.assertEqual(sent, ["/order"])

    def test_a_page_that_is_dark_by_itself(self):
        self.assertNotIn("Hard to read", self.page("<style>:root{color-scheme:dark}</style><p>Light words on what the browser paints", "--measure"))
        self.assertIn("contrast 1,", self.page("<style>p{color:#fff}</style><p>White words on white", "--measure"))

    def test_the_last_link_of_each_card(self):
        cards = """<style>main{display:flex;gap:16px}section{width:200px;border:1px solid #999;padding:16px}p,a{display:block;margin:0 0 8px}</style>
            <main><section><p>One line</p><a href="#a">More</a></section><section><p>%s</p><a href="#b">More</a></section></main>"""
        self.assertIn("higher than in the card beside it", self.page(cards % "Words that need more than one line in here", "--measure"))
        self.assertNotIn("in the card beside it", self.page(cards % "Also one", "--measure"))

    def test_a_style_that_is_missing(self):
        self.assertIn("The look is not complete, /style.css did not load", self.page('<link rel="stylesheet" href="/style.css"><p>Bare', "--measure"))

    def test_colours_written_in_other_ways(self):
        """A colour without blue is not see-through, and not every colour is written as rgb()."""
        said = self.page("""<style>body{background:#fff;color:#000}p{margin:0;padding:8px}</style>
            <p style="background:#000;color:#fff">On black</p><p style="background:rgb(0,100,0);color:#fff">On green</p>
            <p style="background:oklch(0.97 0 0)">On almost white</p><p style="background:color-mix(in oklab,red 0%,transparent)">On nothing</p>
            <p id="pale" style="color:oklch(0.95 0 0)">Pale words</p>""", "--measure")
        self.assertIn("Hard to read, if no picture lies behind: 1\n  #pale", said)
        self.assertNotIn("and oklch", said)

    def test_what_nobody_can_see(self):
        said = self.page("""<p>Shown</p><div style="opacity:0"><p style="color:#eee">Unseen words</p></div>
            <details><summary>More</summary><p style="color:#eee">Closed words</p></details>""", "--measure")
        self.assertNotIn("Hard to read", said)

    def test_pictures_that_only_seem_soft(self):
        """A picture need not fill its box, and srcset may give it more pixels than its width says."""
        import base64
        import zlib
        def png(wide):
            part = lambda kind, body: struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))
            data = part(b"IHDR", struct.pack(">IIBBBBB", wide, wide, 8, 2, 0, 0, 0)) + part(b"IDAT", zlib.compress((b"\0" + bytes(wide * 3)) * wide))
            return "data:image/png;base64," + base64.b64encode(b"\x89PNG\r\n\x1a\n" + data + part(b"IEND", b"")).decode()
        said = self.page(f"""<img src="{png(100)}" style="width:300px;height:100px;object-fit:contain">
            <img src="{png(100)}" style="width:300px;height:100px;object-fit:none">
            <img srcset="{png(200)} 2x" style="width:150px;height:150px">
            <img srcset="{png(200)} 200w, {png(400)} 400w" sizes="150px" style="width:150px;height:150px">
            <img src="{png(100)}" style="width:100px;height:100px;padding:0 40px">
            <img id="soft" src="{png(50)}" style="width:200px;height:200px">""", "--measure")
        self.assertIn("Pictures: 1\n  #soft: 50 px wide, shown on 200, looks soft", said)

    def test_a_body_as_high_as_the_window(self):
        """What flows out of it is still in the pictures of the whole page."""
        with tempfile.TemporaryDirectory() as folder:
            made = Path(folder) / "page.html"
            made.write_text("<!doctype html><style>html,body{height:100%;margin:0}div{height:2000px}</style><div>Long</div>", encoding="utf-8")
            _, pictures = self.look(made, "--width", "800", "--tour")
        self.assertIn("at-375-2.png", pictures)

    def test_the_tour_in_a_page_that_misbehaves(self):
        """No button may leave the page, save a file, or end the tour without a word."""
        said = self.page("""<style>button,div{height:40px;width:90px}.on{width:99px}</style>
            <div role="button" tabindex="0" id="own" onclick="this.style.width='150px'">Own</div>
            <button class="tab on" onclick="swap(this)">A</button><button class="tab" onclick="swap(this)">B</button>
            <button id="save" onclick="window.open('page.html?2') ? this.remove() : this.style.width='140px'">Save</button>
            <button id="away" onclick="location.href='page.html?1'">Away</button><button id="shy" onfocus="this.remove()">Shy</button>
            <button id="stuck" onclick="while(true){}">Stuck</button><button id="late">Late</button>
            <script>function swap(b){for(const x of document.querySelectorAll('.tab'))x.classList.toggle('on',x===b)}</script>""", "--tour")
        for line in ("#own: width 90 to 150", "#save: width 90 to 140", "leads to another page", "gone: #shy", "button.tab.on: width 99 to 90",
                     "the page hangs. Not pressed after that: #late"):
            self.assertIn(line, said)
        self.assertNotIn("gone: body > button.tab", said)

    def test_words_instead_of_a_selector(self):
        said, _ = self.look(PAGES / "tour.html", "--do", "click:text=Save all", "--moved")
        self.assertIn("#save: width 140 to 90", said)

    def test_words_to_put_the_focus_on(self):
        said = self.page("""<style>button:focus{width:200px}</style><button id="go"><span>Go on</span></button>""", "--do", "focus:text=Go on", "--moved")
        self.assertIn("#go: width", said)

    def test_a_page_with_a_look_of_its_own(self):
        self.assertIn("Nothing almost matches.", self.page("<p>Words<script>const look = 1</script>", "--measure"))

    def test_code_keeps_its_own_signs(self):
        said = self.page("""<p>Don’t stop, it says “go”. More…</p><pre><code>print("a", 'b') ...</code></pre>""", "--measure")
        self.assertNotIn("Words:", said)

    def test_what_a_second_reader_found(self):
        """Editable areas keep the focus, spaces in code and one colour written twice are no slips, hidden is not pressed."""
        body = """<main tabindex="-1"><div contenteditable id="ed">Edit</div></main><pre>x = 1  # note</pre>
            <style>#ed{width:100px}#ed:focus{width:200px}</style><p style="color:rgb(0,0,0)">a</p><p style="color:oklch(0 0 0)">b</p>
            <button id="inv" style="visibility:hidden">Inv</button>"""
        said = self.page(body, "--measure", "--do", "focus:#ed", "--moved")
        self.assertIn("#ed: width", said)
        self.assertNotIn("Words:", said)
        self.assertNotIn("oklch", said)
        self.assertIn("#inv is hidden", self.page(body, "--do", "click:#inv", code=2))

    def test_a_browser_that_does_not_go_away(self):
        class Stuck:
            def kill(self):
                pass

            def wait(self, seconds=None):
                if seconds is None:
                    raise AssertionError("waits for ever")
                raise subprocess.TimeoutExpired("browser", seconds)

        page = look.Page.__new__(look.Page)
        page.program, page.profile = Stuck(), tempfile.mkdtemp()
        page.close()
        self.assertFalse(Path(page.profile).exists())

    def test_nothing_hidden_is_clicked(self):
        said = self.page('<button id="gone" style="display:none">Gone</button>', "--do", "click:#gone", code=2)
        self.assertIn("#gone is hidden", said)

    def test_an_area_without_size(self):
        self.assertIn("has no size", self.look(PAGES / "clean.html", "--zoom", "0,0,0,10", code=2)[0])

    def test_an_address_with_a_part_loads_afresh(self):
        """The tour loads the page again before every press, also page.html#tab."""
        with tempfile.TemporaryDirectory() as folder:
            made = Path(folder) / "page.html"
            made.write_text("<!doctype html><p>Page", encoding="utf-8")
            page = look.Page(look.find_browser(), 800, 600, 1, False)
            try:
                page.open(made.as_uri() + "#tab")
                page.run("window.pressed = 1")
                page.open(made.as_uri() + "#tab")
                self.assertEqual(page.run("window.pressed || 0"), 0)
            finally:
                page.close()

    def test_what_moves(self):
        said, _ = self.look(PAGES / "slips.html", "--do", "click:#save", "--moved")
        self.assertIn("Moved or changed size: 2", said)
        self.assertIn("#warn: left", said)

    def test_enlarged(self):
        _, made = self.look(PAGES / "clean.html", "--zoom", "40,40,100,50", "--zoom", ".bar", "--times", "8", "--grid", "--pixels")
        self.assertEqual(made["zoom-1.png"], (800, 400))
        self.assertLessEqual(max(made["zoom-2.png"]), look.LONGEST)
        self.assertEqual(made["real-1.png"], (100, 50))
        self.assertIn("pixels-1.png", made)

    def test_icons_and_a_name_with_spaces(self):
        with tempfile.TemporaryDirectory() as folder:
            for name in ("one icon.svg", "two#2.svg"):
                (Path(folder) / name).write_text(ICON, encoding="utf-8")
            _, made = self.look(Path(folder) / "*.svg")
        self.assertIn("sheet-1.png", made)

    def test_a_wrong_selector(self):
        self.assertIn("nothing matches #nowhere", self.look(PAGES / "clean.html", "--zoom", "#nowhere", code=2)[0])


if __name__ == "__main__":
    unittest.main()
