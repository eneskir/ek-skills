// Lists what almost matches on a page: edges, gaps, sizes, colours, corners. Every line is a place to look at, not a mistake.
// Run it in the page with any browser tool, then call look.report(). look.py does this for you.
var look = (() => {
  const NEAR = 4;       // px: closer than this and not equal looks like a slip, further apart looks like a choice
  const FAR = 8;        // the same, for things that stand right below each other
  const LINES = 12;     // lines per heading
  const round = n => Math.round(n * 100) / 100;
  const name = e => {
    const part = x => x.id ? "#" + x.id : x.tagName.toLowerCase() + [...x.classList].slice(0, 2).map(c => "." + c).join("");
    const text = (e.innerText || e.getAttribute("aria-label") || (/^(button|submit|reset)$/.test(e.type) && e.value) || "").trim().replace(/\s+/g, " ").slice(0, 24);
    const twins = e.parentElement ? [...e.parentElement.children].filter(x => part(x) === part(e)) : [e];
    return (e.id || !e.parentElement ? "" : part(e.parentElement) + " > ") + part(e)
      + (twins.length > 1 ? `[${twins.indexOf(e) + 1}]` : "") + (text ? ` "${text}"` : "");
  };
  const seen = e => {
    const r = e.getBoundingClientRect(), s = getComputedStyle(e);
    const forReaders = (r.width <= 2 && r.height <= 2 && s.overflow !== "visible") || s.clip === "rect(0px, 0px, 0px, 0px)" || /inset\((50|100)%/.test(s.clipPath);
    const shown = e.checkVisibility?.({ opacityProperty: true, visibilityProperty: true }) ?? true;   // also not inside something see-through or closed
    return r.width > 0 && r.height > 0 && s.visibility !== "hidden" && s.opacity !== "0" && shown && !forReaders && r.right + scrollX > 0 && e.id !== "look-grid";
  };
  const clear = c => c === "transparent" || /(^rgba\(.*,|\/) ?0\)$/.test(c);     // rgb(0, 100, 0) ends in 0 too
  const hasText = e => [...e.childNodes].some(n => n.nodeType === 3 && n.data.trim());
  const drawn = e => {
    const s = getComputedStyle(e);
    return !clear(s.backgroundColor) || s.backgroundImage !== "none" || s.boxShadow !== "none"
      || ["Top", "Right", "Bottom", "Left"].some(k => parseFloat(s[`border${k}Width`]) > 0 && !clear(s[`border${k}Color`]))
      || /^(IMG|SVG|CANVAS|VIDEO|INPUT|SELECT|TEXTAREA|BUTTON)$/i.test(e.tagName);
  };
  const inside = root => [...root.querySelectorAll("*")].flatMap(e => e.shadowRoot ? [e, ...inside(e.shadowRoot)] : [e]);   // open web components too
  const all = () => inside(document.body).filter(e => !e.closest("svg")?.contains(e.parentElement) && !/^(SCRIPT|STYLE|BR)$/.test(e.tagName) && seen(e));
  const textBox = e => {         // the box of the words, not of the line that holds them
    const range = document.createRange(); range.selectNodeContents(e); return range.getBoundingClientRect();
  };
  const inkLeft = e => {         // where the first thing that can be seen inside begins
    if (drawn(e)) return e.getBoundingClientRect().left;
    const inner = [...e.children].filter(seen).map(inkLeft);
    if (hasText(e)) inner.push(textBox(e).left);
    return Math.min(...inner, Infinity);
  };
  const section = (title, found) => {
    if (!found.length) return [];
    const times = new Map(); found.forEach(x => times.set(x, (times.get(x) || 0) + 1));
    const lines = [...times].map(([x, n]) => `  ${x}${n > 1 ? ` (${n} times)` : ""}`);
    return [`${title}: ${found.length}`, ...lines.slice(0, LINES), ...(lines.length > LINES ? [`  and ${lines.length - LINES} more`] : [])];
  };

  // Things below each other in one parent: their left edges, and the right edges of boxes, are meant to line up.
  const edges = parents => {
    const out = [];
    for (const parent of parents) {
      const kids = [...parent.children].filter(e => seen(e) && !/^(absolute|fixed)$/.test(getComputedStyle(e).position));
      const boxes = kids.map(e => e.getBoundingClientRect());
      if (kids.length < 3 || !boxes.every((b, i) => !i || b.top >= boxes[i - 1].bottom - 1)) continue;
      const compare = (side, list) => {
        const known = list.filter(x => isFinite(x.at)); if (known.length < 3) return;
        const usual = [...known].sort((a, b) => a.at - b.at)[Math.floor(known.length / 2)].at, same = known.filter(x => Math.abs(x.at - usual) < 1);
        if (same.length < 2 || same.length <= known.length / 2) return;
        for (const x of known) { const by = Math.abs(x.at - usual); if (by >= 1 && by <= FAR)
          out.push(`${side} ${round(x.at)}: ${name(x.e)}, but ${round(usual)} for ${same.length} others above and below it, such as ${name(same[0].e)}`); }
      };
      const middle = e => /center|right|end/.test(getComputedStyle(e).textAlign) || (/flex|grid/.test(getComputedStyle(parent).display) && /center/.test(getComputedStyle(parent).alignItems));
      compare("left", kids.filter(e => !middle(e)).map(e => ({ e, at: inkLeft(e) + scrollX })));
      compare("right", kids.filter(e => drawn(e) && !middle(e)).map(e => ({ e, at: e.getBoundingClientRect().right + scrollX })));
    }
    return out;
  };

  const rows = parents => {
    const gaps = [], sizes = [], lines = [];
    for (const parent of parents) {
      const kids = [...parent.children].filter(e => seen(e) && !/^(absolute|fixed)$/.test(getComputedStyle(e).position))
        .map(e => ({ e, r: e.getBoundingClientRect() }));
      if (kids.length < 2 || kids.every(k => getComputedStyle(k.e).display === "inline")) continue;   // words in a sentence
      const byLeft = [...kids].sort((a, b) => a.r.left - b.r.left), byTop = [...kids].sort((a, b) => a.r.top - b.r.top);   // the order on the screen: right to left, row-reverse
      const across = byLeft.every((k, i) => !i || k.r.left >= byLeft[i - 1].r.right - 1);
      const down = byTop.every((k, i) => !i || k.r.top >= byTop[i - 1].r.bottom - 1);
      if (kids.length > 2 && across !== down) {
        const line = across ? byLeft : byTop;
        const list = line.slice(1).map((k, i) => round(across ? k.r.left - line[i].r.right : k.r.top - line[i].r.bottom));
        const usual = [...list].sort((a, b) => list.filter(x => x === b).length - list.filter(x => x === a).length)[0];
        list.forEach((gap, i) => { if (usual > 0.5 && Math.abs(gap - usual) >= 0.5 && Math.abs(gap - usual) <= 8 && list.filter(x => Math.abs(x - usual) < 0.5).length > list.length / 2)
          gaps.push(`${gap} between ${name(line[i].e)} and ${name(line[i + 1].e)}, but ${usual} elsewhere in ${name(parent)}`); });
      }
      if (across && !down) {
        const middle = kids.map(k => round((k.r.top + k.r.bottom) / 2));
        const usual = [...middle].sort((a, b) => a - b)[Math.floor(middle.length / 2)];
        const tops = new Set(kids.map(k => Math.round(k.r.top * 2))), ends = new Set(kids.map(k => Math.round(k.r.bottom * 2)));
        if (tops.size > 1 && ends.size > 1) middle.forEach((m, i) => { if (Math.abs(m - usual) >= 0.75 && Math.abs(m - usual) <= NEAR)
          lines.push(`${name(kids[i].e)} is ${round(Math.abs(m - usual))} ${m > usual ? "lower" : "higher"} than its row`); });
      }
      const alike = new Map();
      for (const k of kids) { const key = k.e.tagName + k.e.className; alike.set(key, [...(alike.get(key) || []), k]); }
      for (const same of alike.values()) for (const side of across ? ["height"] : ["width", "height"]) {
        const list = same.map(k => round(k.r[side])), usual = [...list].sort((a, b) => a - b)[Math.floor(list.length / 2)];
        same.forEach((k, i) => { if (same.length > 2 && drawn(k.e) && Math.abs(list[i] - usual) >= 0.5 && Math.abs(list[i] - usual) <= NEAR)
          sizes.push(`${side} ${list[i]}: ${name(k.e)}, but ${usual} for its neighbours`); });
      }
    }
    return { gaps, sizes, lines };
  };

  // Repeated things, such as cards or list rows: the same part should sit in the same place in each of them.
  const twins = parents => {
    const out = [], firstText = e => {
      const node = [...e.childNodes].find(n => n.nodeType === 3 && n.data.trim()); if (!node) return null;
      const range = document.createRange(); range.selectNodeContents(node); return range.getBoundingClientRect();
    };
    const compare = (group, say) => {
      if (group.length < 3) return null;
      const usual = [...group].sort((a, b) => a - b)[Math.floor(group.length / 2)];
      if (group.filter(v => Math.abs(v - usual) < 0.5).length <= group.length / 2) return null;
      const off = group.map(v => Math.abs(v - usual) >= 0.5 && Math.abs(v - usual) <= 8 ? round(v - usual) : 0);
      off.forEach((by, i) => by && say(i, by, round(usual))); return off;
    };
    let odd = new Map();
    const say = (item, line) => odd.set(item, [...(odd.get(item) || []), line]);
    const walk = (items, nodes, shift, taller) => {
      const kids = nodes.map(n => [...n.children].filter(seen)), count = Math.min(...kids.map(k => k.length));
      if (kids.some(k => k.length !== count)) return;
      if (/^(svg|TR)$/i.test(nodes[0].tagName)) return;
      let known = shift;
      for (let i = 0; i < count; i++) {
        const same = kids.map(k => k[i]); if (same.some(e => e.tagName !== same[0].tagName)) return;
        const boxes = same.map(e => e.getBoundingClientRect()), home = items.map(e => e.getBoundingClientRect());
        const top = compare(boxes.map((b, k) => b.top - home[k].top), () => 0);
        if (top) { top.forEach((by, k) => { if (by && Math.abs(by - known[k]) >= 0.5) say(items[k], `${name(same[k])} starts ${Math.abs(by)} ${by > 0 ? "lower" : "higher"} than in the others`); }); known = top; }
        const high = compare(boxes.map(b => b.height), () => 0);
        if (high) high.forEach((by, k) => { if (by && Math.abs(by - taller[k]) >= 0.75) say(items[k], `${name(same[k])} is ${round(boxes[k].height)} high, ${round(boxes[k].height - by)} in the others`); });
        walk(items, same, known, high || taller);
      }
    };
    for (const parent of parents) {
      const alike = new Map();
      for (const e of parent.children) if (seen(e)) alike.set(e.tagName + (e.classList[0] || ""), [...(alike.get(e.tagName + (e.classList[0] || "")) || []), e]);
      for (const items of alike.values()) {
        if (items.length < 3) continue;
        const text = items.map(firstText);
        if (text.every(Boolean) && items.every(e => e.children.length)) compare(text.map((b, i) => b.left - items[i].getBoundingClientRect().left),
          (i, by, usual) => out.push(`the text in ${name(items[i])} starts ${round(usual + by)} from its left, ${usual} in the others`));
        odd = new Map();
        walk(items, items, items.map(() => 0), items.map(() => 0));
        for (const lines of odd.values()) if (lines.length < 4) out.push(...lines);   // more than that is another kind, such as the title row of a table
      }
    }
    return out;
  };

  // The same kind of thing anywhere on the page: buttons and fields are as high as each other, boxes have the same space inside.
  const kinds = things => {
    const out = [], sort = new Map();
    for (const e of things) if (drawn(e) && (e.classList[0] || /^(BUTTON|INPUT|SELECT)$/.test(e.tagName)) && !e.closest("svg")) {
      const key = e.tagName + "." + (e.classList[0] || e.type || ""); sort.set(key, [...(sort.get(key) || []), e]); }
    const odd = (group, value, say, also) => {
      const list = group.map(value), usual = [...list].sort((a, b) => list.filter(x => x === b).length - list.filter(x => x === a).length)[0];
      const same = list.filter(x => x === usual).length, off = list.map(x => round(Math.abs(x - usual))), few = list.length === 2 || same > list.length / 2;
      if (few) list.forEach((x, i) => { if (usual && off[i] >= 0.5 && off[i] <= NEAR && !(also && also(group[i]))) out.push(say(group[i], x, usual, group[list.indexOf(usual)])); });
    };
    for (const group of sort.values()) {
      if (group.length < 2) continue;
      if (/^(BUTTON|INPUT|SELECT)$/.test(group[0].tagName)) odd(group, e => round(e.getBoundingClientRect().height), (e, x, usual, like) => `${name(e)} is ${x} high, ${usual} in others such as ${name(like)}`);
      const inner = (e, side) => round(parseFloat(getComputedStyle(e)[`padding${side}`]));
      for (const [side, other] of [["Left", "Right"], ["Right", "Left"], ["Top", "Bottom"], ["Bottom", "Top"]]) odd(group, e => inner(e, side),
        (e, x, usual, like) => `${name(e)} has ${x} inside at the ${side.toLowerCase()}, ${usual} in others such as ${name(like)}`,
        e => inner(e, side) === inner(e, other));   // less on both sides is a smaller size, less on one side is a slip
    }
    return out;
  };

  const centred = things => things.flatMap(e => {
    const s = getComputedStyle(e), outer = e.getBoundingClientRect(), flex = /flex|grid/.test(s.display);
    if (!/^(BUTTON|A)$/.test(e.tagName) && e.getAttribute("role") !== "button") return [];
    if (!drawn(e) || outer.height > 72 || !(flex ? /center/.test(s.justifyContent) : s.textAlign === "center")) return [];
    const inner = textBox(e);
    if (!inner.width || inner.width > outer.width) return [];
    const x = round((inner.left + inner.right - outer.left - outer.right) / 2), y = round((inner.top + inner.bottom - outer.top - outer.bottom) / 2);
    const off = [Math.abs(x) >= 1.5 && Math.abs(x) <= 6 && `${Math.abs(x)} to the ${x > 0 ? "right" : "left"}`,
      Math.abs(y) >= 1.5 && Math.abs(y) <= 6 && `${Math.abs(y)} too ${y > 0 ? "low" : "high"}`].filter(Boolean);
    return off.length ? [`${name(e)}: what is inside sits ${off.join(" and ")}`] : [];
  });

  const corners = things => things.flatMap(e => {
    const s = getComputedStyle(e), inner = parseFloat(s.borderTopLeftRadius), r = e.getBoundingClientRect();
    if (!inner || !drawn(e)) return [];
    const outer = e.parentElement?.closest("*"); if (!outer || !drawn(outer)) return [];
    const round0 = parseFloat(getComputedStyle(outer).borderTopLeftRadius), o = outer.getBoundingClientRect();
    const gap = Math.max(r.left - o.left, r.top - o.top), even = Math.abs((r.left - o.left) - (r.top - o.top)) < 1;
    if (!round0 || !even || gap > round0 || inner >= r.height / 2) return [];
    const fit = Math.max(0, round(round0 - gap));
    return Math.abs(inner - fit) > 1 ? [`${name(e)}: ${inner} inside ${round0} with ${round(gap)} between them, ${fit} would run parallel`] : [];
  });

  // The last link or button of cards that stand side by side and are equally high.
  const feet = parents => parents.flatMap(p => {
    const cards = [...p.children].filter(seen), box = e => e.getBoundingClientRect(); if (cards.length < 2) return [];
    if (cards.some(c => Math.abs(box(c).top - box(cards[0]).top) > 1 || Math.abs(box(c).height - box(cards[0]).height) > 1 || c.tagName !== cards[0].tagName)) return [];
    const last = cards.map(c => [...c.children].filter(seen).pop());
    if (last.some(e => !e || !e.matches("a, button") || e.tagName !== last[0].tagName || e.className !== last[0].className)) return [];
    const ends = last.map(e => box(e).bottom), by = round(Math.max(...ends) - Math.min(...ends));
    return by < 1 ? [] : [`${name(last[ends.indexOf(Math.min(...ends))])} ends ${by} higher than in the card beside it`];
  });

  // Small pictures beside words in one button, link or label.
  const level = things => things.flatMap(e => {
    const icon = [...e.children].find(k => /^(svg|IMG)$/i.test(k.tagName) && seen(k)); if (!icon) return [];
    const node = [...e.childNodes].find(n => n.nodeType === 3 && n.data.trim()); if (!node) return [];
    const range = document.createRange(); range.selectNodeContents(node);
    const a = icon.getBoundingClientRect(), b = range.getBoundingClientRect(), by = round((a.top + a.bottom - b.top - b.bottom) / 2);
    if (a.height > 32 || a.bottom <= b.top || b.bottom <= a.top || range.getClientRects().length > 1 || Math.abs(by) < 1.5) return [];
    return [`${name(e)}: the icon sits ${Math.abs(by)} ${by > 0 ? "lower" : "higher"} than the words`];
  });

  // A radius of 50% makes a circle only as long as the box is square.
  const ovals = things => things.flatMap(e => {
    const s = getComputedStyle(e), r = e.getBoundingClientRect();
    if (!/%/.test(s.borderTopLeftRadius) || parseFloat(s.borderTopLeftRadius) < 50 || !drawn(e) || Math.abs(r.width - r.height) < 0.75 || Math.max(r.width, r.height) > 80) return [];
    return [`${name(e)}: ${round(r.width)} by ${round(r.height)}, an oval instead of a circle`];
  });

  let brush;
  const colour = text => {       // red, green, blue, and how solid if not fully
    if (/^rgb/.test(text)) return (text.match(/[\d.]+/g) || []).map(Number);
    brush ||= document.createElement("canvas").getContext("2d", { willReadFrequently: true });     // oklch() and the like: let the browser paint it
    brush.clearRect(0, 0, 1, 1); brush.fillStyle = text; brush.fillRect(0, 0, 1, 1);
    const [r, g, b, a] = brush.getImageData(0, 0, 1, 1).data; return a < 255 ? [r, g, b, round(a / 255)] : [r, g, b];
  };
  // Words that hardly stand out from what is behind them.
  const over = (top, under) => { const [r, g, b, a = 1] = colour(top); return [r, g, b].map((v, i) => v * a + under[i] * (1 - a)); };
  const canvas = () => {         // what the browser paints itself: white, or nearly black with color-scheme: dark
    const e = document.createElement("i"); e.style.cssText = "display:none;background-color:Canvas"; document.documentElement.append(e);
    const found = colour(getComputedStyle(e).backgroundColor); e.remove(); return found.length > 2 ? found.slice(0, 3) : [255, 255, 255];
  };
  const shades = (e, text) => {  // the ground behind an element and a text on it, as they reach the screen: opacity fades a box with all it holds
    const boxes = [], above = x => x.parentElement || x.getRootNode().host;
    const solid = x => { for (; x; x = above(x)) if (+getComputedStyle(x).opacity < 1) return false; return true; };
    for (let x = e; x; x = above(x)) {
      const s = getComputedStyle(x); if (s.backgroundImage !== "none" || s.backdropFilter !== "none") return null;
      boxes.push(s); if (!clear(s.backgroundColor) && !(colour(s.backgroundColor)[3] < 1) && solid(x)) break;
    }
    const paint = under => {
      const s = boxes.pop(), here = clear(s.backgroundColor) ? under : over(s.backgroundColor, under);
      const both = boxes.length ? paint(here) : [here, over(text, here)];
      return both.map(c => c.map((v, i) => v * s.opacity + under[i] * (1 - s.opacity)));
    };
    return paint(canvas());
  };
  const ground = e => shades(e, "rgb(0, 0, 0)")?.[0];
  const bright = rgb => { const [r, g, b] = rgb.map(v => (v /= 255) <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4); return 0.2126 * r + 0.7152 * g + 0.0722 * b; };
  const faint = things => things.flatMap(e => {
    const field = /^(INPUT|TEXTAREA)$/.test(e.tagName); if (!hasText(e) && !field) return [];
    if (e.closest(":disabled, [aria-disabled=true]") || !ground(e)) return [];
    const test = (text, what) => { const [a, b] = shades(e, text).map(bright), by = (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05);
      return by < 3 ? [`${name(e)}${what}: contrast ${round(by)}, below 3`] : []; };
    return [...test(getComputedStyle(e).color, field ? ", what is typed" : ""), ...(field && e.placeholder ? test(getComputedStyle(e, "::placeholder").color, ", the hint") : [])];
  });

  const values = things => {
    const counts = { "text size": new Map(), "corner": new Map(), "colour": new Map() };
    const add = (kind, value, e) => { const m = counts[kind]; if (!m.has(value)) m.set(value, []); if (!m.get(value).includes(e)) m.get(value).push(e); };
    for (const e of things) {
      const s = getComputedStyle(e);
      if (hasText(e)) { add("text size", round(parseFloat(s.fontSize)), e); add("colour", s.color, e); }
      if (drawn(e)) {
        const outer = e.parentElement, inner = parseFloat(s.borderTopLeftRadius), gap = outer ? e.getBoundingClientRect().left - outer.getBoundingClientRect().left : 0;
        const parallel = gap > 0 && drawn(outer) && Math.abs(parseFloat(getComputedStyle(outer).borderTopLeftRadius) - gap - inner) < 0.5;
        if (inner && !parallel) add("corner", round(parseFloat(s.borderTopLeftRadius)), e);
        if (!clear(s.backgroundColor)) add("colour", s.backgroundColor, e);
        if (parseFloat(s.borderTopWidth) && !clear(s.borderTopColor)) add("colour", s.borderTopColor, e);
      }
    }
    const near = [], used = [];
    // 12, 13 and 14 used often are a scale; one 13 among many 14s, or 12 beside 12.8, is a slip.
    const slip = (a, b, by, most) => by <= most && (by < most / 2 || (Math.min(a.length, b.length) <= 2 && Math.max(a.length, b.length) >= 3));
    for (const kind of ["text size", "corner"]) {
      const list = [...counts[kind]].sort((a, b) => a[0] - b[0]);
      if (list.length) used.push(`${kind}: ${list.map(([v, l]) => `${v} (${l.length})`).join(", ")}`);
      for (let i = 1; i < list.length; i++) if (slip(list[i - 1][1], list[i][1], list[i][0] - list[i - 1][0], 1))
        near.push(`${kind} ${list[i - 1][0]} (${list[i - 1][1].length}, ${name(list[i - 1][1][0])}) and ${list[i][0]} (${list[i][1].length}, ${name(list[i][1][0])})`);
    }
    const list = [...counts.colour];
    used.push(`colours: ${list.length}`);
    list.forEach(([a, x], i) => list.slice(i + 1).forEach(([b, y]) => {
      const [p, q] = [colour(a), colour(b)];
      const by = Math.max(...[0, 1, 2].map(k => Math.abs(p[k] - q[k])));     // 0: one colour, written in two ways
      if (p.length === q.length && p.length > 2 && (p[3] ?? 1) === (q[3] ?? 1) && by && slip(x, y, by, 6))
        near.push(`colour ${a} (${x.length}, ${name(x[0])}) and ${b} (${y.length}, ${name(y[0])})`);
    }));
    return { near, used };
  };

  const inLine = e => hasText(e) || [...e.children].some(c => getComputedStyle(c).display === "inline" && inLine(c));
  const cut = things => {
    const out = [], wide = document.documentElement;
    if (wide.scrollWidth > innerWidth) out.push(`the page is ${wide.scrollWidth - innerWidth} wider than the window`);
    for (const e of things) {
      const s = getComputedStyle(e), decided = s.textOverflow === "ellipsis" || (s.webkitLineClamp && s.webkitLineClamp !== "none");
      if (!inLine(e) || decided || /^(INPUT|TEXTAREA|SELECT)$/.test(e.tagName)) continue;
      if (/hidden|clip/.test(s.overflowX) && e.scrollWidth > e.clientWidth + 1) out.push(`${name(e)}: ${e.scrollWidth - e.clientWidth} cut off at the side`);
      if (/hidden|clip/.test(s.overflowY) && e.scrollHeight > e.clientHeight + 3) out.push(`${name(e)}: ${e.scrollHeight - e.clientHeight} cut off below`);
    }
    return out;
  };

  const inFile = e => {          // with srcset, naturalWidth is not what the file holds, but the size it is meant for
    const sets = [e, ...(e.closest("picture")?.querySelectorAll("source") || [])].map(s => s.srcset).join(", ");
    for (const [, address, number, kind] of sets.matchAll(/(\S+)\s+([\d.]+)([wx])/g))
      if (URL.canParse?.(address, document.baseURI) && new URL(address, document.baseURI).href === e.currentSrc) return kind === "w" ? +number : e.naturalWidth * number;
    return e.naturalWidth;
  };
  const images = things => things.filter(e => e.tagName === "IMG").flatMap(e => {
    if (!e.complete) return [];
    if (!e.naturalWidth) return [`${name(e)} ${e.currentSrc.split("/").pop().slice(0, 40)}: did not load`];
    const r = e.getBoundingClientRect(), s = getComputedStyle(e), fit = s.objectFit, out = [];
    const room = (side, a, b) => r[side] - [`padding${a}`, `padding${b}`, `border${a}Width`, `border${b}Width`].reduce((sum, k) => sum + parseFloat(s[k]), 0);
    const wide = room("width", "Left", "Right"), high = room("height", "Top", "Bottom");      // where the picture is drawn
    const bend = (wide / high) / (e.naturalWidth / e.naturalHeight);
    const vector = /\.svg|image\/svg/.test(e.currentSrc);
    if (vector && Math.abs(bend - 1) > 0.01) out.push(`${name(e)}: its box is ${round(r.width)} by ${round(r.height)}, the picture ${e.naturalWidth} by ${e.naturalHeight}: drawn smaller or squeezed`);
    else if (fit === "fill" && Math.abs(bend - 1) > 0.01) out.push(`${name(e)}: ${bend > 1 ? "stretched wide" : "stretched tall"} by ${Math.round(Math.max(bend, 1 / bend) * 100 - 100)}%`);
    const x = wide / e.naturalWidth, y = high / e.naturalHeight;
    const times = { contain: Math.min(x, y), cover: Math.max(x, y), none: 1, "scale-down": Math.min(1, x, y) }[fit] ?? x;
    const has = inFile(e), needs = e.naturalWidth * times * devicePixelRatio;
    if (!vector && needs > has * 1.05) out.push(`${name(e)}: ${has} px wide, shown on ${Math.round(needs)}, looks soft`);
    return out;
  });

  const blurred = things => {
    const icons = things.filter(e => /^(svg|IMG|CANVAS)$/i.test(e.tagName) && e.getBoundingClientRect().width <= 64);
    const off = icons.filter(e => { const r = e.getBoundingClientRect();
      return [r.left + scrollX, r.top + scrollY].some(v => { const p = v * devicePixelRatio; return Math.abs(p - Math.round(p)) > 0.1; }); });
    return off.length ? [`${off.length} of ${icons.length} small pictures and icons, such as ${name(off[0])}: enlarge one with --pixels`] : [];
  };

  const words = () => {
    const own = e => [...e.childNodes].filter(n => n.nodeType === 3).map(n => n.data).join("");
    const text = [document.body, ...all()].filter(e => !e.closest("pre, code, kbd, samp")).map(own).join("\n"), out = [];     // code is typed as code is
    const both = (a, b, what) => { if (a.test(text) && b.test(text)) out.push(what); };
    both(/\.\.\./, /…/, "three dots and the … sign are both used");
    both(/\w'\w/, /\w’\w/, "straight and curly apostrophes are both used");
    both(/"/, /[“”]/, "straight and curly quotation marks are both used");
    for (const e of all()) if (hasText(e) && !e.closest("pre, code, kbd, samp") && /\S[  ]{2,}\S/.test([...e.childNodes].filter(n => n.nodeType === 3).map(n => n.data).join("")) && /pre/.test(getComputedStyle(e).whiteSpace)) out.push(`${name(e)}: two spaces in a row`);
    return out;
  };

  const report = () => {
    const things = all(), parents = [document.body, ...things].filter(e => !e.closest("svg"));
    const { gaps, sizes, lines } = rows(parents), { near, used } = values(things);
    const out = [
      ...section("Edges that almost line up", edges(parents)),
      ...section("Uneven gaps", gaps), ...section("Different from its twins", twins(parents)), ...section("Out of line in a row", [...lines, ...feet(parents)]), ...section("Almost the same size", sizes),
      ...section("Different from its kind", kinds(things)), ...section("Not in the middle", [...centred(things), ...level(things)]), ...section("Not round", ovals(things)), ...section("Hard to read, if no picture lies behind", faint(things)), ...section("Corners inside corners", corners(things)),
      ...section("Almost the same value", near), ...section("Cut off", cut(things)), ...section("Pictures", images(things)),
      ...section("Between two pixels, may look blurred", blurred(things)), ...section("Words", words())];
    const frames = things.filter(e => e.tagName === "IFRAME").length;
    const plain = window.lookMissing || [];      // look.py notes them while the page loads
    if (plain.length) out.unshift(`The look is not complete, ${plain.join(", ")} did not load. Everything below may be wrong. Serve the folder on this computer and give that address.`);
    if (frames) out.push(`Not measured: what is inside ${frames} frame${frames > 1 ? "s" : ""}. Open its address on its own.`);
    return [`${things.length} things at ${innerWidth} x ${innerHeight}, screen scale ${devicePixelRatio}. In use: ${used.join("; ")}.`,
      ...(out.length ? out : ["Nothing almost matches."])].join("\n");
  };

  // Everything keeps the name it had when it was first seen, also when its class changes. The last number says whether it can be seen by itself.
  const places = () => {
    const { names, owners } = window.lookNames ||= { names: new WeakMap(), owners: new Map() }, out = {};
    for (const e of all()) {
      if (!names.has(e)) {
        const first = name(e).replace(/ ".*"$/, ""); let key = first, n = 2;
        while (owners.get(key)?.deref()?.isConnected) key = `${first} (${n++})`;
        names.set(e, key); owners.set(key, new WeakRef(e));
      }
      const r = e.getBoundingClientRect();
      out[names.get(e)] = [...[r.left + scrollX, r.top + scrollY, r.width, r.height].map(round), drawn(e) || hasText(e) ? 1 : 0];
    }
    return out;
  };
  // For the tour of look.py: what the narrow page breaks, and what each control does when it is reached.
  const narrow = () => { const things = all(); return [...section("Cut off", cut(things)), ...section("Not round", ovals(things)), ...section("Hard to read, if no picture lies behind", faint(things))]; };
  const LOOKS = ["outlineStyle", "outlineWidth", "outlineColor", "boxShadow", "borderTopColor", "borderBottomColor", "borderTopWidth", "borderBottomWidth", "backgroundColor", "backgroundImage", "color", "textDecorationLine", "filter", "transform", "opacity"];
  const looks = e => [[e, null], [e, "::before"], [e, "::after"], [e.parentElement, null], [e.parentElement?.parentElement, null]].map(([x, part]) => {
    if (!x) return ""; const s = getComputedStyle(x, part); return LOOKS.map(k => k.startsWith("outline") && (s.outlineStyle === "none" || !parseFloat(s.outlineWidth)) ? "" : s[k]).join(); }).join("|");
  let found = [];
  const controls = apart => {   // one of each kind: twins in a list look alike, but two buttons with other words do other things
    const kinds = new Map();
    for (const e of all()) if (e.matches("a[href], button, input:not([type=hidden]), select, textarea, summary, [tabindex='0'], [role=button]") && !e.disabled) {
      const key = e.tagName + e.className + (e.id || (e.className && !apart ? "" : name(e))); if (!kinds.has(key)) kinds.set(key, e); }
    found = [...kinds.values()];
    return found.map(name);
  };
  const press = () => controls(true).filter((_, i) => !found[i].matches("a[href]:not([href^='#'], [role=button]), select, textarea, input:not([type=button], [type=submit], [type=reset], [type=checkbox], [type=radio], [type=image])"));
  const focus = async i => { const e = found[i], before = (document.activeElement?.blur?.(), looks(e)); e.focus({ focusVisible: true, preventScroll: true });
    if (document.activeElement !== e && !e.getRootNode().activeElement) return true;
    await new Promise(done => setTimeout(done, 250)); const after = looks(e); e.blur(); await new Promise(done => setTimeout(done, 60)); return after !== before; };
  const spot = i => { const e = found[i]; e.scrollIntoView({ block: "center", behavior: "instant" }); const r = e.getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; };
  const rounded = () => {       // the first and the last thing in a rounded box
    found = all().filter(e => parseFloat(getComputedStyle(e).borderBottomLeftRadius) >= 6 && drawn(e) && getComputedStyle(e).overflowY === "visible" && e.children.length > 1)
      .map(e => [...e.children].filter(seen).pop()).filter(k => k && k.getBoundingClientRect().height < 120).slice(0, 8);
    return found.map(name);
  };
  const pokes = i => { const e = found[i], box = e.parentElement, r = e.getBoundingClientRect(), o = box.getBoundingClientRect(), s = getComputedStyle(e), corner = parseFloat(getComputedStyle(box).borderBottomLeftRadius);
    return !clear(s.backgroundColor) && s.backgroundColor !== getComputedStyle(box).backgroundColor && r.left - o.left < 3 && o.bottom - r.bottom < 3 && parseFloat(s.borderBottomLeftRadius) < corner - 4; };
  const theme = () => { const under = ground(document.body); return under ? bright(under) < 0.2 : null; };
  const own = () => all().filter(e => e.tagName === "IMG" && e.getBoundingClientRect().height <= 120 && e.getBoundingClientRect().width <= 400).slice(0, 12).map(e => {
    const r = e.getBoundingClientRect(); return [name(e), [r.left + scrollX - 2, r.top + scrollY - 2, r.width + 4, r.height + 4]]; });   // with a little of what lies around it

  return { report, places, narrow, controls, press, focus, spot, rounded, pokes, theme, own };
})();
