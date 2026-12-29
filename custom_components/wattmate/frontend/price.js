// De forskellige måder at vise elprisen på. Hver af dem får kortet eller siden selv som `app`.
import { KINDS, say } from "./text.js";

export const DESIGNS = [["number", "Tal", "Number"], ["clock", "Døgnur", "Day clock"], ["bars", "Søjler", "Bars"], ["light", "Trafiklys", "Traffic light"], ["strip", "Bånd", "Ribbon"]];
export const LEVELS = [["", "Grøn og rød", "Green and red"], ["blue", "Blå og orange", "Blue and orange"]];

export const SHADES = ["#2e7d4f", "#e0a800", "#b3431e"]; // billig, mellem og dyr

const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);

export const PRICE_CSS = `
:host { --cheap: #2e7d4f; --normal: #e0a800; --dear: #b3431e; --cheap-on: #fff; --normal-on: #0a0a0b; --dear-on: #fff; }
:host([data-levels=blue]) { --cheap: #0067a3; --normal: #6b7280; --normal-on: #fff; --dear: #a85300; }
:is(.badge, .lightbox).cheap { color: var(--cheap-on); } :is(.badge, .lightbox).normal { color: var(--normal-on); } :is(.badge, .lightbox).dear { color: var(--dear-on); }
.days { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; margin-top: 10px; }
.day { padding: 12px; border-radius: 16px; border: 1px solid var(--line); background: var(--card); }
.day b { display: block; } .day div { display: flex; align-items: baseline; gap: 7px; margin-top: 6px; font-size: .95rem; }
.day i, .hours i { flex: none; width: 11px; height: 11px; border-radius: 50%; }
.hours { display: grid; grid-template-columns: repeat(auto-fill, minmax(118px, 1fr)); gap: 0 16px; }
.hours div { display: flex; align-items: center; gap: 8px; padding: 6px 0; border-bottom: 1px solid var(--line); font-variant-numeric: tabular-nums; }
.hours span { flex: 1; }
.cheap { background: var(--cheap); } .normal { background: var(--normal); } .dear { background: var(--dear); }
.now { flex-wrap: wrap; }
.now .p { flex: 1 1 130px; min-width: 0; }
.use { flex-basis: 100%; padding-top: 10px; border-top: 1px solid var(--line); }
.use b { display: inline; font-size: 1.1rem; }
.lightbox { padding: 20px 18px; border-radius: 20px; }
.lightbox .big { display: block; font-size: clamp(2.2rem, 11vw, 3.2rem); font-weight: 700; line-height: 1.05; margin: 2px 0 8px; }
.lightbox small { color: inherit; font-size: .95rem; }
.lightbox .use { border-color: color-mix(in srgb, currentColor 35%, transparent); margin-top: 12px; }
.clockbox { display: grid; justify-items: center; gap: 6px; }
.ring { position: relative; width: min(320px, 100%); aspect-ratio: 1; }
.ring svg { width: 100%; height: 100%; display: block; overflow: visible; }
.ring .none { stroke: var(--line); } .ring .s-cheap { stroke: var(--cheap); } .ring .s-normal { stroke: var(--normal); } .ring .s-dear { stroke: var(--dear); }
.ring text { fill: var(--secondary-text-color, #666); font-size: 9px; text-anchor: middle; dominant-baseline: central; }
.ring .hand { fill: var(--primary-text-color, #222); }
.ring .mid { position: absolute; inset: 27%; display: grid; place-content: center; text-align: center; }
.ring .mid b { font-size: clamp(1.2rem, 6.4vw, 1.7rem); line-height: 1.1; white-space: nowrap; }
.ribbon { display: flex; height: 18px; margin: 12px 0 6px; border-radius: 9px; overflow: hidden; gap: 1px; }
.ribbon i { flex: 1; }
.pricebox .axis { margin-bottom: 8px; } .pricebox .use { margin-top: 10px; width: 100%; }
.pricebox { padding: 16px; border-radius: 16px; border: 1px solid var(--line); background: var(--card); }
ha-card .now, ha-card .pricebox, ha-card .chart { padding: 0; border: 0; background: none; }
`;

/** Den billigste time i det næste døgn, i ord. */
const lowest = (app) => {
  const rows = app.data.hours.slice(0, 24);
  if (rows.length < 2) return "";
  const low = rows.reduce((a, b) => (b.price < a.price - 0.0005 ? b : a));
  return low === rows[0] ? app.t("lowNow") : app.t("lowAt", { time: app.time(low.start), cost: app.money(low.price) });
};

/** Husets forbrug lige nu. Tallet bliver skiftet ud, når måleren melder et nyt. */
const use = (app) => (app.watts() === null ? "" : `<div class="use"><b data-watts>${esc(app.wattText())}</b> <small>${app.t("houseNow")} <span data-cost>${esc(app.costText())}</span></small></div>`);

const views = {
  number: (app, cost, level) => `<div class="now"><div class="p"><small>${app.t("priceNow")}</small><b>${cost}</b><small>${app.t("perKwh")}</small></div>${level ? `<span class="badge ${level}">${app.t(level)}</span>` : ""}${use(app)}</div>`,
  bars: (app, cost, level) => views.number(app, cost, level) + app.chart(),
  light: (app, cost, level) => `<div class="lightbox ${level || "normal"}"><small>${app.t("priceNow")}${level ? `: ${app.t(level)}` : ""}</small><span class="big">${cost}</span><small>${lowest(app)}</small>${use(app)}</div>`,
  strip: (app, cost, level) => {
    const rows = app.data.hours.slice(0, 24);
    return `<div class="pricebox"><div style="display:flex;align-items:center;gap:10px"><b style="flex:1;font-size:1.5rem">${cost} <small>${app.t("perKwh")}</small></b>${level ? `<span class="badge ${level}">${app.t(level)}</span>` : ""}</div>
      ${rows.length ? `<div class="ribbon" aria-hidden="true">${rows.map((r) => `<i class="${r.level}"></i>`).join("")}</div><div class="axis"><small>${app.t("now")}</small><small>${esc(app.clock(rows[rows.length - 1].start))}</small></div>` : ""}<div>${lowest(app)}</div>${use(app)}</div>`;
  },
  clock: (app, cost, level) => {
    const hour = (iso) => Number(new Date(iso).toLocaleTimeString("en-GB", { hour: "2-digit", hourCycle: "h23", ...app.zone() }).slice(0, 2));
    const at = (h, r) => [100 + r * Math.sin((h / 12) * Math.PI), 100 - r * Math.cos((h / 12) * Math.PI)].map((n) => n.toFixed(1));
    const rows = Object.fromEntries(app.data.hours.slice(0, 24).map((r) => [hour(r.start), r]));
    const arcs = Array.from({ length: 24 }, (_, h) => {
      const row = rows[h];
      return `<path d="M${at(h + 0.06, 76)}A76 76 0 0 1 ${at(h + 0.94, 76)}" class="${row ? `s-${row.level}` : "none"}" fill="none" stroke-width="16">${row ? `<title>${esc(app.time(row.start))}: ${esc(app.money(row.price))}</title>` : ""}</path>`;
    }).join("");
    const now = new Date(app.data.now);
    const minute = hour(app.data.now) + now.getMinutes() / 60;
    // Hvor maskinerne passer bedst ind i døgnet
    const taken = {};
    const marks = app.data.machines.map((m) => ({ m, start: (m.plan && m.plan.start) || (m.best && m.best.start) })).filter((x) => x.start && !x.m.run && new Date(x.start) - now < 864e5).map(({ m, start }) => {
      const h = hour(start);
      taken[h] = (taken[h] || 0) + 1;
      const [x, y] = at(h + 0.5, 97 + (taken[h] - 1) * 17);
      return taken[h] > 2 ? "" : `<text x="${x}" y="${y}" style="font-size:14px"><title>${esc(m.name)}: ${esc(app.time(start))}</title>${KINDS[m.kind][0]}</text>`;
    }).join("");
    const hand = [at(minute, 66), at(minute - 0.5, 57), at(minute + 0.5, 57)].join(" ");
    return `<div class="pricebox clockbox"><div class="ring"><svg viewBox="-12 -12 224 224" role="img" aria-label="${esc(say(app.lang, "clockAlt"))}">${arcs}${[0, 6, 12, 18].map((h) => `<text x="${at(h, 47)[0]}" y="${at(h, 47)[1]}">${String(h).padStart(2, "0")}</text>`).join("")}<polygon class="hand" points="${hand}"/>${marks}</svg>
      <div class="mid"><b>${cost}</b><small>${app.t("perKwh")}</small></div></div><div style="text-align:center">${level ? `<span class="badge ${level}">${app.t(level)}</span> ` : ""}${lowest(app)}</div>${use(app)}</div>`;
  },
};

/** I dag og i morgen: billigst og dyrest, og alle timer med pris. */
export const daysView = (app) => {
  const day = (when) => new Date(when).toLocaleDateString("sv", app.zone());
  const { hours, now } = app.data;
  const today = day(now);
  const groups = [hours.filter((r) => day(r.start) === today), hours.filter((r) => day(r.start) > today)];
  const names = [app.t("restToday"), app.t("tomorrow")];
  const line = (r, key) => `<div><i class="${r.level}"></i><span>${app.t(key, { time: app.clock(r.start) })}<br><b>${esc(app.money(r.price))}</b></span></div>`;
  const tile = (rows, i) => {
    if (!rows.length) return i ? `<div class="day"><b>${names[i]}</b><small>${app.t("tomorrowLater")}</small></div>` : "";
    const low = rows.reduce((a, b) => (b.price < a.price - 0.0005 ? b : a));
    const high = rows.reduce((a, b) => (b.price > a.price + 0.0005 ? b : a));
    return `<div class="day"><b>${names[i]}</b>${line(low, "lowest")}${line(high, "highest")}</div>`;
  };
  if (!hours.length) return "";
  const co2 = app.data.co2 === null || app.data.co2 === undefined ? "" : `<p class="sub">🌿 ${app.t("co2Now", { n: app.grams(app.data.co2) })}</p>`;
  const list = groups.map((rows, i) => (rows.length ? `<h3>${names[i]}</h3><div class="hours">${rows.map((r) => `<div><i class="${r.level}" title="${app.t(r.level)}"></i><span>${esc(app.clock(r.start))}</span><b>${esc(app.money(r.price))}${typeof r.co2 === "number" ? `<small> · ${esc(app.grams(r.co2))}</small>` : ""}</b></div>`).join("")}</div>` : "")).join("");
  return `<div class="days">${groups.map(tile).join("")}</div>${co2}<div class="chart"><details data-hours ${app.allHours ? "open" : ""}><summary>${app.t("allHours")}</summary>${list}</details>${app.admin ? `<button class="btn" data-act="shades" style="margin-top:12px">🎨 ${app.t("shades")}</button>` : ""}</div>`;
};

export const priceView = (app, design) => {
  const { price, level } = app.data;
  return (views[design] || views.number)(app, price === null ? "–" : esc(app.money(price)), level);
};
