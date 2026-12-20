// Runs inside the page. Returns every meaningful visible element, in page coordinates.
// Plain JavaScript on purpose: the future JS binding injects this same file.
([ignoreSelectors, withCover]) => {
  const round = (n) => Math.round(n * 10) / 10;
  const clean = (s) => (s || "").replace(/\s+/g, " ").trim();
  const CONTROL = "button,a[href],input,select,textarea,summary,[role=button],[role=link],[role=tab],[role=checkbox],[role=switch],[role=radio],[role=menuitem]";
  const IMAGE = "img,svg,canvas,video,iframe";
  const viewW = document.documentElement.clientWidth;
  const viewH = window.innerHeight;
  const scroll0 = [window.scrollX, window.scrollY];
  window.scrollTo({ left: 0, top: 0, behavior: "instant" });

  // Same policy as Playwright screenshots: end finite animations, reset infinite ones.
  const restart = [];
  for (const a of document.getAnimations()) {
    try { a.finish(); } catch { a.cancel(); restart.push(a); }
  }

  // The canvas turns any CSS color syntax (oklch, color-mix...) into RGBA bytes.
  const ctx = new OffscreenCanvas(1, 1).getContext("2d", { willReadFrequently: true });
  const colors = new Map();
  const rgba = (css) => {
    if (!colors.has(css)) {
      ctx.clearRect(0, 0, 1, 1);
      ctx.fillStyle = "#000";
      ctx.fillStyle = css;
      ctx.fillRect(0, 0, 1, 1);
      colors.set(css, [...ctx.getImageData(0, 0, 1, 1).data]);
    }
    return colors.get(css);
  };
  // Build tools put hashes in file names: they must not count as an image change.
  const asset = (url) => {
    if (!url) return "";
    if (url.startsWith("data:")) return "data:" + url.length;
    const name = url.split(/[?#]/)[0].split("/").pop();
    return name.replace(/[.\-_](?=[0-9a-zA-Z]*\d)[0-9a-zA-Z]{8,}(?=\.)/g, "");
  };

  const up = (el) => el.assignedSlot || el.parentElement || (el.getRootNode().host ?? null);
  const within = (node, ancestor) => {
    for (let n = node; n; n = up(n)) if (n === ancestor) return true;
    return false;
  };
  const intersect = (a, b) => [Math.max(a[0], b[0]), Math.max(a[1], b[1]), Math.min(a[2], b[2]), Math.min(a[3], b[3])];
  const empty = (r) => r[2] - r[0] < 0.5 || r[3] - r[1] < 0.5;
  const box = (r) => [r.left, r.top, r.right, r.bottom];
  const styleCache = new Map();
  const css = (el) => {
    if (!styleCache.has(el)) styleCache.set(el, getComputedStyle(el));
    return styleCache.get(el);
  };

  // `cut` = pixels lost to overflow:hidden or to the screen edge, as [left, top, right, bottom].
  // Content hidden by a scrollable area is normal, so it only shrinks `visible`.
  const clip = (el, rect, isText) => {
    let visible = rect, kept = rect, inScroller = false, pin = null;
    let position = isText ? "static" : css(el).position;
    if (position === "fixed" || position === "sticky") pin = el;
    for (let a = isText ? el : up(el); a && a !== document.body && a !== document.documentElement; a = up(a)) {
      const s = css(a);
      if (position === "fixed") break;
      const positioned = s.position !== "static" || s.transform !== "none";
      if (!pin && (s.position === "fixed" || s.position === "sticky")) pin = a;
      if (position === "absolute" && !positioned) continue;
      position = s.position;
      if (s.display === "inline" || (s.overflowX === "visible" && s.overflowY === "visible")) continue;
      const r = a.getBoundingClientRect();
      const x = r.left + a.clientLeft, y = r.top + a.clientTop;
      const pad = [x, y, x + a.clientWidth, y + a.clientHeight];
      if (s.overflowX === "visible") { pad[0] = -1e6; pad[2] = 1e6; }
      if (s.overflowY === "visible") { pad[1] = -1e6; pad[3] = 1e6; }
      visible = intersect(visible, pad);
      if (/auto|scroll/.test(s.overflowX + s.overflowY)) inScroller = true;
      else if (!inScroller) kept = intersect(kept, pad);
    }
    const isFixed = pin && css(pin).position === "fixed";
    const screen = [0, isFixed ? 0 : -window.scrollY, viewW, isFixed ? viewH : 1e6];
    visible = intersect(visible, screen);
    if (!inScroller) kept = intersect(kept, screen);
    const cut = empty(kept) ? null : [kept[0] - rect[0], kept[1] - rect[1], rect[2] - kept[2], rect[3] - kept[3]].map(round);
    return { visible: empty(visible) ? null : visible, cut, pin };
  };

  const ownText = (el) => {
    const nodes = [...el.childNodes].filter((n) => n.nodeType === 3 && n.data.trim());
    if (!nodes.length) return null;
    const r = [1e9, 1e9, -1e9, -1e9], lines = [];
    for (const n of nodes) {
      const range = document.createRange();
      range.selectNodeContents(n);
      for (const q of range.getClientRects()) {
        if (!q.width) continue;
        lines.push(box(q));
        r[0] = Math.min(r[0], q.left); r[1] = Math.min(r[1], q.top);
        r[2] = Math.max(r[2], q.right); r[3] = Math.max(r[3], q.bottom);
      }
    }
    return r[2] > r[0] ? { text: clean(nodes.map((n) => n.data).join(" ")), rect: r, lines } : null;
  };
  // Icon fonts draw a character in a pseudo-element.
  const pseudo = (el) => ["::before", "::after"].map((p) => getComputedStyle(el, p).content)
    .filter((c) => c !== "none" && c !== "normal" && c !== '""').join("");

  const items = [], nodes = [];
  const ignored = new Set(ignoreSelectors.flatMap((s) => [...document.querySelectorAll(s)]));
  const masks = [...ignored].map((el) => box(el.getBoundingClientRect()).map(round));

  const visit = (el, parent, path, alpha) => {
    if (ignored.has(el) || /^(SCRIPT|STYLE|NOSCRIPT|TEMPLATE|HEAD)$/.test(el.tagName)) return;
    const s = css(el);
    if (s.display === "none") return;
    alpha *= parseFloat(s.opacity);
    if (alpha < 0.01) return;

    const tag = el.tagName.toLowerCase();
    const rect = box(el.getBoundingClientRect());
    const isImage = el.matches(IMAGE);
    const text = isImage ? null : ownText(el);
    const isControl = el.matches(CONTROL);
    const border = ["Top", "Right", "Bottom", "Left"].map((d) => s[`border${d}Style`] === "none" ? 0 : parseFloat(s[`border${d}Width`]));
    const bg = rgba(s.backgroundColor);
    const bgImage = s.backgroundImage;
    const bare = !el.firstElementChild && !text;

    let kind = null;
    if (isImage || (bare && !isControl && (bgImage.includes("url(") || pseudo(el)))) kind = "image";
    else if (isControl) kind = "control";
    else if (text) kind = "text";
    else if (bg[3] > 0 || border.some(Boolean) || s.boxShadow !== "none" || bgImage !== "none") kind = "box";

    const area = kind === "text" ? text.rect : rect;
    const size = (area[2] - area[0]) * (area[3] - area[1]);
    if (kind && s.visibility === "visible" && size > 4 && tag !== "body" && tag !== "html") {
      const c = clip(el, area, kind === "text");
      if (c.cut) {
        const item = {
          kind, tag, parent, path: path.join(">"),
          rect: area.map(round),
          visible: c.visible && c.visible.map(round),
          cut: c.cut,
          style: {
            color: rgba(s.color), bg, opacity: Math.round(alpha * 100) / 100,
            border, borderColor: border.map((w, i) => w ? rgba(s[`border${["Top", "Right", "Bottom", "Left"][i]}Color`]) : null),
            radius: s.borderRadius, shadow: s.boxShadow, clipPath: s.clipPath, filter: s.filter,
            bgImage: bgImage.replace(/url\("?(.*?)"?\)/g, (_, u) => `url(${asset(u)})`),
          },
        };
        const testid = el.getAttribute("data-testid") || el.getAttribute("data-test") || el.id;
        if (testid) item.testid = testid;
        const name = clean(el.getAttribute("aria-label") || el.getAttribute("alt") || (isControl ? el.innerText : "") || el.getAttribute("name") || el.getAttribute("placeholder"));
        if (name) item.name = name.slice(0, 80);
        if (text) {
          item.text = text.text;
          item.textCut = clip(el, text.rect, true).cut || [0, 0, text.rect[2] - text.rect[0], 0].map(round);
          Object.assign(item.style, {
            font: s.fontFamily, weight: s.fontWeight, italic: s.fontStyle, fontSize: parseFloat(s.fontSize),
            align: s.textAlign, transform: s.textTransform, decoration: s.textDecorationLine,
          });
        } else if (/^(input|textarea|select)$/.test(tag)) {
          item.text = el.type === "password" ? "" : tag === "select" ? clean(el.selectedOptions[0]?.text) : clean(el.value || el.placeholder);
          item.checked = !!el.checked;
        }
        if (kind === "image") {
          item.src = asset(tag === "img" ? el.currentSrc || el.src : tag === "svg" ? "" : bgImage.match(/url\("?(.*?)"?\)/)?.[1]) || pseudo(el);
          if (tag === "img") {
            item.broken = el.complete && !el.naturalWidth;
            if (el.naturalWidth && el.naturalHeight && s.objectFit === "fill")
              item.stretch = Math.round((rect[2] - rect[0]) / (rect[3] - rect[1]) / (el.naturalWidth / el.naturalHeight) * 1000) / 1000;
          }
          if (tag === "svg") {
            const paint = new Set();
            for (const shape of el.querySelectorAll("path,circle,rect,line,polyline,polygon,ellipse,text,use")) {
              const p = getComputedStyle(shape);
              for (const v of [p.fill, p.stroke]) if (v !== "none" && !v.startsWith("url")) paint.add(rgba(v).join());
            }
            // Geometry only: ids, classes and colors may change without changing the drawing.
            const shape = el.innerHTML.replace(/\s(id|class|style|fill|stroke|data-[\w-]+)="[^"]*"/g, "").replace(/\s+/g, " ");
            let h = 0;
            for (let k = 0; k < shape.length; k++) h = (h * 31 + shape.charCodeAt(k)) | 0;
            item.src = "svg:" + (h >>> 0).toString(16);
            item.paint = [...paint].sort().map((v) => v.split(",").map(Number));
          }
        }
        if ((s.display === "inline" && el.getClientRects().length > 1) || (kind === "text" && el.firstElementChild && text.lines.length > 1)) item.fragmented = true;
        if (c.pin) item.pin = css(c.pin).position;
        items.push(item);
        nodes.push({ el, pin: c.pin, lines: kind === "text" ? text.lines : item.fragmented ? [...el.getClientRects()].map(box) : null });
        parent = items.length - 1;
        path = [];
      }
    }
    if (isImage || tag === "select") return;
    const counts = {};
    for (const child of (el.shadowRoot || el).children) {
      const list = child.tagName === "SLOT" ? child.assignedElements() : [child];
      for (const c of list) {
        const t = c.tagName.toLowerCase();
        counts[t] = (counts[t] || 0) + 1;
        visit(c, parent, [...path, `${t}:${counts[t]}`], alpha);
      }
    }
  };
  visit(document.body, -1, [], 1);

  // Can the browser legitimately move this element to the next line after its previous sibling?
  const last = new Map();
  items.forEach((item, i) => {
    const prev = last.get(item.parent);
    last.set(item.parent, i);
    item.children = false;
    if (item.parent >= 0) items[item.parent].children = true;
    if (prev === undefined) return;
    let common = nodes[i].el;
    while (common && !within(nodes[prev].el, common)) common = up(common);
    let branch = nodes[i].el;
    while (up(branch) && up(branch) !== common) branch = up(branch);
    const s = css(common || document.body), b = css(branch);
    if (s.display.includes("flex")) item.wraps = s.flexWrap !== "nowrap";
    else item.wraps = s.display.includes("grid") || b.display.startsWith("inline") || b.float !== "none";
  });

  // Occlusion: ask the browser what is on top, at up to 25 points per element.
  // Multi-line text is sampled line by line: its bounding box also contains other elements.
  const GRID = [];
  for (const y of [0.1, 0.3, 0.5, 0.7, 0.9]) for (const x of [0.1, 0.3, 0.5, 0.7, 0.9]) GRID.push([x, y]);
  const FIRST = [0, 4, 12, 20, 24]; // corners and center; the rest only if one of them is covered
  const coveredBy = items.map(() => new Map());
  const pointsOf = (i) => {
    const { el, lines } = nodes[i];
    const areas = (lines || [items[i].rect]).map((r) => intersect(r, items[i].visible)).filter((r) => !empty(r));
    return GRID.map(([x, y], k) => {
      const [l, t, r, b] = areas.length > 1 ? areas[k % areas.length] : areas[0] || items[i].visible;
      return [i, l + (r - l) * x, t + (b - t) * y, el];
    });
  };
  const block = (el) => {
    while (el && css(el).display === "inline") el = up(el);
    return el;
  };
  const sample = (points) => {
    const bands = new Map();
    for (const p of points) {
      const band = Math.floor(p[2] / viewH);
      if (band < 0 || (band > 0 && nodes[p[0]].pin)) continue;
      if (!bands.has(band)) bands.set(band, []);
      bands.get(band).push(p);
    }
    for (const [band, list] of [...bands].sort((a, b) => a[0] - b[0])) {
      window.scrollTo({ left: 0, top: band * viewH, behavior: "instant" });
      const dy = window.scrollY;
      for (const [i, x, y, el] of list) {
        const hit = el.getRootNode().elementFromPoint(x, y - dy);
        if (!hit || within(hit, el) || within(el, hit)) continue;
        // Words of one paragraph share line boxes: touching its neighbor does not hide a word.
        if (css(hit).display === "inline" && block(hit) === block(el)) continue;
        let pinned = false;
        if (band > 0) for (let n = hit; n; n = up(n)) if (/fixed|sticky/.test(css(n).position)) { pinned = true; break; }
        if (!pinned) coveredBy[i].set(hit, (coveredBy[i].get(hit) || 0) + 1);
      }
    }
  };
  if (withCover) {
    items.forEach((item) => { item.cover = 0; });
    const all = items.map((item, i) => item.visible ? pointsOf(i) : []);
    sample(all.flatMap((points) => points.filter((_, k) => FIRST.includes(k))));
    sample(all.flatMap((points, i) => coveredBy[i].size ? points.filter((_, k) => !FIRST.includes(k)) : []));
  }
  coveredBy.forEach((hits, i) => {
    if (!hits.size) return;
    items[i].cover = [...hits.values()].reduce((a, b) => a + b) / 25;
    const top = [...hits].sort((a, b) => b[1] - a[1])[0][0];
    items[i].coveredBy = clean(top.getAttribute("data-testid") || top.id || top.innerText).slice(0, 40) || top.tagName.toLowerCase();
  });

  const page = [viewW, Math.max(document.documentElement.scrollHeight, viewH)];
  window.scrollTo({ left: scroll0[0], top: scroll0[1], behavior: "instant" });
  for (const a of restart) a.play();
  return { width: window.innerWidth, items, masks, page };
}
