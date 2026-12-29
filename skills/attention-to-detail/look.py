"""Look closely at a page or a picture: enlarge a part, measure edges and gaps, see what moves.

  python look.py page.html --measure
  python look.py http://localhost:3000 --zoom ".toolbar" --times 8 --grid
  python look.py page.html --do "click:#save" --moved
  python look.py icons/*.svg logo.png

It uses the Chrome, Edge, Brave or Chromium that is already on the computer, hidden and with an empty profile.
Pictures go to --out, or to a new temporary folder. What --measure prints are places to look at, not mistakes.
"""

import argparse
import base64
import contextlib
import glob
import html
import json
import os
import re
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import time
import urllib.request
import zlib
from pathlib import Path

PICTURES = {".svg", ".png", ".jpg", ".jpeg", ".webp", ".gif", ".avif"}
SCREEN_SCALES = (1, 1.25, 1.5, 2)
LONGEST = 2000  # pixels: AI tools shrink pictures that are larger than about this
HERE = Path(__file__).resolve().parent


def find_browser(environ=os.environ):
    if environ.get("LOOK_BROWSER"):
        return environ["LOOK_BROWSER"]
    for name in ("google-chrome", "chromium", "chromium-browser", "microsoft-edge", "brave-browser", "chrome", "msedge", "brave"):
        found = shutil.which(name)
        if found and os.path.isabs(found):  # not from the current folder, which may be a stranger's project
            return found
    roots = [environ.get(name) for name in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA")]
    places = [Path(root) / rest for root in roots if root for rest in (
        "Google/Chrome/Application/chrome.exe", "Microsoft/Edge/Application/msedge.exe",
        "BraveSoftware/Brave-Browser/Application/brave.exe", "Chromium/Application/chrome.exe")]
    places += [Path(f"/Applications/{name}.app/Contents/MacOS/{name}") for name in (
        "Google Chrome", "Microsoft Edge", "Brave Browser", "Chromium")]
    return next((str(place) for place in places if place.is_file()), None)


class Socket:
    """As much of a WebSocket as the browser's debugging port needs."""

    def __init__(self, port, path, timeout=30):
        self.plug = socket.create_connection(("127.0.0.1", port), timeout=timeout)
        key = base64.b64encode(os.urandom(16)).decode()
        self.plug.sendall((f"GET {path} HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                           f"Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n").encode())
        answer = b""
        while not answer.endswith(b"\r\n\r\n"):
            answer += self._take(1)
        if b" 101 " not in answer.split(b"\r\n")[0]:
            raise OSError("the browser refused the connection")

    def _take(self, count):
        data = bytearray()
        while len(data) < count:
            piece = self.plug.recv(min(count - len(data), 1 << 20))
            if not piece:
                raise OSError("the browser closed the connection")
            data += piece
        return bytes(data)

    def send(self, text):
        self.plug.sendall(frame(text.encode()))

    def receive(self):
        whole = b""
        while True:
            first, second = self._take(2)
            size = second & 127
            if size > 125:
                size = struct.unpack(">H", self._take(2))[0] if size == 126 else struct.unpack(">Q", self._take(8))[0]
            data = self._take(size)
            if first & 15 == 9:
                self.plug.sendall(frame(data, 10))
            elif first & 15 < 8:
                whole += data
                if first & 128:
                    return whole.decode()
            elif first & 15 == 8:
                raise OSError("the browser closed the connection")


def frame(data, kind=1):
    size = len(data)
    head = bytes([128 | kind]) + (bytes([128 | size]) if size < 126 else
                                  b"\xfe" + struct.pack(">H", size) if size < 65536 else b"\xff" + struct.pack(">Q", size))
    mask = os.urandom(4)
    return head + mask + bytes(byte ^ mask[i % 4] for i, byte in enumerate(data))


class Silent(OSError):
    """The page hangs."""


class Page:
    def __init__(self, browser, width, height, scale, dark):
        self.profile = tempfile.mkdtemp(prefix="look-profile-")
        self.program = subprocess.Popen(
            [browser, "--headless=new", "--remote-debugging-port=0", f"--user-data-dir={self.profile}", "--no-first-run",
             "--no-default-browser-check", "--disable-extensions", "--disable-sync", "--hide-scrollbars", "about:blank"],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.count = 0
        self.loaded = False
        try:
            port = self._port()
            direct = urllib.request.build_opener(urllib.request.ProxyHandler({}))
            with direct.open(f"http://127.0.0.1:{port}/json/list", timeout=10) as answer:
                target = next(t for t in json.load(answer) if t["type"] == "page")
            self.socket = Socket(port, "/" + target["webSocketDebuggerUrl"].split("/", 3)[3])
            self.call("Page.enable")
            self.call("Browser.setDownloadBehavior", behavior="deny")
            self.call("Page.addScriptToEvaluateOnNewDocument", source="""addEventListener("error", e => {
                if (e.target?.tagName === "LINK" && /stylesheet/.test(e.target.rel)) (window.lookMissing ||= []).push(e.target.getAttribute("href")); }, true)""")
            self.call("Emulation.setFocusEmulationEnabled", enabled=True)
            self.call("Emulation.setDeviceMetricsOverride", width=width, height=height, deviceScaleFactor=scale, mobile=False)
            self.call("Emulation.setEmulatedMedia", features=[{"name": "prefers-color-scheme", "value": "dark" if dark else "light"}])
        except BaseException:
            self.close()
            raise

    def _port(self):
        note = Path(self.profile) / "DevToolsActivePort"
        for _ in range(200):
            try:
                return int(note.read_text().split()[0])
            except (OSError, IndexError):  # not there yet, or the browser is still writing it
                pass
            time.sleep(0.1)
        raise OSError("the browser did not start")

    def call(self, method, **values):
        self.count += 1
        mine = self.count
        self.socket.send(json.dumps({"id": mine, "method": method, "params": values}))
        while True:
            try:
                answer = json.loads(self.socket.receive())
            except TimeoutError:
                raise Silent("the page did not answer for 30 seconds") from None
            self.loaded = self.loaded or answer.get("method") == "Page.loadEventFired"
            if answer.get("method") == "Page.javascriptDialogOpening":  # the page stands still until somebody answers
                print(f"The page asked: {answer['params'].get('message', '')[:80]} (answered with OK)")
                self.count += 1
                self.socket.send(json.dumps({"id": self.count, "method": "Page.handleJavaScriptDialog", "params": {"accept": True}}))
            if answer.get("id") == mine:
                if "error" in answer:
                    raise OSError(f"{method}: {answer['error'].get('message')}")
                return answer["result"]

    def run(self, script):
        answer = self.call("Runtime.evaluate", expression=script, returnByValue=True, awaitPromise=True)
        if "exceptionDetails" in answer:
            details = answer["exceptionDetails"]
            raise ValueError(details.get("exception", {}).get("description", details["text"]).split("\n")[0])
        return answer["result"].get("value")

    def open(self, address):
        self.loaded = False
        answer = self.call("Page.navigate", url=address)
        # With a #part, the same address again only scrolls. To load afresh, leave the page first.
        if not answer.get("errorText") and "loaderId" not in answer:
            self.call("Page.navigate", url="about:blank")
            self.loaded = False
            answer = self.call("Page.navigate", url=address)
        if answer.get("errorText"):
            raise OSError(f"cannot open {address}: {answer['errorText']}")
        for _ in range(150):
            # the event may still be the one of the page before
            if self.run("document.readyState") == "complete" and self.loaded:
                break
            time.sleep(0.1)
        self.run("document.fonts.ready.then(() => 0)")
        self.wait(300)

    def wait(self, milliseconds):
        time.sleep(milliseconds / 1000)

    def box(self, selector, scroll=False, then=""):
        """The box of the first match, in page coordinates. text=Save finds what says Save. then is run on it first."""
        find = f"document.querySelector({json.dumps(selector)})"
        if selector.startswith("text="):
            find = f"""(w => [...document.querySelectorAll("button, a, label, summary, [role], input, h1, h2, h3, p, span, td, li, div")].filter(e => e.getClientRects().length
                && (e.innerText || e.value || "").trim().toLowerCase() === w).pop())({json.dumps(selector[5:].strip().lower())})"""
        found = self.run(f"""(() => {{ const e = {find}; if (!e) return null;
            if ({json.dumps(scroll)}) e.scrollIntoView({{block: "nearest", inline: "nearest"}});
            {then};
            const r = e.getBoundingClientRect(); return [r.x, r.y, r.width, r.height, scrollX, scrollY]; }})()""")
        if not found:
            raise ValueError(f"nothing matches {selector}")
        if found == "hidden":
            raise ValueError(f"{selector} is hidden")
        return found

    def do(self, step):
        kind, _, value = step.partition(":")
        if kind == "wait":
            self.wait(min(int(value), 20000))
        elif kind in ("hover", "click", "hold"):
            # see-through things can be pressed, hidden and closed ones cannot
            x, y, w, h, _, _ = self.box(value, scroll=True, then='if (!e.checkVisibility({visibilityProperty: true})) return "hidden"')
            if not w or not h:  # the pointer would press on the corner of the window instead
                raise ValueError(f"{value} has no size, it may be hidden")
            spot = {"x": x + w / 2, "y": y + h / 2}
            self.call("Input.dispatchMouseEvent", type="mouseMoved", **spot)
            if kind != "hover":
                self.call("Input.dispatchMouseEvent", type="mousePressed", button="left", clickCount=1, **spot)
            if kind == "click":
                self.call("Input.dispatchMouseEvent", type="mouseReleased", button="left", clickCount=1, **spot)
        elif kind == "focus":
            # the words may stand in a span inside the button
            self.box(value, then="""e.focus({focusVisible: true});
                if (document.activeElement !== e) e.closest("a[href], button, input, select, textarea, summary, [tabindex]")?.focus({focusVisible: true})""")
        elif kind == "type":
            self.call("Input.insertText", text=value)
        elif kind == "press":
            codes = {"Tab": 9, "Enter": 13, "Escape": 27, "Space": 32, "ArrowLeft": 37, "ArrowUp": 38, "ArrowRight": 39, "ArrowDown": 40}
            if value not in codes:
                raise ValueError(f"press knows {', '.join(codes)}")
            key = " " if value == "Space" else value
            text = {"Enter": "\r", "Space": " "}.get(value)
            press = {"key": key, "code": value, "windowsVirtualKeyCode": codes[value]}
            self.call("Input.dispatchKeyEvent", type="keyDown", **press, **({"text": text} if text else {}))
            self.call("Input.dispatchKeyEvent", type="keyUp", **press)
        else:
            raise ValueError(f"unknown step {step}: use hover, click, hold, focus, type, press or wait")
        self.wait(350)

    def shot(self, area=None, times=1):
        more = {"clip": dict(zip(("x", "y", "width", "height"), area), scale=times), "captureBeyondViewport": True} if area else {}
        return base64.b64decode(self.call("Page.captureScreenshot", format="png", **more)["data"])

    def picture(self, path, area=None, times=1):
        path.write_bytes(self.shot(area, times))
        print(path)

    def close(self):
        try:
            if hasattr(self, "socket"):
                self.call("Browser.close")
        except (OSError, ValueError):
            pass
        if hasattr(self, "socket"):
            self.socket.plug.close()
        try:
            self.program.wait(5)
        except subprocess.TimeoutExpired:
            self.program.kill()
            with contextlib.suppress(subprocess.TimeoutExpired):  # on a busy computer it can take minutes to be gone
                self.program.wait(10)
        for _ in range(20):
            shutil.rmtree(self.profile, ignore_errors=True)
            if not os.path.exists(self.profile):
                break
            time.sleep(0.2)


GRID = """(times => { document.getElementById("look-grid")?.remove(); if (!times) return;
  const g = document.createElement("div"); g.id = "look-grid"; const line = `rgba(0,150,255,.45) 0 ${1 / times}px, transparent ${1 / times}px 1px`;
  g.style.cssText = `position:absolute;left:0;top:0;width:${document.documentElement.scrollWidth}px;height:${document.documentElement.scrollHeight}px;`
    + `z-index:2147483647;pointer-events:none;background:repeating-linear-gradient(90deg,${line}),repeating-linear-gradient(${line})`;
  document.documentElement.append(g); })"""


def own_width(path):
    """An SVG without a width of its own is as wide as its viewBox says; 0 means that the browser knows."""
    if path.suffix.lower() != ".svg":
        return 0
    head = re.search(r"<svg\b[^>]*>", path.read_text(encoding="utf-8", errors="replace"))
    if not head or re.search(r"""\swidth\s*=\s*["'][\d.]+(px)?["']""", head[0]):
        return 0
    box = re.search(r"""viewBox\s*=\s*["']\s*[-\d.]+[\s,]+[-\d.]+[\s,]+([\d.]+)""", head[0])
    return float(box[1]) if box else 0


def sheet(pictures, times):
    """A page that shows each picture as it looks on screens of different scales, then enlarged on a light and a dark ground."""
    rows = []
    for path in pictures:
        address, wide = html.escape(path.as_uri()), own_width(path)
        drawn = " class=pixels" if path.suffix.lower() != ".svg" else ""
        real = "".join(f'<figure><img src="{address}" data-wide="{wide}" data-times="{scale}"><figcaption>{scale:.0%}</figcaption></figure>' for scale in SCREEN_SCALES)
        grounds = "".join(f'<div class={ground}><div class=real>{real}</div><img src="{address}" data-wide="{wide}"{drawn}></div>' for ground in ("light", "dark"))
        rows.append(f"<section><h2>{html.escape(path.name)}</h2><div class=grounds>{grounds}</div></section>")
    return f"""<!doctype html><meta charset=utf-8><style>body{{font:13px system-ui;margin:16px;background:#fff;color:#222}}
      h2{{font-size:13px;margin:0 0 8px}} section{{margin:0 0 24px}} .grounds{{display:flex}} .grounds>div{{padding:16px}}
      .real{{display:flex;gap:24px;align-items:end;margin-bottom:16px}} figure{{margin:0}} figcaption{{margin-top:4px;opacity:.7}}
      .dark{{background:#222;color:#eee}} img{{display:block}} .pixels{{image-rendering:pixelated}}</style>{''.join(rows)}
      <script>onload = () => {{ for (const i of document.images) {{ const w = +i.dataset.wide || i.naturalWidth || 24;
        i.style.width = (i.dataset.times ? w * i.dataset.times : Math.min(w * {times}, 640)) + "px"; }} }}</script>"""


def pixels(parts, times):
    """A page that shows small pictures with every pixel enlarged, so that blur can be seen."""
    return "<!doctype html><style>body{margin:16px;background:#888}img{display:block;margin-bottom:16px;image-rendering:pixelated}</style>" + "".join(
        f'<img src="{html.escape(part.as_uri())}" width="{width * times:g}">' for part, width in parts)


def area_of(page, text):
    """x,y,w,h or a selector, with a little room around it."""
    if re.fullmatch(r"-?\d+(\.\d+)?(,-?\d+(\.\d+)?){3}", text):
        area = [float(part) for part in text.split(",")]
        if area[2] <= 0 or area[3] <= 0:
            raise ValueError(f"{text} has no size: it is x,y,width,height")
        return area
    x, y, w, h, right, down = page.box(text)
    if not w or not h:
        raise ValueError(f"{text} has no size, it may be hidden")
    return [max(0, x + right - 8), max(0, y + down - 8), w + 16, h + 16]


def whole(page, out, name, most=1):
    """The full page in parts that an AI tool can look at, at most this many beside each other."""
    # A short page ends with its body. A longer one may hold more than its body, which is often only as high as the window.
    wide, tall = page.run("""(e => [Math.ceil(e.scrollWidth), Math.ceil(Math.max(document.body.getBoundingClientRect().bottom + scrollY + 16,
        e.scrollHeight > innerHeight ? e.scrollHeight : 0))])(document.documentElement)""")
    if wide > LONGEST * most > LONGEST:
        print(f"The sheet is {wide} wide, only the first {LONGEST * most} are shown. Give smaller or fewer pictures")
    wide = min(wide, LONGEST * most)
    for part, (top, left) in enumerate(((top, left) for top in range(0, tall, 1400) for left in range(0, wide, LONGEST)), 1):
        page.picture(out / f"{name}-{part}.png", [left, top, min(LONGEST, wide - left), min(1400, tall - top)])


MOST = 30  # controls in one tour
SCROLL_THROUGH = """(async () => { for (let y = 0, n = 0; y < document.documentElement.scrollHeight && n < 30; y += innerHeight, n++) {
  scrollTo({top: y, behavior: "instant"}); await new Promise(done => setTimeout(done, 60)); } scrollTo({top: 0, behavior: "instant"}); })()"""


def pixels_of(png):
    """The colours in a picture the browser made: 8 bits, not interlaced, with or without transparency."""
    at, data, wide, step = 8, b"", 0, 3
    while at < len(png):
        length, kind = int.from_bytes(png[at:at + 4], "big"), png[at + 4:at + 8]
        body = png[at + 8:at + 8 + length]
        if kind == b"IHDR":
            wide, step = int.from_bytes(body[:4], "big"), {2: 3, 6: 4}[body[9]]
        elif kind == b"IDAT":
            data += body
        at += length + 12
    data, line = zlib.decompress(data), wide * step
    above, found = bytearray(line), []
    for start in range(0, len(data), line + 1):
        how, row = data[start], bytearray(data[start + 1:start + 1 + line])
        for i in range(line):
            left, up, corner = row[i - step] if i >= step else 0, above[i], above[i - step] if i >= step else 0
            if how == 4:
                guess = left + up - corner
                near = min((left, up, corner), key=lambda value: abs(guess - value))
            else:
                near = (0, left, up, (left + up) // 2)[how]
            row[i] = (row[i] + near) & 255
        found += [tuple(row[i:i + 3]) for i in range(0, line, step)]
        above = row
    return found


def stands_out(png):
    """How much of a small picture can be told from what lies around it: the share with a contrast of 3 or more to its corner."""
    def bright(colour):
        parts = [v / 3294.6 if v <= 10 else ((v / 255 + 0.055) / 1.055) ** 2.4 for v in colour]
        return 0.2126 * parts[0] + 0.7152 * parts[1] + 0.0722 * parts[2]
    dots = [bright(colour) for colour in pixels_of(png)]
    return sum((max(dot, dots[0]) + 0.05) / (min(dot, dots[0]) + 0.05) >= 3 for dot in dots) / len(dots)


def moved(before, after):
    lines = []
    for name, old in before.items():
        new = after.get(name)
        if new is None:
            if old[4]:
                lines.append(f"  gone: {name}")
        elif (old[4] or new[4]) and any(abs(a - b) >= 0.5 for a, b in zip(old[:4], new)):
            parts = [f"{label} {a:g} to {b:g}" for label, a, b in zip(("left", "top", "width", "height"), old, new) if abs(a - b) >= 0.5]
            lines.append(f"  {name}: {', '.join(parts)}")
    lines += [f"  new: {name}" for name, new in after.items() if new[4] and name not in before]
    return lines


def tour(page, given, out, measure, address):
    """What is easily forgotten: other widths, the keyboard, the pointer, and every button once."""
    def ask(script):
        return page.run(f"window.lookTool.{script}")

    def size(width):
        page.call("Emulation.setDeviceMetricsOverride", width=width, height=given.height, deviceScaleFactor=given.scale, mobile=False)
        page.wait(350)

    def fresh():
        if given.do and not address.startswith("file:"):  # the steps ran once, and a second time could send or order again
            page.run(f"{measure}; 0")
            return
        page.open(address)
        page.run(SCROLL_THROUGH)  # what appears only when scrolled to has appeared
        page.run(f"{measure}; 0")
        for step in given.do:
            page.do(step)

    fresh()
    for width in (768, 375):
        if width >= given.width:
            continue
        size(width)
        print(f"At {width} wide:", *(ask("narrow()") or ["  nothing cut off"]), sep="\n")
        whole(page, out, f"at-{width}")
    size(given.width)

    names = ask("controls()")
    more = f" The first {MOST} were tried." if len(names) > MOST else ""
    kinds, names = len(names), names[:MOST]
    blind = [name for i, name in enumerate(names) if not ask(f"focus({i})")]
    print(f"Reached with the keyboard: {kinds} kinds of controls, no sign of focus on {len(blind)}.{more}", *(f"  {name}" for name in blind), sep="\n")
    same = []
    for i, name in enumerate(names):
        page.call("Input.dispatchMouseEvent", type="mouseMoved", x=0, y=0)
        spot = dict(zip("xy", ask(f"spot({i})")))
        page.wait(200)
        before = ask("places()")
        page.call("Input.dispatchMouseEvent", type="mouseMoved", **spot)
        page.wait(250)
        lines = moved(before, ask("places()"))
        if lines:
            same += [f"  pointing at {name}:", *(f"  {line}" for line in lines[:4])]
    names = ask("rounded()")
    for i, name in enumerate(names):
        page.call("Input.dispatchMouseEvent", type="mouseMoved", **dict(zip("xy", ask(f"spot({i})"))))
        page.wait(250)
        if ask(f"pokes({i})"):
            same.append(f"  pointing at {name}: its ground sticks out at the rounded corners")
    print("Reached with the pointer:", *(same or ["  nothing jumps"]), sep="\n")

    fresh()
    names = ask("press()")
    visible = {picture: stands_out(page.shot(area)) for picture, area in ask("own()")}
    if not address.startswith("file:"):
        print("Buttons were not pressed, because pressing may change real data. Press the harmless ones yourself with --do click:... --moved")
        return
    page.call("Network.enable")
    page.call("Network.emulateNetworkConditions", offline=True, latency=0, downloadThroughput=0, uploadThroughput=0)
    page.call("Page.addScriptToEvaluateOnNewDocument", source="window.open = () => null")  # a second window would not be cut off
    print("Pressed, one at a time:" if len(names) <= MOST else f"Pressed, one at a time, the first {MOST} of {len(names)}:")
    quiet = []
    names = names[:MOST]
    for number, name in enumerate(names, 1):
        fresh()
        there = ask("controls(true)")
        i = there.index(name) if name in there else None
        if i is None:
            print(f"  {name}: was not there when its turn came")
            continue
        x, y = ask(f"spot({i})")
        page.wait(150)
        before, dark = ask("places()"), ask("theme()")
        for kind in ("mouseMoved", "mousePressed", "mouseReleased"):
            try:
                page.call("Input.dispatchMouseEvent", type=kind, x=x, y=y, **({} if kind == "mouseMoved" else {"button": "left", "clickCount": 1}))
            except Silent:
                rest = names[number:]
                if quiet:
                    print(f"  nothing moved: {', '.join(quiet)}")
                print(f"  {name}: the page hangs" + (f". Not pressed after that: {', '.join(rest)}" if rest else ""))
                return
        page.wait(400)
        try:
            lines, turned = moved(before, ask("places()")), ask("theme()") != dark
        except ValueError:  # what measures is gone with the page
            print(f"  {name}: leads to another page, or loads this one again")
            continue
        if not lines and not turned:
            quiet.append(name)
            continue
        print(f"  {name}: {len(lines)} moved or changed size", *(f"  {line}" for line in lines[:6]), sep="\n")
        if turned:
            print("    the page turned dark or light", *(f"    {line}" for line in ask("narrow()")), sep="\n")
            page.call("Input.dispatchMouseEvent", type="mouseMoved", x=0, y=0)
            page.wait(300)
            for picture, area in ask("own()"):
                now = stands_out(page.shot(area))
                if now < visible.get(picture, 0) / 2:
                    print(f"    {picture}: hardly visible now, {now:.0%} of it stands out, {visible[picture]:.0%} before")
        page.call("Input.dispatchMouseEvent", type="mouseMoved", x=0, y=0)
        page.picture(out / f"pressed-{number}.png")
    if quiet:
        print(f"  nothing moved: {', '.join(quiet)}")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("what", nargs="+", help="an address, an HTML file, or pictures (SVG, PNG and others)")
    parser.add_argument("--width", type=int, default=1440)
    parser.add_argument("--height", type=int, default=900)
    parser.add_argument("--scale", type=float, default=1, help="screen scale, such as 1.25 for 125%%")
    parser.add_argument("--dark", action="store_true", help="tell the page that the user prefers dark")
    parser.add_argument("--do", action="append", default=[], metavar="STEP",
                        help="hover:SELECTOR, click:, hold:, focus:, type:TEXT, press:Tab, wait:MILLISECONDS; may be repeated")
    parser.add_argument("--zoom", action="append", default=[], metavar="AREA", help="a selector or x,y,width,height; may be repeated")
    parser.add_argument("--times", type=float, default=8, help="how many times larger, 8 if not given")
    parser.add_argument("--grid", action="store_true", help="draw the pixel grid over enlarged parts")
    parser.add_argument("--pixels", action="store_true", help="also show the enlarged parts as the screen draws them, pixel by pixel")
    parser.add_argument("--measure", action="store_true", help="list edges, gaps, sizes and colours that almost match")
    parser.add_argument("--tour", action="store_true",
                        help="also look at the page at 768 and 375 wide, reach every control with keyboard and pointer, and press every button once (only in a page from a file)")
    parser.add_argument("--moved", action="store_true", help="list what moved or changed size during the --do steps")
    parser.add_argument("--out", type=Path, help="folder for the pictures")
    given = parser.parse_args(argv)
    if not (0 < given.times <= 40 and 0 < given.scale <= 4 and 0 < given.width <= 8000 and 0 < given.height <= 8000):
        parser.error("--times goes up to 40, --scale up to 4, --width and --height up to 8000")

    names = []
    for text in given.what:
        matches = sorted(glob.glob(text)) if re.search(r"[*?]", text) and "://" not in text else [text]
        if not matches:
            parser.error(f"no file matches {text}")
        names.extend(matches)
    files = [None if re.match(r"(?i)https?://", name) else Path(name).resolve() for name in names]
    missing = [name for name, file in zip(names, files) if file and not file.is_file()]
    if missing:
        parser.error(f"no such file: {', '.join(missing)}")
    pictures = all(file and file.suffix.lower() in PICTURES for file in files)
    if len(names) > 1 and not pictures:
        parser.error("give one page, or any number of pictures")

    browser = find_browser()
    if not browser:
        print("No Chrome, Edge, Brave or Chromium found. Put the path of one into LOOK_BROWSER.", file=sys.stderr)
        return 2
    out = (given.out or Path(tempfile.mkdtemp(prefix="look-"))).resolve()
    mine = out / ".look"
    known = mine.read_text(encoding="utf-8").split("\n") if mine.is_file() else []
    others = [f.name for f in out.iterdir() if f.name not in known and (f.suffix.lower() == ".png" or f.name in ("sheet.html", "pixels.html"))] if out.is_dir() else []
    if others:
        print(f"look: {out} holds other files, and mine could replace them: {', '.join(others[:3])}. Give a new folder", file=sys.stderr)
        return 2
    out.mkdir(parents=True, exist_ok=True)
    page = None
    try:
        page = Page(browser, given.width, given.height, given.scale, given.dark)
        if pictures:
            made = out / "sheet.html"
            made.write_text(sheet(files, given.times), encoding="utf-8")
            page.open(made.as_uri())
            whole(page, out, "sheet", 10)
            broken = page.run("[...new Set([...document.images].filter(i => !i.naturalWidth).map(i => decodeURIComponent(i.src.split('/').pop())))]")
            if broken:
                print(f"look: not a picture the browser can show: {', '.join(broken)}", file=sys.stderr)
            return 2 if broken else 0
        page.open(files[0].as_uri() if files[0] else names[0])
        page.run(SCROLL_THROUGH)
        page.wait(200)  # pictures that wait until they are scrolled to are there now
        # inside a function, so that a page with a "look" of its own is no matter
        measure = "window.lookTool = (() => {" + (HERE / "measure.js").read_text(encoding="utf-8") + "\nreturn look; })()"
        before = page.run(f"{measure}; window.lookTool.places()") if given.moved else None
        for step in given.do:
            page.do(step)
        page.picture(out / "whole.png")
        small = []
        for number, text in enumerate(given.zoom, 1):
            area = area_of(page, text)
            times = min(given.times, LONGEST / given.scale / max(area[2], area[3]))
            if times < given.times:
                print(f"{text} is {area[2]:g} by {area[3]:g}: enlarged {times:.1f} times, choose a smaller part to see more")
            if given.pixels:
                area = [round(area[0]), round(area[1]), round(area[2]), round(area[3])]
                small.append((out / f"real-{number}.png", area[2]))
                page.picture(small[-1][0], area)
            page.run(f"{GRID}({times if given.grid and times >= 4 else 0})")
            page.picture(out / f"zoom-{number}.png", area, times)
            page.run(f"{GRID}(0)")
        if given.moved:
            lines = moved(before, page.run(f"{measure}; window.lookTool.places()"))
            print(f"Moved or changed size: {len(lines)}", *lines[:40], sep="\n")
        if given.measure:
            print(page.run(f"{measure}; window.lookTool.report()"))
        if given.tour:
            tour(page, given, out, measure, files[0].as_uri() if files[0] else names[0])
        if small:
            made = out / "pixels.html"
            made.write_text(pixels(small, given.times), encoding="utf-8")
            page.open(made.as_uri())
            whole(page, out, "pixels", 10)
        return 0
    except (OSError, ValueError, StopIteration) as problem:
        print(f"look: {problem or 'the browser gave no page'}", file=sys.stderr)
        return 2
    finally:
        if page:
            page.close()
        mine.write_text("\n".join(sorted(f.name for f in out.iterdir() if f.suffix.lower() in (".png", ".html") or f == mine)), encoding="utf-8")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
