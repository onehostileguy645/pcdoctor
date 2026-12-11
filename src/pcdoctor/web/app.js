"use strict";
// Панель pcdoctor: без библиотек. Данные — только с этого же сервера.
// Обновление раз в минуту и только когда вкладка видна: скрытая вкладка запросов не делает.

const REFRESH_MS = 60_000;
let T = {};
let lang = "ru";
let period = "24h";
let lastRefresh = 0;

// ---------- тексты ----------

function t(path, vars = {}) {
  let v = path.split(".").reduce((o, k) => (o == null ? o : o[k]), T);
  if (typeof v !== "string") return path;
  return v.replace(/\{(\w+)\}/g, (_, k) => (k in vars ? vars[k] : `{${k}}`));
}
function tl(path) {
  const v = path.split(".").reduce((o, k) => (o == null ? o : o[k]), T);
  return Array.isArray(v) ? v : [path, ""];
}
function plural(kind, n) {
  const form = new Intl.PluralRules(lang).select(n);
  const forms = T.plural[kind];
  return (forms[form] || forms.other).replace("{n}", n);
}
const num = (v, d = 0) =>
  v == null ? "—" : Number(v).toLocaleString(lang, { maximumFractionDigits: d, minimumFractionDigits: d });
const clock = (ts) => new Date(ts * 1000).toLocaleTimeString(lang, { hour: "2-digit", minute: "2-digit" });
const day = (ts) => new Date(ts * 1000).toLocaleDateString(lang, { day: "2-digit", month: "2-digit" });
const when = (ts) => `${day(ts)} ${clock(ts)}`;
function ago(seconds) {
  const m = Math.floor(seconds / 60);
  if (m < 1) return t("ago.now");
  if (m < 60) return t("ago.min", { n: m });
  if (m < 48 * 60) return t("ago.hour", { n: Math.floor(m / 60) });
  return t("ago.day", { days: plural("days", Math.floor(m / 1440)) });
}

// ---------- DOM ----------

function el(tag, attrs = {}, ...children) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k === "class") node.className = v;
    else if (k === "style") node.style.cssText = v;
    else node.setAttribute(k, v);
  }
  for (const c of children.flat()) {
    if (c == null || c === false) continue;
    node.append(c instanceof Node ? c : document.createTextNode(String(c)));
  }
  return node;
}
const badge = (level) => el("span", { class: `badge badge--${level}` }, t(`level.${level}`));

async function getJSON(url, options) {
  const r = await fetch(url, options);
  if (!r.ok) throw new Error(`${url}: ${r.status}`);
  return r.json();
}

// ---------- статус и карточки ----------

function renderStatus(s) {
  const box = document.getElementById("status");
  box.className = `status status--${s.status}`;
  const [title, text] = tl(`status.${s.status}`);
  box.querySelector(".status__title").textContent = title;
  box.querySelector(".status__text").textContent = text;
  box.querySelector(".status__checked").textContent =
    s.age != null ? t("checked", { ago: ago(s.age) }) : "";
  document.title = `${title} — pcdoctor`;
}

function card(level, title, hint, value, ...notes) {
  return el(
    "article",
    { class: `card card--${level}` },
    el("div", { class: "card__head" },
      el("div", {}, el("div", { class: "card__title" }, title), el("div", { class: "card__hint" }, hint)),
      badge(level)),
    el("div", { class: "card__value" }, value),
    notes.filter(Boolean).map((n) => el("p", { class: "card__note" }, n)),
  );
}

const CARDS = {
  cpu(c) {
    let temp = t("cards.cpu.no_temp");
    let note = c.temp == null ? t("cards.cpu.no_temp_note") : null;
    if (c.temp != null && c.temp_kind === "cpu") temp = t("cards.cpu.temp_cpu", { v: num(c.temp) });
    if (c.temp != null && c.temp_kind === "board") {
      temp = t("cards.cpu.temp_board", { v: num(c.temp) });
      note = t("cards.cpu.temp_board_note");
    }
    return card(c.level, t("cards.cpu.title"), t("cards.cpu.hint"),
      t("cards.cpu.load", { v: num(c.load) }), temp, c.throttled && t("cards.cpu.throttled"), note);
  },
  ram: (c) => card(c.level, t("cards.ram.title"), t("cards.ram.hint"),
    t("cards.ram.value", { v: num(c.percent) }), t("cards.ram.note", { y: num(c.yellow) })),
  disk: (c) => card(c.level, t("cards.disk.title", { mount: c.mount }),
    c.system ? `${t("cards.disk.hint")}, ${t("cards.disk.system")}` : t("cards.disk.hint"),
    t("cards.disk.value", { gb: num(c.free_gb, c.free_gb < 20 ? 1 : 0), v: num(c.free_percent) }),
    t("cards.disk.note", { y: num(c.yellow) })),
  disk_health: (c) => card(c.level, t("cards.disk_health.title"), t("cards.disk_health.hint"),
    c.disks.map((d) => t(`cards.disk_health.health.${d.health || "Unknown"}`)).join(", "),
    ...c.disks.map((d) => `${d.name}${d.wear != null ? ", " + t("cards.disk_health.wear", { v: num(d.wear) }) : ""}`)),
  gpu: (c) => card(c.level, t("cards.gpu.title"), t("cards.gpu.hint"),
    c.asleep ? t("cards.gpu.asleep") : t("cards.gpu.load", { v: num(c.load) }),
    c.name, c.temp != null && t("cards.gpu.temp", { v: num(c.temp) })),
  uptime: (c) => card(c.level, t("cards.uptime.title"), t("cards.uptime.hint"),
    c.days == null ? "—" : c.days < 1 ? t("cards.uptime.less_day") : plural("days", Math.floor(c.days)),
    t("cards.uptime.note", { y: num(c.yellow) })),
};

function renderCards(s) {
  const box = document.getElementById("cards");
  box.replaceChildren(...s.cards.filter((c) => CARDS[c.id]).map((c) => CARDS[c.id](c)));
}

// ---------- находки и события ----------

function renderFindings(f) {
  const box = document.getElementById("findings");
  const items = f.current.map((x) =>
    el("article", { class: `finding finding--${x.severity}` },
      badge(x.severity),
      el("h3", {}, x.title),
      el("p", {}, x.explanation),
      x.check_first.length ? [el("p", {}, el("strong", {}, t("findings.check"))),
        el("ol", {}, x.check_first.map((s) => el("li", {}, s)))] : null,
      x.evidence ? el("p", { class: "muted" }, t("findings.evidence", { v: x.evidence })) : null));
  if (!items.length) items.push(el("p", { class: "ok-line" }, "✓ ", t("findings.none")));
  if (f.past.length) {
    items.push(el("div", { class: "past" }, el("strong", {}, t("findings.past")),
      el("ul", {}, f.past.map((p) => el("li", {}, badge(p.severity), " ",
        t("findings.past_item", { title: p.title, times: plural("times", p.times), when: when(p.last) }))))));
  }
  box.replaceChildren(...items);
}

function renderEvents(e) {
  const box = document.getElementById("events");
  if (e.updated == null) return box.replaceChildren(el("p", { class: "muted" }, t("events.waiting")));
  if (e.error) return box.replaceChildren(el("p", { class: "muted" }, t("events.error")));
  box.replaceChildren(...e.categories.map((c) => {
    const [title, explain] = tl(`events.categories.${c.id}`);
    const count = c.total ? plural("times", c.total) : t("events.none");
    if (!c.total) return el("p", { class: "event-line" }, title, ": ", el("span", { class: "muted" }, count));
    return el("details", {},
      el("summary", {}, title, ": ", el("span", { class: "muted" }, count)),
      el("p", { class: "muted" }, explain),
      el("ul", {}, c.groups.map((g) => el("li", {},
        t("events.item", { subject: g.subject, times: plural("times", g.count),
          when: when(Date.parse(g.last) / 1000) }),
        g.example ? el("div", { class: "example" }, `«${g.example}»`) : null))));
  }));
}

// ---------- графики (SVG) ----------

const SVG = "http://www.w3.org/2000/svg";
const W = 600, H = 240, ML = 44, MR = 116, MT = 12, MB = 32;
const COLORS = ["var(--series-1)", "var(--series-2)", "var(--series-3)", "var(--series-4)"];

function s(tag, attrs = {}, text) {
  const node = document.createElementNS(SVG, tag);
  for (const [k, v] of Object.entries(attrs)) node.setAttribute(k, v);
  if (text != null) node.textContent = text;
  return node;
}

function segments(points, bucket) {
  // Разрыв линии там, где наблюдение не работало.
  const out = [];
  let cur = [];
  for (const p of points) {
    if (cur.length && p[0] - cur[cur.length - 1][0] > bucket * 2.5) { out.push(cur); cur = []; }
    cur.push(p);
  }
  if (cur.length) out.push(cur);
  return out;
}

function niceStep(top) {
  // Деление шкалы — «круглое» число: 5, 10, 20, 25, 50…
  const raw = top / 4;
  const pow = 10 ** Math.floor(Math.log10(raw));
  return [1, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10].map((k) => k * pow).find((s) => s >= raw);
}

function drawChart(c, data) {
  const [title, hint] = tl(`charts.${c.id}`);
  const z = c.zones || {};
  const values = c.lines.flatMap((l) => l.points.map((p) => p[2]));
  const step = niceStep(z.max || Math.max(10, ...values, z.limit || 0, z.red || 0) * 1.05);
  const top = z.max || step * 4;
  const x = (ts) => ML + ((ts - data.from) / (data.to - data.from)) * (W - ML - MR);
  const y = (v) => MT + (1 - Math.min(v, top) / top) * (H - MT - MB);
  const svg = s("svg", { viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": title });

  for (let i = 0; i <= 4; i++) {
    const v = (z.max ? top / 4 : step) * i;
    svg.append(s("line", { class: i ? "grid" : "axis", x1: ML, x2: W - MR, y1: y(v), y2: y(v) }));
    svg.append(s("text", { class: "tick", x: ML - 6, y: y(v) + 4, "text-anchor": "end" }, num(v)));
  }
  for (let i = 0; i <= 4; i++) {
    const ts = data.from + ((data.to - data.from) / 4) * i;
    const label = data.period === "24h" ? clock(ts) : day(ts);
    svg.append(s("text", { class: "tick", x: x(ts), y: H - 6, "text-anchor": "middle" }, label));
  }
  let lastLabelY = -Infinity;
  const zones = [["limit", "var(--critical)"], ["red", "var(--critical)"], ["yellow", "var(--warning)"]]
    .filter(([key]) => z[key] != null)
    .sort((a, b) => z[b[0]] - z[a[0]]); // сверху вниз
  for (const [key, color] of zones) {
    svg.append(s("line", { class: "zone", stroke: color, x1: ML, x2: W - MR, y1: y(z[key]), y2: y(z[key]) }));
    const ly = Math.max(y(z[key]) + 5, lastLabelY + 17); // подписи не налезают друг на друга
    lastLabelY = ly;
    svg.append(s("text", { class: "zone-label", x: W - MR + 6, y: ly }, `${t(`charts.zone_${key}`)} ${num(z[key])}`));
  }
  c.lines.forEach((l, i) => {
    const color = COLORS[i % COLORS.length];
    for (const seg of segments(l.points, data.bucket)) {
      const top = seg.map((p) => `${x(p[0])},${y(p[2])}`);
      const avg = seg.map((p) => `${x(p[0])},${y(p[1])}`).reverse();
      svg.append(s("polygon", { class: "band", fill: color, points: [...top, ...avg].join(" ") }));
      if (seg.length === 1) svg.append(s("circle", { cx: x(seg[0][0]), cy: y(seg[0][1]), r: 3, fill: color }));
      else svg.append(s("polyline", { class: "line", stroke: color,
        points: seg.map((p) => `${x(p[0])},${y(p[1])}`).join(" ") }));
    }
  });

  // Слой наведения: вертикальная линия, точки и подсказка со значениями.
  const cross = s("line", { class: "cross", y1: MT, y2: H - MB, visibility: "hidden" });
  const dots = c.lines.map((_, i) => s("circle", { class: "dot", r: 5, fill: COLORS[i % COLORS.length], visibility: "hidden" }));
  const hit = s("rect", { x: ML, y: 0, width: W - ML - MR, height: H, fill: "transparent" });
  svg.append(cross, ...dots, hit);
  const tip = document.getElementById("tooltip");
  hit.addEventListener("pointermove", (ev) => {
    const box = svg.getBoundingClientRect();
    const ts = data.from + ((ev.clientX - box.left) / box.width * W - ML) / (W - ML - MR) * (data.to - data.from);
    const rows = [];
    let at = null;
    c.lines.forEach((l, i) => {
      let best = null;
      for (const p of l.points) if (!best || Math.abs(p[0] - ts) < Math.abs(best[0] - ts)) best = p;
      if (!best || Math.abs(best[0] - ts) > data.bucket * 2) { dots[i].setAttribute("visibility", "hidden"); return; }
      at = best[0];
      dots[i].setAttribute("cx", x(best[0]));
      dots[i].setAttribute("cy", y(best[1]));
      dots[i].setAttribute("visibility", "visible");
      const name = l.name ? `${l.name}: ` : "";
      const peak = best[2] - best[1] >= 1 ? ` (${t("charts.peak", { v: num(best[2]) })})` : "";
      rows.push(`${name}${num(best[1])} ${c.unit}${peak}`);
    });
    if (at == null) { tip.hidden = true; cross.setAttribute("visibility", "hidden"); return; }
    cross.setAttribute("x1", x(at)); cross.setAttribute("x2", x(at));
    cross.setAttribute("visibility", "visible");
    tip.replaceChildren(el("strong", {}, data.period === "24h" ? clock(at) : when(at)), ...rows.map((r) => el("div", {}, r)));
    tip.hidden = false;
    tip.style.left = `${Math.min(ev.clientX + 14, window.innerWidth - tip.offsetWidth - 8)}px`;
    tip.style.top = `${ev.clientY + 14}px`;
  });
  hit.addEventListener("pointerleave", () => {
    tip.hidden = true;
    cross.setAttribute("visibility", "hidden");
    dots.forEach((d) => d.setAttribute("visibility", "hidden"));
  });

  const legend = c.lines.length > 1
    ? el("div", { class: "legend" }, c.lines.map((l, i) => el("span", { style: `--c:${COLORS[i % COLORS.length]}` }, l.name)))
    : null;
  return el("article", { class: "chart" }, el("h3", {}, title), el("p", {}, hint), legend, svg);
}

function renderCharts(data) {
  const box = document.getElementById("charts");
  if (!data.charts.length) return box.replaceChildren(el("p", { class: "muted" }, t("charts.empty")));
  box.replaceChildren(...data.charts.map((c) => drawChart(c, data)));
}

// ---------- обновление ----------

async function refresh() {
  lastRefresh = Date.now();
  try {
    const [status, findings, events, series] = await Promise.all([
      getJSON("/api/status"), getJSON("/api/findings"), getJSON("/api/events"),
      getJSON(`/api/series?period=${period}`),
    ]);
    renderStatus(status);
    renderCards(status);
    renderFindings(findings);
    renderEvents(events);
    renderCharts(series);
  } catch (err) {
    console.warn(err);
    renderStatus({ status: "error", age: null });
  }
}

async function copyReport() {
  const button = document.getElementById("copy");
  const result = document.getElementById("copy-result");
  const area = document.getElementById("copy-text");
  button.disabled = true;
  area.hidden = true;
  result.textContent = t("report.busy");
  try {
    const r = await getJSON("/api/report", { method: "POST" });
    if (r.copied) {
      result.textContent = "✓ " + t("report.done");
    } else {
      result.textContent = t("report.manual");
      area.value = r.text;
      area.hidden = false;
    }
  } catch (err) {
    console.warn(err);
    result.textContent = t("report.failed");
  } finally {
    button.disabled = false;
  }
}

async function start() {
  try { lang = (await getJSON("/api/status")).lang || "ru"; } catch { /* останется ru */ }
  T = await getJSON(`/i18n/${lang}.json`);
  document.documentElement.lang = T.lang;
  document.querySelectorAll("[data-t]").forEach((n) => { n.textContent = t(n.dataset.t); });
  document.querySelectorAll("[data-period]").forEach((b) => {
    b.textContent = t(`charts.periods.${b.dataset.period}`);
    b.addEventListener("click", async () => {
      period = b.dataset.period;
      document.querySelectorAll("[data-period]").forEach((o) => o.setAttribute("aria-pressed", String(o === b)));
      renderCharts(await getJSON(`/api/series?period=${period}`));
    });
  });
  document.getElementById("copy").addEventListener("click", copyReport);
  await refresh();
  setInterval(() => { if (!document.hidden) refresh(); }, REFRESH_MS);
  document.addEventListener("visibilitychange", () => {
    if (!document.hidden && Date.now() - lastRefresh > REFRESH_MS / 2) refresh();
  });
}

start();
