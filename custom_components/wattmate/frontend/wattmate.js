// WattMates side og kort. Al data kommer fra Home Assistant; her bliver det kun vist.
import { KINDS, TEXT, say } from "./text.js";

const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
const CSS = `
:host { display: block; color: var(--primary-text-color); font-family: var(--paper-font-body1_-_font-family, Roboto, sans-serif); --wm: #8a5a00; --wm-soft: color-mix(in srgb, var(--wm) 14%, transparent); --line: var(--divider-color, #ddd); --card: var(--ha-card-background, var(--card-background-color, #fff)); }
* { box-sizing: border-box; }
[hidden] { display: none !important; }
button, input, select, textarea { font: inherit; color: inherit; }
button { cursor: pointer; }
:focus-visible { outline: 2px solid var(--wm); outline-offset: 2px; }
.page { min-height: 100vh; background: var(--primary-background-color, #f4f4f4); padding-bottom: 40px; }
header { position: sticky; top: 0; z-index: 2; display: flex; align-items: center; gap: 8px; padding: 10px 12px; padding-top: max(10px, env(safe-area-inset-top)); background: var(--wm); color: #fff; }
header h1 { margin: 0; font-size: 1.2rem; flex: 1; }
header button { width: 44px; height: 44px; border: 0; border-radius: 12px; background: transparent; font-size: 1.3rem; }
nav { display: flex; gap: 8px; padding: 12px; max-width: 900px; margin: 0 auto; }
nav button { flex: 1; min-height: 44px; border: 1px solid var(--line); border-radius: 14px; background: var(--card); }
nav button.on { background: var(--wm); border-color: var(--wm); color: #fff; font-weight: 600; }
main { max-width: 900px; margin: 0 auto; padding: 0 12px; }
h2 { font-size: 1rem; margin: 22px 2px 8px; }
h3 { font-size: .95rem; margin: 18px 0 6px; }
.stats { display: grid; grid-template-columns: repeat(3, 1fr); gap: 8px; }
.stat, .row, .tile, .empty { background: var(--card); border: 1px solid var(--line); border-radius: 16px; }
.stat { padding: 12px; text-align: center; }
.stat b { display: block; font-size: 1.4rem; }
small, .sub { color: var(--secondary-text-color); font-size: .85rem; }
.row { display: flex; flex-wrap: wrap; align-items: center; gap: 10px; padding: 12px; margin-bottom: 8px; }
.row.late { border-color: #d9822b; }
.row .t { flex: 1 1 60%; min-width: 0; overflow-wrap: anywhere; }
.row .t b { display: block; }
.link { min-height: 44px; border: 0; background: none; padding: 0; text-align: left; }
.ico { font-size: 1.6rem; }
.btn { min-height: 44px; padding: 8px 14px; border-radius: 12px; border: 1px solid var(--line); background: var(--card); }
.btn.go { background: var(--wm); border-color: var(--wm); color: #fff; font-weight: 600; }
.btn.bad { color: #b3261e; }
.btn:disabled { opacity: .5; }
.acts { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 12px; }
.tiles { display: grid; grid-template-columns: repeat(auto-fill, minmax(150px, 1fr)); gap: 8px; }
.tile { padding: 12px; text-align: left; overflow-wrap: anywhere; }
.tile b, .tile small { display: block; }
.tile .late { color: #b35c00; font-weight: 600; }
.cover { padding: 12px; margin: 10px 0; border-radius: 14px; background: var(--wm-soft); line-height: 1.7; }
.cover .warn { color: #b35c00; font-weight: 600; }
.cover .old { opacity: .65; }
.chips { display: flex; flex-wrap: wrap; gap: 6px; margin: 10px 0 0; }
.chips button { min-height: 40px; padding: 4px 12px; border-radius: 20px; border: 1px solid var(--line); background: var(--card); }
.chips button.on { background: var(--wm); border-color: var(--wm); color: #fff; }
.pick { max-height: 40vh; overflow-y: auto; margin-top: 8px; padding: 0 10px; border: 1px solid var(--line); border-radius: 12px; }
.pick label.check { border-bottom: 1px solid var(--line); padding: 4px 0; }
.pick label.check:last-child { border: 0; }
.pick span { min-width: 0; overflow-wrap: anywhere; }
.pick small { display: block; }
.file { position: relative; display: inline-flex; align-items: center; margin-top: 10px; color: inherit; font-size: 1rem; }
.file input { position: absolute; inset: 0; width: 100%; height: 100%; min-height: 0; margin: 0; padding: 0; opacity: 0; cursor: pointer; }
.empty { padding: 24px 16px; text-align: center; }
dialog { width: min(560px, 100vw); max-width: 100vw; max-height: 92vh; border: 0; border-radius: 20px; padding: 0; background: var(--card); color: inherit; }
dialog::backdrop { background: #0008; }
.box { padding: 18px 16px; }
.head { display: flex; align-items: center; gap: 10px; }
.head h2 { flex: 1; margin: 0; font-size: 1.15rem; overflow-wrap: anywhere; }
.x { width: 44px; height: 44px; border: 0; background: none; font-size: 1.3rem; }
label { display: block; margin-top: 10px; font-size: .85rem; color: var(--secondary-text-color); }
label > input, label > select, label > textarea, .search { display: block; width: 100%; min-height: 44px; margin-top: 4px; padding: 8px 12px; border: 1px solid var(--line); border-radius: 12px; background: var(--primary-background-color, #fff); color: var(--primary-text-color); font-size: 16px; }
label.check { display: flex; gap: 10px; align-items: center; min-height: 44px; margin: 0; color: inherit; font-size: 1rem; }
label.check input { width: 22px; min-height: 22px; margin: 0; flex: none; }
.two { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; }
.facts { margin: 10px 0; line-height: 1.6; overflow-wrap: anywhere; }
.err { min-height: 1.4em; margin: 8px 0 0; color: #b3261e; }
summary { min-height: 44px; display: flex; align-items: center; cursor: pointer; margin-top: 8px; }
summary::before { content: "▸"; margin-right: 8px; }
details[open] > summary::before { content: "▾"; }
.toast { position: fixed; left: 50%; bottom: 24px; transform: translateX(-50%); padding: 12px 18px; border-radius: 12px; background: #222; color: #fff; z-index: 9; max-width: 90vw; }
.now { display: flex; align-items: center; gap: 14px; padding: 16px; border-radius: 16px; border: 1px solid var(--line); background: var(--card); }
.now b { font-size: 1.7rem; display: block; }
.badge { padding: 4px 12px; border-radius: 20px; color: #fff; font-weight: 600; white-space: nowrap; }
.cheap { background: #2e7d4f; } .normal { background: #6b7280; } .dear { background: #b3431e; }
.chart { position: relative; margin-top: 10px; padding: 12px; border-radius: 16px; border: 1px solid var(--line); background: var(--card); }
.bars { display: flex; align-items: stretch; height: 130px; gap: 1px; }
.bars button { flex: 1 1 0; min-width: 0; padding: 0; border: 0; border-radius: 0; background: none; position: relative; }
.bars i { position: absolute; left: 0; right: 0; border-radius: 2px 2px 0 0; min-height: 2px; }
.bars button.new { border-left: 1px dashed var(--secondary-text-color, #777); }
.bars button[aria-pressed=true] i { outline: 2px solid var(--primary-text-color); }
.axis { display: flex; justify-content: space-between; }
.chart table { width: 100%; border-collapse: collapse; }
.chart td, .chart th { padding: 5px 0; text-align: left; border-bottom: 1px solid var(--line); }
.chart td:last-child, .chart th:last-child { text-align: right; }
.chart a, .box a { color: inherit; }
.machine { padding: 14px; margin-bottom: 10px; border-radius: 16px; border: 1px solid var(--line); background: var(--card); }
.machine .top { display: flex; align-items: center; gap: 10px; }
.machine .top .t { flex: 1; min-width: 0; overflow-wrap: anywhere; }
.machine .top b { display: block; }
.odd { margin-top: 10px; padding: 10px 12px; border-radius: 12px; border-left: 5px solid #c77700; background: color-mix(in srgb, #c77700 14%, transparent); line-height: 1.5; }
.best { margin-top: 10px; padding: 10px 12px; border-radius: 12px; background: var(--wm-soft); line-height: 1.6; }
.tariff { display: grid; grid-template-columns: 1fr 1fr 44px; gap: 0 8px; align-items: end; padding-bottom: 10px; border-bottom: 1px solid var(--line); }
.tariff .x { grid-column: 3; grid-row: 1; }
.row .t small b { display: inline; }
.row .x { width: auto; min-width: 44px; color: #b3261e; }
ha-card { padding: 14px; }
ha-card .row { border: 0; padding: 8px 0; margin: 0; border-radius: 0; }
`;

/** Fælles for siden og kortet: forbindelsen, teksterne og knapperne. */
class Base extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this.shadowRoot.innerHTML = `<style>${CSS}</style><div id="main"></div><dialog></dialog><div id="toast" role="status"></div>`;
    this.main = this.shadowRoot.getElementById("main");
    this.dialog = this.shadowRoot.querySelector("dialog");
    this.shadowRoot.addEventListener("click", (e) => {
      const el = e.target.closest("[data-act]");
      if (el) this.act(el.dataset.act, el.dataset, el);
    });
    this.shadowRoot.addEventListener("submit", (e) => {
      e.preventDefault();
      if (this.onSave) this.onSave(new FormData(e.target), e.target);
    });
    this.dialog.addEventListener("close", () => {
      this.view = null;
      this.onSave = null;
    });
  }

  set hass(hass) {
    const first = !this._hass;
    this._hass = hass;
    if (first) this.connect();
  }

  get hass() {
    return this._hass;
  }

  connectedCallback() {
    this.connect();
  }

  disconnectedCallback() {
    clearTimeout(this.retry);
    if (this.stop) this.stop.then((stop) => stop()).catch(() => {});
    this.stop = null;
  }

  connect() {
    if (!this._hass || !this.isConnected || this.stop) return;
    this.draw();
    this.stop = this._hass.connection.subscribeMessage((data) => {
      this.data = data;
      this.draw();
      if (this.view) this.view();
    }, { type: "wattmate/subscribe" });
    this.stop.catch(() => {
      // Home Assistant er måske ved at starte
      this.stop = null;
      this.failed = true;
      this.draw();
      this.retry = setTimeout(() => this.connect(), 5000);
    });
  }

  get lang() {
    return (this._hass.language || "en").startsWith("da") ? 0 : 1;
  }

  t(key, values) {
    return esc(say(this.lang, key, values));
  }

  /** "i dag kl. 13.15", "i morgen kl. 02.00" eller en dato */
  time(iso) {
    const at = new Date(iso);
    const clock = this.clock(iso);
    const day = (d) => d.toLocaleDateString("sv", this.zone());
    const now = new Date();
    if (day(at) === day(now)) return say(this.lang, "todayAt", { clock });
    if (day(at) === day(new Date(now.getTime() + 864e5))) return say(this.lang, "tomorrowAt", { clock });
    return `${at.toLocaleDateString(this._hass.language || "en", { day: "numeric", month: "short", ...this.zone() })} ${clock}`;
  }

  /** Hjemmets tidszone, også når telefonen er på rejse. */
  zone() {
    const zone = this._hass.config && this._hass.config.time_zone;
    return zone ? { timeZone: zone } : {};
  }

  clock(iso) {
    return new Date(iso).toLocaleTimeString(this._hass.language || "en", { hour: "2-digit", minute: "2-digit", ...this.zone() });
  }

  num(n, digits = 2) {
    return n.toLocaleString(this._hass.language || "en", { maximumFractionDigits: digits });
  }

  /** Et tal til et felt, uden punktum ved tusinder. Ellers bliver 1.000 læst som 1. */
  plain(n, digits = 2) {
    return n.toLocaleString(this._hass.language || "en", { maximumFractionDigits: digits, useGrouping: false });
  }

  money(n) {
    const currency = (this._hass.config && this._hass.config.currency) || "DKK";
    return n.toLocaleString(this._hass.language || "en", { style: "currency", currency, minimumFractionDigits: 2 });
  }

  toast(text) {
    const el = this.shadowRoot.getElementById("toast");
    el.className = "toast";
    el.textContent = text;
    clearTimeout(this.toasting);
    this.toasting = setTimeout(() => {
      el.className = "";
      el.textContent = "";
    }, 3500);
  }

  problem(err) {
    const code = `e_${(err && err.code) || "failed"}`;
    return say(this.lang, TEXT[code] ? code : "e_failed");
  }

  async do(action, data = {}) {
    try {
      return (await this._hass.connection.sendMessagePromise({ type: "wattmate/do", action, data })) || {};
    } catch (err) {
      const text = this.problem(err);
      const place = this.dialog.open && this.dialog.querySelector(".err");
      if (place) place.textContent = text;
      else this.toast(text);
      return null;
    }
  }

  open(html, view = null) {
    this.dialog.innerHTML = `<div class="box">${html}</div>`;
    this.view = view;
    this.onSave = null;
    if (!this.dialog.open) this.dialog.showModal();
  }

  head(title) {
    return `<div class="head"><h2>${title}</h2><button class="x" type="button" data-act="close" aria-label="${this.t("close")}">✕</button></div>`;
  }

  /** Slet kræver to tryk på den samme knap. */
  armed(el) {
    if (el.dataset.armed) return true;
    el.dataset.armed = "1";
    const text = el.textContent;
    el.textContent = say(this.lang, "sure");
    setTimeout(() => {
      delete el.dataset.armed;
      el.textContent = text;
    }, 4000);
    return false;
  }

  machine(id) {
    return this.data.machines.find((m) => m.id === id);
  }

  /** Den bedste tid i ord. Er det lige så billigt nu, så sig det. */
  bestText(m) {
    if (m.run) return `🔄 ${this.t("running")} · ${esc(this.num(m.run.kwh))} kWh${m.run.cost === null ? "" : ` · ${esc(this.money(m.run.cost))}`}`;
    if (m.plan) return `⏰ ${this.t(m.plan.auto ? "planAuto" : "planTell", { time: this.time(m.plan.start) })}${m.planned === null ? "" : ` · ${esc(this.money(m.planned))}`}`;
    if (!m.best) return this.t("noBest");
    if (m.now !== null && m.now <= m.best.cost + 0.005 && !m.quiet && m.ready === null) return `✅ <b>${this.t("nowBest")}</b> · ${esc(this.money(m.now))}`;
    const save = m.now === null ? 0 : m.now - m.best.cost;
    return `⚡ <b>${this.t("bestAt", { time: this.time(m.best.start) })}</b><br>${esc(this.money(m.best.cost))}${save >= 0.01 ? ` · ${this.t("cheaper", { cost: this.money(save) })}` : ""}`;
  }

  act(act, { id }, el) {
    if (act === "close") this.dialog.close();
    else if (act === "cancel") this.do("cancel", { id });
    else if (act === "started") this.do("started", { id }).then((ok) => ok && this.toast(say(this.lang, "noted")));
    else if (act === "plan") this.planForm(id);
    else if (act === "calm") this.do("calm", { id });
    else if (act === "fixmate") this.go("/fixmate");
    else return false;
    return el !== null;
  }

  go(path) {
    history.pushState(null, "", path);
    window.dispatchEvent(new CustomEvent("location-changed", { detail: { replace: false } }));
  }

  /** Bruger den pludselig mere, så sig det, til nogen har set på det. */
  odd(m) {
    if (!m.odd) return "";
    return `<div class="odd" role="status">⚠️ <b>${this.t("odd", { more: m.odd.more })}</b><br><small>${this.t("oddHint")}</small>
      <div class="acts">${this.data.mates.fixmate ? `<button class="btn" data-act="fixmate">🔧 ${this.t("oddTask")}</button>` : ""}<button class="btn" data-act="calm" data-id="${esc(m.id)}">${this.t("calm")}</button></div></div>`;
  }

  buttons(m) {
    if (m.run) return "";
    const plan = m.plan ? `<button class="btn" data-act="cancel" data-id="${esc(m.id)}">${this.t("cancelPlan")}</button>` : m.best ? `<button class="btn go" data-act="plan" data-id="${esc(m.id)}">${this.t("plan")}</button>` : "";
    const started = m.meter ? "" : `<button class="btn" data-act="started" data-id="${esc(m.id)}">${this.t("startedNow")}</button>`;
    return plan || started ? `<div class="acts">${plan}${started}</div>` : "";
  }

  planForm(id) {
    const m = this.machine(id);
    if (!m || !m.best) return;
    this.open(`${this.head(`${KINDS[m.kind][0]} ${esc(m.name)}`)}<p>${this.t("bestAt", { time: this.time(m.best.start) })} · ${esc(this.money(m.best.cost))}<br><small>${this.t("doneAt", { time: this.time(m.best.end) })}</small></p>
      <form><label class="check"><input type="radio" name="auto" value="" checked>🔔 ${this.t("justTell")}</label>
      ${m.starter ? `<label class="check"><input type="radio" name="auto" value="1">▶️ ${this.t("startIt")}</label><small>${this.t("startHint")}</small>` : ""}
      ${this.data.settings.phones.length ? "" : `<p class="sub">${this.t("needPhone")}</p>`}
      <p class="err" role="alert"></p><div class="acts"><button class="btn go">${this.t("plan")}</button><button class="btn" type="button" data-act="close">${this.t("cancel")}</button></div></form>`);
    this.onSave = async (data) => {
      if (await this.do("plan", { id, start: m.best.start, auto: !!data.get("auto") })) this.dialog.close();
    };
  }
}

class WattMatePanel extends Base {
  tab = "now";

  set narrow(value) {
    this._narrow = value;
    if (this._hass) this.draw();
  }

  draw() {
    if (!this._hass) return;
    const body = !this.data ? `<div class="empty">${this.t(this.failed ? "off" : "loading")}</div>` : this.tab === "now" ? this.overview() : this.history();
    this.main.innerHTML = `<div class="page"><header>
        <button data-act="menu" aria-label="${this.t("menu")}">☰</button><h1>⚡ WattMate</h1>
        ${this.data && this.admin ? `<button data-act="settings" aria-label="${this.t("settings")}">⚙️</button>` : ""}</header>
      <nav>${["now", "history"].map((k) => `<button class="${this.tab === k ? "on" : ""}" data-act="tab" data-id="${k}" aria-pressed="${this.tab === k}">${this.t(k)}</button>`).join("")}</nav>
      <main>${body}</main></div>`;
    const split = this.main.querySelector("[data-split]");
    if (split) split.addEventListener("toggle", () => (this.split = split.open));
  }

  get danish() {
    const { country, currency } = this._hass.config || {};
    return country ? country === "DK" : currency === "DKK";
  }

  get admin() {
    return !!(this._hass.user && this._hass.user.is_admin);
  }

  overview() {
    const { price, level, machines, settings } = this.data;
    const ask = this.admin ? "" : `<p class="sub">${this.t("askAdmin")}</p>`;
    if (!settings.price) return `<div class="empty"><div class="ico">⚡</div><p>${this.t("noSource")}</p>${ask || `<div class="acts" style="justify-content:center">${this.danish ? `<button class="btn go" data-act="deal">🇩🇰 ${this.t("findDeal")}</button>` : ""}<button class="btn ${this.danish ? "" : "go"}" data-act="settings">${this.t("choosePrice")}</button></div>`}</div>`;
    return `<div class="now"><div style="flex:1"><small>${this.t("priceNow")}</small><b>${price === null ? "–" : `${esc(this.money(price))}`}</b><small>${this.t("perKwh")}</small></div>${level ? `<span class="badge ${level}">${this.t(level)}</span>` : ""}</div>
      ${this.chart()}
      <h2>${this.t("machines")}</h2>${machines.map((m) => this.card(m)).join("") || `<div class="empty">${this.t("noMachines")}${ask}</div>`}
      ${this.admin ? `<div class="acts"><button class="btn go" data-act="new-machine">＋ ${this.t("addMachine")}</button></div>` : ""}`;
  }

  card(m) {
    const { usual } = m;
    const how = m.meter ? (usual.measured ? say(this.lang, "measuredRuns", { n: usual.measured }) : say(this.lang, "learning")) : say(this.lang, "estimated");
    return `<div class="machine"><div class="top"><span class="ico" aria-hidden="true">${KINDS[m.kind][0]}</span>
        <div class="t"><b>${esc(m.name)}</b><small>${m.meter ? "📟 " : ""}${esc(this.hours(usual.hours))} · ${esc(this.num(usual.kwh))} kWh · ${esc(how)}</small></div>
        ${this.admin ? `<button class="x" data-act="edit-machine" data-id="${esc(m.id)}" aria-label="${this.t("editMachine")}">✏️</button>` : ""}</div>
      ${this.odd(m)}<div class="best">${this.bestText(m)}</div>${this.buttons(m)}</div>`;
  }

  hours(n) {
    const minutes = Math.round(n * 60);
    const h = Math.floor(minutes / 60);
    return [h && `${h} ${say(this.lang, "h")}`, minutes % 60 && `${minutes % 60} min`].filter(Boolean).join(" ") || "0 min";
  }

  /** Søjler time for time. Et tryk viser prisen, så farven aldrig er det eneste, der siger noget. */
  chart() {
    const rows = this.data.hours;
    if (!rows.length) return `<div class="chart">${this.t("noPrices")}</div>`;
    const values = rows.map((r) => r.price);
    const low = Math.min(0, ...values);
    const span = Math.max(0, ...values) - low || 1;
    const zero = ((0 - low) / span) * 100;
    const picked = rows.find((r) => r.start === this.picked) || rows[0];
    const day = (iso) => new Date(iso).toLocaleDateString("sv", this.zone());
    const bars = rows.map((r, i) => {
      const height = (Math.abs(r.price) / span) * 100;
      const bottom = r.price < 0 ? zero - height : zero;
      const text = `${this.time(r.start)}: ${this.money(r.price)}, ${say(this.lang, r.level)}`;
      return `<button data-act="hour" data-id="${esc(r.start)}" class="${i && day(r.start) !== day(rows[i - 1].start) ? "new" : ""}" aria-pressed="${r === picked}" aria-label="${esc(text)}" title="${esc(text)}"><i class="${r.level}" style="height:${height.toFixed(1)}%;bottom:${bottom.toFixed(1)}%"></i></button>`;
    }).join("");
    return `<div class="chart"><div style="display:flex;align-items:center;gap:8px;margin-bottom:8px"><div style="flex:1"><b>${esc(this.time(picked.start))}</b> · ${esc(this.money(picked.price))}</div><span class="badge ${picked.level}">${this.t(picked.level)}</span></div>
      <div class="bars">${bars}</div><div class="axis"><small>${esc(this.clock(rows[0].start))}</small><small>${esc(this.time(rows[rows.length - 1].start))}</small></div>${this.parts(picked)}</div>`;
  }

  /** Hvad den valgte times pris består af. */
  parts(row) {
    if (this.data.settings.price !== "stromligning") return "";
    const link = `<p style="margin:10px 0 0">${this.t("credit")} <a href="https://stromligning.dk" target="_blank" rel="noopener">Strømligning</a></p>`;
    if (!row.parts) return link;
    const lines = Object.entries(row.parts).map(([k, n]) => `<tr><td>${this.t(`p_${k}`)}</td><td>${esc(this.money(n))}</td></tr>`).join("");
    return `<details ${this.split ? "open" : ""} data-split><summary>${this.t("split_price")}</summary><table>${lines}<tr><th>${this.t("p_total")}</th><th>${esc(this.money(row.price))}</th></tr></table><small>${this.t("p_vat")}</small></details>${link}`;
  }

  history() {
    const { month, runs } = this.data;
    const saved = month.measured + month.guessed;
    const signed = (n) => (n < -0.004 ? this.t("dearer", { cost: this.money(-n) }) : this.t("saved", { cost: this.money(Math.max(n, 0)) }));
    return `<h2>${this.t("thisMonth")}</h2><div class="stats"><div class="stat"><b>${esc(this.money(saved))}</b><small>${this.t("savedMonth")}</small></div><div class="stat"><b>${esc(this.money(month.cost))}</b><small>${this.t("spent")}</small></div><div class="stat"><b>${esc(this.num(month.kwh, 1))}</b><small>kWh</small></div></div>
      <p class="sub">${this.t("savedHow")} ${this.t("split", { measured: this.money(month.measured), guessed: this.money(month.guessed) })}</p>
      <h2>${this.t("runs")}</h2>${runs.map((r) => `<div class="row" style="flex-wrap:nowrap"><span class="ico">${KINDS[r.kind][0]}</span><div class="t"><b>${esc(r.name)}</b><small>${esc(this.time(r.start))} · ${esc(this.num(r.kwh))} kWh · ${this.t(r.measured ? "measured" : "estimated")}</small></div>
        <div style="text-align:right"><b>${r.cost === null ? "–" : esc(this.money(r.cost))}</b><br><small>${r.cost === null || r.usual === null ? "" : signed(r.usual - r.cost)}</small></div><button class="x" data-act="remove_run" data-id="${esc(r.id)}" aria-label="${this.t("remove")}">✕</button></div>`).join("") || `<div class="empty">${this.t("noRuns")}</div>`}`;
  }

  act(act, data, el) {
    if (super.act(act, data, el)) return true;
    const { id } = data;
    if (act === "menu") this.dispatchEvent(new Event("hass-toggle-menu", { bubbles: true, composed: true }));
    else if (act === "tab") {
      this.tab = id;
      this.draw();
    } else if (act === "hour") {
      this.picked = id;
      this.draw();
      const bar = this.main.querySelector(`.bars [data-id="${id}"]`);
      if (bar) bar.focus();
    } else if (act === "settings") this.settings();
    else if (act === "new-machine") this.machineForm({});
    else if (act === "edit-machine") this.machineForm(this.machine(id));
    else if (act === "test") this.test(el);
    else if (act === "backup") this.backup();
    else if (act === "deal") this.dealForm();
    else if (act === "find-address") this.findAddress(el);
    else if (act === "address") this.useAddress(id, el);
    else if (act === "export") this.download("/api/wattmate/backup");
    else if (act === "import" && (id === "add" || this.armed(el))) this.useBackup(id, el);
    else if (act === "add-tariff") el.closest("form").querySelector("#tariffs").insertAdjacentHTML("beforeend", this.tariff({}));
    else if (act === "drop-tariff") el.closest(".tariff").remove();
    else if (["remove_machine", "remove_run"].includes(act) && this.armed(el)) {
      this.do(act, { id }).then((ok) => ok && this.dialog.open && this.dialog.close());
    }
    return true;
  }

  note(key) {
    const place = this.dialog.querySelector(".err");
    if (place) place.textContent = key ? say(this.lang, key) : "";
  }

  /** Et link med underskrift, der kun virker kort, så filen kan hentes uden at logge ind igen. */
  async download(path) {
    try {
      const signed = await this._hass.callWS({ type: "auth/sign_path", path, expires: 60 });
      const link = document.createElement("a");
      link.href = this._hass.hassUrl ? this._hass.hassUrl(signed.path) : signed.path;
      link.download = "";
      link.rel = "noopener";
      document.body.append(link);
      link.click();
      link.remove();
    } catch (err) {
      this.toast(this.problem(err));
    }
  }

  // --- backup ---

  backup() {
    this.open(`${this.head(`💾 ${this.t("backup")}`)}<p>${this.t("backupHint")}</p>
      <div class="acts"><button class="btn go" data-act="export">⬇️ ${this.t("export")}</button><label class="btn file" style="margin:0">⬆️ ${this.t("import")}<input type="file" accept=".json,application/json"></label></div>
      <p class="err" role="status"></p>`);
    this.dialog.querySelector("input[type=file]").addEventListener("change", async (e) => {
      const input = e.target;
      const box = input.closest(".box");
      input.disabled = true;
      this.note("loading");
      let answer = null;
      let found = {};
      try {
        answer = await this._hass.fetchWithAuth("/api/wattmate/backup", { method: "POST", body: input.files[0] });
        found = await answer.json().catch(() => ({}));
      } catch {
        // siges herunder
      }
      if (!box.isConnected) return;
      input.disabled = false;
      input.value = "";
      if (!answer || !answer.ok) return this.note(TEXT[`e_${found.message}`] ? `e_${found.message}` : "e_failed");
      return this.chooseBackup(found);
    });
  }

  chooseBackup(found) {
    const day = this.time(found.made);
    this.open(`${this.head(`💾 ${this.t("backup")}`)}<div class="best"><b>${this.t("backupFrom", { day })}</b><br>${this.t("backupHas", { machines: found.machines, runs: found.runs })}</div>
      <p>${this.t("backupNow", { machines: this.data.machines.length })}</p>
      <div class="acts"><button class="btn go" data-act="import" data-id="add">${this.t("importAdd")}</button><button class="btn bad" data-act="import" data-id="replace">${this.t("importReplace")}</button></div>
      <small>${this.t("importHint")}</small><p class="err" role="status"></p>`);
  }

  async useBackup(how, el) {
    el.disabled = true;
    if (await this.do("import", { how })) {
      this.dialog.close();
      this.toast(say(this.lang, "imported"));
    } else el.disabled = false;
  }

  options(rows, chosen) {
    return rows.map(([v, name]) => `<option value="${esc(v)}" ${v === chosen ? "selected" : ""}>${esc(name)}</option>`).join("");
  }

  field(name, value, extra = "") {
    return `<label>${this.t(name)}<input name="${name}" value="${esc(value)}" ${extra}></label>`;
  }

  /** Enheder af bestemte slags. Den valgte er altid med, også når den mangler lige nu. */
  entities(chosen, keep) {
    const rows = Object.values(this._hass.states).filter((s) => keep(s)).map((s) => [s.entity_id, `${s.attributes.friendly_name || s.entity_id}${s.attributes.unit_of_measurement ? ` (${s.attributes.unit_of_measurement})` : ""}`]).sort((a, b) => a[1].localeCompare(b[1]));
    if (chosen && !rows.some(([id]) => id === chosen)) rows.unshift([chosen, chosen]);
    return rows;
  }

  machineForm(m) {
    if (!m) return;
    const isNew = !m.id;
    const kinds = Object.entries(KINDS).map(([k, v]) => [k, `${v[0]} ${v[1 + this.lang]}`]);
    const unit = (s) => s.attributes.unit_of_measurement;
    const watts = this.entities("", (s) => s.entity_id.startsWith("sensor.") && ["W", "kW", "MW"].includes(unit(s)));
    const kwh = this.entities("", (s) => s.entity_id.startsWith("sensor.") && ["Wh", "kWh", "MWh"].includes(unit(s)));
    const lost = m.meter && ![...watts, ...kwh].some(([id]) => id === m.meter) ? [[m.meter, m.meter]] : [];
    const starters = this.entities(m.starter, (s) => /^(switch|input_boolean|script|button|input_button)\./.test(s.entity_id));
    const clock = (n) => (n === null || n === undefined ? "" : `${String(Math.floor(n / 60)).padStart(2, "0")}:${String(n % 60).padStart(2, "0")}`);
    this.open(`${this.head(this.t(isNew ? "addMachine" : "editMachine"))}<form>
      <label>${this.t("kind")}<select name="kind">${this.options(kinds, m.kind || "washer")}</select></label>
      ${this.field("name", m.name, 'maxlength="80" required')}
      <label>📟 ${this.t("meter")}<select name="meter">${this.options([["", say(this.lang, "noMeter")], ...lost], m.meter || "")}<optgroup label="${this.t("byWatts")}">${this.options(watts, m.meter)}</optgroup><optgroup label="${this.t("byKwh")}">${this.options(kwh, m.meter)}</optgroup></select></label>
      <small id="how"></small>
      <div class="two">${this.field("hours", m.hours, 'inputmode="decimal"')}${this.field("kwh", m.kwh, 'inputmode="decimal"')}</div>
      <details ${m.ready !== null && m.ready !== undefined || m.quiet ? "open" : ""}><summary>${this.t("when")}</summary>
        ${this.field("ready", clock(m.ready), 'type="time"')}
        <div class="two">${this.field("quiet_from", m.quiet ? clock(m.quiet[0]) : "", 'type="time"')}${this.field("quiet_to", m.quiet ? clock(m.quiet[1]) : "", 'type="time"')}</div></details>
      <details ${m.starter ? "open" : ""}><summary>${this.t("starting")}</summary>
        <label>${this.t("starter")}<select name="starter">${this.options([["", say(this.lang, "noStarter")], ...starters], m.starter || "")}</select></label><small>${this.t("starterHint")}</small></details>
      <div id="metered"><label class="check"><input type="checkbox" name="tell" ${isNew || m.tell ? "checked" : ""}>${this.t("tell")}</label>
        <label class="check"><input type="checkbox" name="watch" ${isNew || m.watch ? "checked" : ""}>${this.t("watch")}</label><small>${this.t(this.data.mates.fixmate ? "watchFix" : "watchHint")}</small>
        <details><summary>${this.t("fine")}</summary><div class="two">${this.field("watts", m.watts, 'inputmode="numeric"')}${this.field("pause", m.pause, 'inputmode="numeric"')}</div><small>${this.t("fineHint")}</small></details></div>
      <p class="err" role="alert"></p><div class="acts"><button class="btn go">${this.t("save")}</button><button class="btn" type="button" data-act="close">${this.t("cancel")}</button>${isNew ? "" : `<button class="btn bad" type="button" data-act="remove_machine" data-id="${esc(m.id)}">${this.t("remove")}</button>`}</div></form>`);
    const form = this.dialog.querySelector("form");
    const metered = () => {
      const on = !!form.elements.meter.value;
      this.dialog.querySelector("#metered").hidden = !on;
      this.dialog.querySelector("#how").textContent = say(this.lang, on ? "withMeter" : "withoutMeter");
    };
    let named = !isNew;
    const kind = () => {
      const [, da, en, hours, use, pause] = KINDS[form.elements.kind.value];
      if (!named) form.elements.name.value = this.lang ? en : da;
      form.elements.hours.value = this.plain(hours);
      form.elements.kwh.value = this.plain(use);
      form.elements.watts.value = form.elements.watts.value || "10";
      form.elements.pause.value = pause;
      form.elements.watch.checked = ["washer", "dryer", "dishwasher"].includes(form.elements.kind.value);
    };
    form.elements.name.addEventListener("input", () => (named = !!form.elements.name.value));
    form.elements.meter.addEventListener("change", metered);
    form.elements.kind.addEventListener("change", kind);
    if (isNew) kind();
    metered();
    this.onSave = async (data) => {
      const row = Object.fromEntries(data);
      if (await this.do("machine", { machine: { ...row, tell: !!row.tell, watch: !!row.watch, id: m.id || "" } })) this.dialog.close();
    };
  }

  // --- indstillinger ---

  tariff(row) {
    const clock = (n) => (n === undefined ? "" : `${String(Math.floor(n / 60)).padStart(2, "0")}:${String(n % 60).padStart(2, "0")}`);
    return `<div class="tariff"><label>${this.t("from")}<input type="time" name="t_from" value="${clock(row.from)}" required></label><label>${this.t("to")}<input type="time" name="t_to" value="${clock(row.to)}" required></label>
      <label>${this.t("perKwh")}<input name="t_price" inputmode="decimal" value="${esc(row.price)}" required></label><label>${this.t("season")}<select name="t_season">${this.options([["", say(this.lang, "allYear")], ["winter", say(this.lang, "winter")], ["summer", say(this.lang, "summer")]], row.season || "")}</select></label>
      <button class="x" type="button" data-act="drop-tariff" aria-label="${this.t("remove")}">✕</button></div>`;
  }

  async settings() {
    const s = this.data.settings;
    const found = await this.do("sources");
    const sources = ((found && found.sources) || []).map((x) => [x.id, x.name]);
    for (const id of [s.price, s.tomorrow]) if (id && !sources.some(([x]) => x === id)) sources.unshift([id, id]);
    const phones = Object.keys((this._hass.services || {}).notify || {}).filter((n) => n.startsWith("mobile_app_"));
    for (const p of s.phones) if (!phones.includes(p)) phones.push(p);
    const hours = Array.from({ length: 24 }, (_, h) => [String(h), `${String(h).padStart(2, "0")}:00`]);
    const mine = s.price === "stromligning" && s.deal;
    const deal = mine ? `<div class="best"><b>${esc(s.deal.name || say(this.lang, "ownDeal"))}</b><br>${esc(s.deal.supplier_name)}${s.deal.monthly ? ` · ${this.t("monthly", { cost: this.money(s.deal.monthly) })}` : ""}<br><small>${this.t("dealOn")}</small></div><button class="btn" type="button" data-act="deal" style="margin-top:8px">${this.t("changeDeal")}</button>` : this.danish ? `<button class="btn go" type="button" data-act="deal">🇩🇰 ${this.t("findDeal")}</button><br><small>${this.t("dealHint")}</small>` : "";
    this.open(`${this.head(this.t("settings"))}<form>${deal}
      <label>${this.t("source")}<select name="price">${this.options([["", say(this.lang, "choose")], ...sources], s.price)}</select></label><small>${this.t(sources.length ? "sourceHint" : "noSources")}</small>
      <details ${mine ? "hidden" : ""} ${s.tomorrow ? "open" : ""}><summary>${this.t("tomorrowSource")}</summary><label>${this.t("tomorrowSource")}<select name="tomorrow">${this.options([["", say(this.lang, "same")], ...sources.filter(([id]) => !id.startsWith("nordpool:") && id !== "stromligning")], s.tomorrow)}</select></label><small>${this.t("tomorrowHint")}</small></details>
      <details ${mine ? "hidden" : ""} ${s.vat || s.extra || s.tariffs.length ? "open" : ""}><summary>${this.t("onTop")}</summary><small>${this.t("onTopHint")}</small>
        <div class="two">${this.field("vat", s.vat ? this.plain(s.vat) : "", 'inputmode="decimal"')}${this.field("extra", s.extra ? this.plain(s.extra, 4) : "", 'inputmode="decimal"')}</div>
        <h3>${this.t("tariffs")}</h3><div id="tariffs">${s.tariffs.map((t) => this.tariff(t)).join("")}</div><button class="btn" type="button" data-act="add-tariff" style="margin-top:8px">＋ ${this.t("addTariff")}</button></details>
      <h3>${this.t("phones")}</h3>${phones.map((p) => `<label class="check"><input type="checkbox" name="phone" value="${esc(p)}" ${s.phones.includes(p) ? "checked" : ""}>${esc(p.replace("mobile_app_", "").replaceAll("_", " "))}</label>`).join("") || `<p class="sub">${this.t("noPhones")}</p>`}
      <label>${this.t("morning")}<select name="morning">${this.options([["", say(this.lang, "never")], ...hours], s.morning === null ? "" : String(s.morning))}</select></label>
      <p class="err" role="alert"></p><div class="acts"><button class="btn go">${this.t("save")}</button><button class="btn" type="button" data-act="test">${this.t("test")}</button></div></form>
      <h3>${this.t("backup")}</h3><button class="btn" data-act="backup">💾 ${this.t("backupOpen")}</button>`);
    this.onSave = async (data) => {
      if (await this.saveSettings(data)) this.dialog.close();
    };
  }

  // --- dansk elaftale ---

  async dealForm() {
    this.open(`${this.head(`🇩🇰 ${this.t("findDeal")}`)}<p>${this.t("finding")}</p><p class="err" role="status"></p>`);
    const box = this.dialog.querySelector(".box");
    const answer = await this.do("grids");
    if (!box.isConnected || !this.dialog.open) return;
    if (!answer) {
      box.querySelector("p").textContent = "";
      return;
    }
    const old = this.data.settings.deal;
    const chosen = answer.found || (old && old.supplier) || "";
    this.open(`${this.head(`🇩🇰 ${this.t("findDeal")}`)}<form>
      <label>${this.t("gridFirm")}<select name="supplier" required>${this.options([["", say(this.lang, "choose")], ...answer.grids.map((g) => [g.id, g.name])], chosen)}</select></label>
      <small id="place">${this.t(answer.found ? "foundHome" : "notFound")}</small>
      <details ${answer.found ? "" : "open"}><summary>${this.t("byAddress")}</summary>
        <label>${this.t("address")}<input id="address" type="search" maxlength="120" autocomplete="street-address"></label>
        <div class="acts"><button class="btn" type="button" data-act="find-address">${this.t("searchIt")}</button></div><div id="hits"></div><small>${this.t("addressHint")}</small></details>
      <label>${this.t("firm")}<select name="company" required></select></label>
      <label id="product">${this.t("product")}<select name="product"></select></label>
      <div id="own">${this.field("own", old && old.own ? old.own : "", 'inputmode="decimal"')}<small>${this.t("ownHint")}</small></div>
      <div id="extra">${this.field("extra", (old && old.extra) || "", 'inputmode="decimal"')}</div>
      <div class="best" id="sum"></div>
      <p class="err" role="alert"></p><div class="acts"><button class="btn go">${this.t("save")}</button><button class="btn" type="button" data-act="close">${this.t("cancel")}</button></div>
      <p>${this.t("credit")} <a href="https://stromligning.dk" target="_blank" rel="noopener">Strømligning</a></p></form>`);
    const form = this.dialog.querySelector("form");
    const f = form.elements;
    let firms = [];
    let area = "";
    const product = () => {
      const firm = firms.find((c) => c.name === f.company.value);
      return firm && firm.products.find((p) => p.id === f.product.value);
    };
    const show = () => {
      const p = product();
      const other = f.company.value === "-";
      const part = (id, on) => (this.dialog.querySelector(id).hidden = !on);
      part("#product", !other && f.company.value);
      part("#own", !!(p && p.ask));
      part("#extra", other);
      part("#sum", !!p);
      f.own.required = !!(p && p.ask);
      if (p) this.dialog.querySelector("#sum").textContent = [p.fixed ? say(this.lang, "fixedPrice") : say(this.lang, "surcharge", { ore: this.num(p.surcharge * 100) }), say(this.lang, "monthly", { cost: this.money(p.monthly) })].join(" · ");
    };
    const products = (id) => {
      const firm = firms.find((c) => c.name === f.company.value);
      f.product.innerHTML = this.options((firm ? firm.products : []).map((p) => [p.id, p.fixed ? p.name : `${p.name} (+${this.num(p.surcharge * 100)} øre)`]), id || "");
      show();
    };
    const load = async () => {
      const grid = answer.grids.find((g) => g.id === f.supplier.value);
      if (!grid || grid.area === area) return show();
      area = grid.area;
      const keep = [f.company.value, f.product.value];
      f.company.innerHTML = this.options([["", say(this.lang, "loading")]], "");
      const found = await this.do("firms", { area: grid.area });
      if (!form.isConnected || area !== grid.area) return undefined;
      if (!found) area = "";
      firms = found ? found.companies : [];
      const mine = old && firms.find((c) => c.products.some((p) => p.id === old.product));
      f.company.innerHTML = this.options([["", say(this.lang, "choose")], ...firms.map((c) => [c.name, c.name]), ["-", say(this.lang, "notListed")]], keep[0] || (mine ? mine.name : old && !old.product ? "-" : ""));
      return products(keep[1] || (old && old.product));
    };
    this.pickGrid = (id) => {
      f.supplier.value = id;
      this.dialog.querySelector("#place").textContent = say(this.lang, "foundAddress");
      load();
    };
    form.addEventListener("change", (e) => {
      if (e.target.name === "supplier") load();
      else if (e.target.name === "company") products();
      else if (e.target.name === "product") show();
    });
    load();
    this.onSave = async (data) => {
      const p = product();
      const grid = answer.grids.find((g) => g.id === data.get("supplier"));
      if (!p && f.company.value !== "-") return;
      const go = form.querySelector(".btn.go");
      go.disabled = true;
      this.note("fetching");
      const deal = { supplier: grid.id, supplier_name: grid.name, product: p ? p.id : "", name: p ? `${f.company.value} - ${p.name}` : "", own: p && p.ask ? data.get("own") : null, monthly: p ? p.monthly : 0, extra: p ? 0 : data.get("extra") };
      const saved = await this.do("deal", { deal });
      if (saved) {
        this.dialog.close();
        this.toast(say(this.lang, "dealSaved"));
      } else go.disabled = false;
    };
  }

  async findAddress(el) {
    const place = this.dialog.querySelector("#hits");
    el.disabled = true;
    this.note();
    const found = await this.do("address", { text: this.dialog.querySelector("#address").value });
    el.disabled = false;
    if (!found || !place.isConnected) return;
    // Et vejnavn uden nummer kan ikke bruges, men viser, at man er på rette vej
    place.innerHTML = found.addresses.map((a) => (a.id ? `<button class="btn" type="button" data-act="address" data-id="${esc(a.id)}" style="display:block;width:100%;margin-top:6px;text-align:left">${esc(a.name)}</button>` : `<p class="sub">${esc(a.name)}: ${this.t("needNumber")}</p>`)).join("") || `<p class="sub">${this.t("noAddress")}</p>`;
  }

  async useAddress(id, el) {
    el.disabled = true;
    const found = await this.do("grids", { address: id });
    if (!el.isConnected) return;
    el.disabled = false;
    if (found && found.found) {
      this.dialog.querySelector("#hits").innerHTML = "";
      this.pickGrid(found.found);
    } else if (found) this.note("e_nogrid");
  }

  saveSettings(data) {
    const all = (name) => data.getAll(name);
    const tariffs = all("t_from").map((from, i) => ({ from, to: all("t_to")[i], price: all("t_price")[i], season: all("t_season")[i] }));
    return this.do("settings", { settings: { price: data.get("price"), tomorrow: data.get("tomorrow"), vat: data.get("vat"), extra: data.get("extra"), tariffs, phones: all("phone"), morning: data.get("morning") } });
  }

  /** Testen gemmer først, så den går til de telefoner, der er sat hak ved. */
  async test(el) {
    if (!(await this.saveSettings(new FormData(el.closest("form"))))) return;
    const answer = await this.do("test");
    const place = this.dialog.querySelector(".err");
    if (answer && place) place.textContent = say(this.lang, "sent", { n: answer.sent });
  }
}

class WattMateCard extends Base {
  setConfig(config) {
    this.config = config || {};
    if (this._hass) this.draw();
  }

  static getStubConfig() {
    return {};
  }

  static getConfigForm() {
    const lang = ((document.querySelector("home-assistant") || {}).hass || {}).language || "en";
    return { schema: [{ name: "title", selector: { text: {} } }], computeLabel: () => TEXT.cardTitle[lang.startsWith("da") ? 0 : 1] };
  }

  getCardSize() {
    return 4;
  }

  draw() {
    if (!this._hass) return;
    const { price, level, machines } = this.data || {};
    const body = this.data && `<div class="top" style="display:flex;align-items:center;gap:8px"><b style="flex:1;font-size:1.3rem">${price === null ? "–" : `${esc(this.money(price))}`} <small>${this.t("perKwh")}</small></b>${level ? `<span class="badge ${level}">${this.t(level)}</span>` : ""}</div>
      ${machines.slice(0, 6).map((m) => `<div class="row"><span class="ico" aria-hidden="true">${KINDS[m.kind][0]}</span><div class="t"><b>${esc(m.name)}</b><small>${this.bestText(m)}</small></div>${this.buttons(m)}</div>`).join("")}`;
    this.main.innerHTML = `<ha-card><h2 style="margin:0 0 6px"><button class="link" data-act="page">⚡ ${esc((this.config || {}).title || "WattMate")}</button></h2>${body || this.t(this.failed ? "off" : "loading")}</ha-card>`;
  }

  act(act, data, el) {
    if (super.act(act, data, el)) return true;
    if (act === "page") {
      history.pushState(null, "", "/wattmate");
      window.dispatchEvent(new CustomEvent("location-changed", { detail: { replace: false } }));
    }
    return true;
  }
}

const register = () => {
  if (customElements.get("wattmate-panel")) return;
  customElements.define("wattmate-panel", WattMatePanel);
  customElements.define("wattmate-card", WattMateCard);
};
// Home Assistant skifter sin liste over elementer ud, mens siden starter. Et kort, der melder sig
// før det, er væk igen ("Konfigurationsfejl"), så vi venter, til siden er klar.
const ready = (left) => {
  if (!customElements.get("home-assistant") && left > 0) setTimeout(ready, 40, left - 1);
  else register();
};
ready(250);
window.customCards = window.customCards || [];
window.customCards.push({ type: "wattmate-card", name: "WattMate", description: "Elprisen nu og den billigste tid til hver maskine / The price now and the cheapest time for each machine", preview: true });
