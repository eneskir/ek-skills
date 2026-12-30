"""Looks at every frame and the sound of a finished video, and writes a report that auto-check asks for before the video is shown.

python video_check.py <video> [--log <recorder log.json>] [--ok "<seconds>=<reason>" ...] [--asked "<the user's words>"]

It measures choppy movement (a thing that jumps, stands still for some frames and jumps again), jumps, flashes, dead time and
loudness, and makes picture sheets: the whole film, every frame of the first 2 seconds, the first 25 frames of each finding and a
close-up of every click when the recorder logged them ({"presses": [[frame, x, y], ...], "width": page width}).
FAIL: fix it. LOOK: fix it or close it with --ok and a reason. When the user asked for a choppy, jumpy or stop-motion look, --asked with
their exact words closes the findings about movement, in the whole film or in one part ("3-8=<words>", in seconds). Flashes, sound and
dead time stay. Then open every sheet. Needs ffmpeg, numpy and opencv.
"""
import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import cv2
import numpy as np

W = 270
HOME = Path(os.environ.get("AUTO_CHECK_HOME") or Path.home() / ".auto-check")
REPORTS = HOME / "videos"


MOVES = re.compile(r"choppy|starts at full speed|sudden jump|read as a pop")


def ffmpeg():
    """The one in config.json ("ffmpeg": path), or the one that the system finds."""
    config = HOME / "config.json"
    own = json.loads(config.read_text(encoding="utf-8-sig")).get("ffmpeg") if config.exists() else ""
    return own or shutil.which("ffmpeg") or sys.exit("ffmpeg was not found; install it or write its path into config.json as \"ffmpeg\"")


def fingerprint(path):
    mark = hashlib.sha256()
    with open(path, "rb") as f:
        while part := f.read(1 << 20):
            mark.update(part)
    return mark.hexdigest()


def frames(path):
    cap = cv2.VideoCapture(str(path))
    if not cap.isOpened():
        sys.exit("cannot open " + str(path))
    fps, promised, out, times = cap.get(cv2.CAP_PROP_FPS), cap.get(cv2.CAP_PROP_FRAME_COUNT), [], []
    while True:
        ok, im = cap.read()
        if not ok:
            break
        times.append(cap.get(cv2.CAP_PROP_POS_MSEC))
        out.append(cv2.resize(im, (W, round(im.shape[0] * W / im.shape[1])), interpolation=cv2.INTER_AREA))
    if len(out) < 2:
        sys.exit("no frames in " + str(path))
    if len(out) < promised * 0.99 - 2:
        sys.exit("only %d of %d frames can be read, the file is damaged or not finished: %s" % (len(out), promised, path))
    line = np.linspace(times[0], times[-1], len(times))  # where the frames would be at one rate; a slower and a faster part leave it
    # Stamps that never move forward were not read. A flat line would look perfectly even.
    if not fps > 0 or times[-1] <= times[0] or max(np.diff(times)) > 1900 / fps or max(abs(times - line)) > max(150, 1900 / fps):
        sys.exit("the time between the frames is not always the same, so nothing can be measured. Make a copy with a fixed rate (ffmpeg -i in.mp4 -r 60 out.mp4), then check and show that copy: " + str(path))
    return fps, np.stack(out)


def spans(marks, gap):
    """Groups frame numbers that are at most `gap` apart."""
    out = []
    for i in marks:
        if out and i - out[-1][-1] <= gap:
            out[-1].append(i)
        else:
            out.append([i])
    return out


def movement(F, fps):
    """Changed share of the picture in % for each frame, and how far things moved, in % of the height."""
    gray = [cv2.cvtColor(f, cv2.COLOR_BGR2GRAY) for f in F]
    n, h = len(F), F.shape[1]
    change = np.zeros(n)
    for i in range(1, n):
        change[i] = (cv2.absdiff(gray[i], gray[i - 1]) > 12).mean() * 100
    flow = cv2.DISOpticalFlow_create(cv2.DISOPTICAL_FLOW_PRESET_MEDIUM)

    def step(i):
        v = flow.calc(gray[i - 1], gray[i], None)
        ink = np.hypot(v[..., 0], v[..., 1])[cv2.absdiff(gray[i], gray[i - 1]) > 12]
        return float(np.percentile(ink, 90)) / h * 100 if ink.size > 20 else 0.0

    def recoloured(i):
        """True when the outlines stay where they were: only the colours changed."""
        a, b = (cv2.Canny(g, 60, 140) for g in (gray[i - 1], gray[i]))
        a[cv2.dilate(cv2.absdiff(gray[i], gray[i - 1]), np.ones((3, 3), np.uint8)) <= 12] = 0
        lines = np.count_nonzero(a)
        return lines > 60 and np.count_nonzero(a & cv2.dilate(b, np.ones((3, 3), np.uint8))) > 0.7 * lines

    return change, step, recoloured


def flashes(F, fps):
    """For each frame the share of the picture, in %, that turned bright and dark at least 3 times in the last second.

    A turn counts where a good part of the picture turns in the same frame: a thing that only moves past turns place after place."""
    light = np.stack([cv2.resize(cv2.cvtColor(f, cv2.COLOR_BGR2GRAY), (12, 15), interpolation=cv2.INTER_AREA) for f in F]).astype(float)
    high, low, way = light[0].copy(), light[0].copy(), np.zeros(light[0].shape)
    turns = np.zeros(light.shape)
    for i, now in enumerate(light):
        high, low = np.maximum(high, now), np.minimum(low, now)
        down, up = (way >= 0) & (now < high - 25), (way <= 0) & (now > low + 25)
        turns[i] = down * (down.mean() > 0.06) + up * (up.mean() > 0.06)
        way = np.where(down, -1, np.where(up, 1, way))
        high, low = np.where(down | up, now, high), np.where(down | up, now, low)
    total = np.cumsum(turns, axis=0)
    second = max(1, round(fps))
    total[second:] -= total[:-second].copy()
    return (total >= 6).mean(axis=(1, 2)) * 100


def findings(F, fps):
    change, step, recoloured = movement(F, fps)
    n, near = len(F), max(2, round(fps / 15))
    quiet = np.array([np.median(np.r_[change[max(1, i - near):i], change[i + 1:i + near + 1], 0 if i < 2 else change[i - 1]]) for i in range(n)])
    alone = [i for i in range(1, n) if change[i] > 1.5 and change[i] > 4 * quiet[i] + 0.5]
    big = {i: s for i in alone if (s := step(i)) > 1.2 and not recoloured(i)}
    out, used = [], set()
    for group in spans(sorted(big), fps * 0.4):
        if len(group) >= 3:
            used.update(group)
            rate = (len(group) - 1) / ((group[-1] - group[0]) / fps)
            out.append(("FAIL", group[0], group[-1], "choppy: something moves at only %.0f pictures a second in a %.0f-frame video, up to %.0f%% of the height at once. "
                        "It looks like a few frames, however long you make it" % (rate, fps, max(big[i] for i in group))))
    choppy = set(used)
    # Movement that starts at full speed: a big first step, and then it goes on.
    for i in range(2, n - 3):
        if i not in used and change[i] > 1.5 and change[i] > 3 * change[i - 1] + 1 and min(change[i + 1:i + 3]) > 1:
            first = step(i)
            if first > 2.5 and min(step(i + 1), step(i + 2)) > 1.5:
                used.add(i)
                out.append(("LOOK", i, i, "a move starts at full speed, with a first step of %.0f%% of the height; ease it in" % first))
    for i in sorted(set(big) - used):
        out.append(("LOOK", i, i, "one sudden jump (%.0f%% of the picture changes in one frame, moved %.0f%% of the height)" % (change[i], big[i])))
    # Movement that is over before the eye can follow it.
    busy = [g for g in spans([i for i in range(1, n) if change[i] > 1.0 and i not in choppy], max(1, fps / 20)) if 2 <= len(g)]
    for g in busy:
        if (g[-1] - g[0] + 1) / fps < 0.3:
            far = sum(step(i) for i in g)
            if far > 15:
                out.append(("LOOK", g[0], g[-1], "a big move (%.0f%% of the height) is over in %d frames, %.2f s; it may read as a pop" % (far, len(g), len(g) / fps)))
    for g in spans([i for i in range(1, n) if change[i] < 0.02], 1):
        if len(g) / fps > 2 and g[-1] < n - 2:
            out.append(("LOOK", g[0], g[-1], "nothing moves for %.1f s" % (len(g) / fps)))
    share = flashes(F, fps)
    for g in spans([i for i in range(n) if share[i] > 6], fps):
        most = max(share[g])
        out.append(("FAIL" if most >= 25 else "LOOK", max(0, g[0] - round(fps)), g[-1], "flashes: %.0f%% of the picture turns bright and dark 3 times or more in a second" % most))
    return sorted(out, key=lambda x: x[1]), change


def sound(path):
    done = subprocess.run([ffmpeg(), "-hide_banner", "-nostats", "-i", str(path), "-vn", "-af", "ebur128=peak=true", "-f", "null", "-"], capture_output=True, text=True, errors="replace")
    r = done.stderr
    if "Input #0" not in r:
        sys.exit("ffmpeg cannot open the file: " + r.strip()[-300:])
    if "Audio:" not in r:
        return {}, []
    if done.returncode:
        sys.exit("ffmpeg cannot read the sound: " + r.strip()[-300:])
    level = re.findall(r"t:\s*([\d.]+)\s.*?M:\s*(-?[\d.]+)", r)
    whole, peak = re.findall(r"I:\s+(-?[\d.]+) LUFS", r)[-1], re.findall(r"Peak:\s+(-?[\d.]+|-inf) dBFS", r)
    whole, peak = float(whole), float(peak[-1]) if peak else -99.0
    loud = [(float(t), float(m)) for t, m in level if float(m) > whole + 9]
    out = [("FAIL", None, "the sound clips (peak %.1f dB)" % peak)] if peak > -1 else []
    for g in spans([round(t * 10) for t, _ in loud], 5):
        top = max(m for t, m in loud if g[0] <= round(t * 10) <= g[-1])
        out.append(("LOOK", g[0] / 10, "sound %.0f dB louder than the rest of the film" % (top - whole)))
    return {"loudness": whole, "peak": peak}, out


def save(path, im):
    if not cv2.imwrite(str(path), im, [cv2.IMWRITE_JPEG_QUALITY, 85]):
        sys.exit("cannot write " + str(path))


def sheet(F, picks, fps, path, cols):
    k = 150 / F.shape[2]
    tiles = []
    for i in picks:
        t = cv2.resize(F[i], None, fx=k, fy=k, interpolation=cv2.INTER_AREA)
        cv2.rectangle(t, (0, 0), (66, 14), (255, 255, 255), -1)
        cv2.putText(t, "%d %.2f" % (i, i / fps), (2, 11), 0, 0.34, (0, 0, 200), 1, cv2.LINE_AA)
        tiles.append(cv2.copyMakeBorder(t, 1, 1, 1, 1, cv2.BORDER_CONSTANT, value=(120, 120, 120)))
    while len(tiles) % cols:
        tiles.append(np.zeros_like(tiles[0]))
    save(path, np.vstack([np.hstack(tiles[r:r + cols]) for r in range(0, len(tiles), cols)]))
    return str(path).replace("\\", "/")


def clicks(video, log, path):
    """A close-up of the place under the pointer at every click."""
    cap, tiles = cv2.VideoCapture(str(video)), []
    width = log.get("width") or 864
    for n, (f, x, y) in enumerate((p[:3] for p in log["presses"]), 1):
        cap.set(cv2.CAP_PROP_POS_FRAMES, f)
        ok, im = cap.read()
        if not ok:
            print("  click %d at frame %s is not on the click sheet: there is no such frame" % (n, f))
            continue
        k, r = im.shape[1] / width, round(90 * im.shape[1] / width)
        im = cv2.copyMakeBorder(im, r, r, r, r, cv2.BORDER_CONSTANT)
        t = cv2.resize(im[round(y * k):round(y * k) + 2 * r, round(x * k):round(x * k) + 2 * r], (240, 240))
        cv2.putText(t, "%d: %.1fs" % (n, f / cap.get(cv2.CAP_PROP_FPS)), (6, 18), 0, 0.5, (0, 0, 220), 1, cv2.LINE_AA)
        tiles.append(t)
    if not tiles:
        return []
    while len(tiles) % 7:
        tiles.append(np.zeros_like(tiles[0]))
    save(path, np.vstack([np.hstack(tiles[r:r + 7]) for r in range(0, len(tiles), 7)]))
    return [str(path).replace("\\", "/")]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("video")
    ap.add_argument("--log")
    ap.add_argument("--ok", action="append", default=[], help="seconds=reason, closes a LOOK")
    ap.add_argument("--asked", action="append", default=[], help="the user's exact words that ask for this movement, or from-to=words for one part")
    a = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    asked = [(float(m[1] or 0), float(m[2] or "inf"), m[3].strip()) for m in (re.fullmatch(r"(?s)(?:([\d.]+)-([\d.]+)=)?(.*)", o) for o in a.asked)]
    if any(len(re.findall(r"\w+", words)) < 2 for _, _, words in asked):
        sys.exit("--asked needs the user's own words, for example \"make it look like stop motion\"")
    mark = fingerprint(a.video)
    fps, F = frames(a.video)
    found, _ = findings(F, fps)
    levels, heard = sound(a.video)
    rows = [{"kind": k, "at": round(s / fps, 2), "to": round(e / fps, 2), "what": w} for k, s, e, w in found] + [{"kind": k, "at": t, "to": t, "what": w} for k, t, w in heard]
    closed = [(float(t), why.strip()) for t, _, why in (o.partition("=") for o in a.ok)]
    for r in rows:
        r["ok"] = next((why for t, why in closed if r["kind"] == "LOOK" and r["at"] is not None and abs(t - r["at"]) <= 0.15 and len(why) > 8), "")
        r["asked"] = "" if r["ok"] or not MOVES.search(r["what"]) else next((w for s, e, w in asked if s - 0.15 <= r["at"] and r["to"] <= e + 0.15), "")
        r["ok"] = r["ok"] or r["asked"] and "the user asked: " + r["asked"]
    folder = REPORTS / mark[:16]
    folder.mkdir(parents=True, exist_ok=True)
    n, every = len(F), max(1, round(fps / 5))
    whole, start = list(range(0, n, every)), list(range(0, min(n, round(fps * 2))))
    sheets = [sheet(F, start, fps, folder / "start.jpg", 12)]
    sheets += [sheet(F, whole[i:i + 96], fps, folder / ("whole-%d.jpg" % (i // 96 + 1)), 12) for i in range(0, len(whole), 96)]
    near = [i for k, s, e, w in found if "nothing moves" not in w for i in range(max(0, s - 4), min(n, min(e, s + 24) + 5))]
    near = sorted(set(near) - set(start))
    unseen, near = near[480:], near[:480]
    sheets += [sheet(F, near[i:i + 96], fps, folder / ("found-%d.jpg" % (i // 96 + 1)), 12) for i in range(0, len(near), 96)]
    if a.log:
        sheets += clicks(a.video, json.loads(Path(a.log).read_text(encoding="utf-8")), folder / "clicks.jpg")
    left = [r for r in rows if not r["ok"]]
    report = {"video": str(Path(a.video).resolve()).replace("\\", "/"), "sha256": mark, "seconds": round(n / fps, 2), "fps": round(fps, 2), **levels, "rows": rows, "sheets": sheets, "open": len(left)}
    if fingerprint(a.video) != mark:
        sys.exit("the file changed while it was checked; check it again: " + a.video)
    part = folder / ("report.%d.part" % os.getpid())
    part.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(part, folder / "report.json")
    print("%s: %d frames, %.1f s, %.0f fps%s" % (Path(a.video).name, n, n / fps, fps, ", loudness %.1f LUFS, peak %.1f dB" % (levels["loudness"], levels["peak"]) if levels else ", no sound"))
    for r in rows:
        when = "" if r["at"] is None else "%.2f-%.2f s: " % (r["at"], r["to"]) if r["to"] != r["at"] else "%.2f s: " % r["at"]
        print(" ", "closed" if r["ok"] else r["kind"], when + r["what"], "(%s)" % r["ok"] if r["ok"] else "")
    if unseen:
        print("  the findings after %.1f s are not on the found sheets, there are too many; fix the first ones and check again" % (unseen[0] / fps))
    print("open: %d. Open every sheet now:" % len(left), *sheets, sep="\n  ")
    sys.exit(1 if left else 0)


if __name__ == "__main__":
    main()
