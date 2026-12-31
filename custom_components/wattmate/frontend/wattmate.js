import { openPlanner } from "./planner.js";
// WattMates side og kort. Al data kommer fra Home Assistant; her bliver det kun vist.
import { dress, follow, lookCss, lookOf, lookTitle, on, openLook, wear } from "./look.js";
import { hubTitle, offerUndo, openHub } from "./hub.js";
import { DESIGNS, LEVELS, PRICE_CSS, SHADES, daysView, priceView } from "./price.js";
import { BEST, KINDS, TEXT, say } from "./text.js";
import { LIVE_CSS, liveForm, liveNumbers, liveView } from "./live.js";
import { COST_CSS, costAdd, costDrop, costSetup, costStep, costView } from "./cost.js";
import { DRIVE_CSS, driveView, tourForm, weekForm } from "./drive.js";
import { USAGE_CSS, compareForm, flowsForm, usageAdd, usageForm, usageView, waterAddress, waterPrice } from "./usage.js";

const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
const PARTS = ["🌙", "🌅", "☕", "☀️", "🌆"]; // nat, morgen, formiddag, eftermiddag, aften
const CSS = `
:host { display: block; color: var(--primary-text-color); font-family: var(--paper-font-body1_-_font-family, Roboto, sans-serif); --wm: #8a5a00; --wm-soft: color-mix(in srgb, var(--wm) 14%, transparent); --line: var(--divider-color, #ddd); --card: var(--ha-card-background, var(--card-background-color, #fff)); }
* { box-sizing: border-box; }
[hidden] { display: none !important; }
button, input, select, textarea { font: inherit; color: inherit; }
button { cursor: pointer; }
:focus-visible { outline: 2px solid var(--wm); outline-offset: 2px; }
.page { min-height: 100vh; background: var(--primary-background-color, #f4f4f4); padding-bottom: 40px; }
header { position: sticky; top: 0; z-index: 2; display: flex; align-items: center; gap: 8px; padding: 10px 12px; padding-top: max(10px, env(safe-area-inset-top)); background: var(--wm); color: var(--on, #fff); }
header h1 { margin: 0; font-size: 1.2rem; flex: 1; min-width: 0; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
@media (max-width: 420px) { header { gap: 0; padding-inline: 6px; } header h1 { font-size: 1.05rem; padding-left: 4px; } }
header button { width: 44px; height: 44px; border: 0; border-radius: 12px; background: transparent; font-size: 1.3rem; }
nav { display: flex; gap: 8px; padding: 12px; max-width: 900px; margin: 0 auto; }
nav button { flex: 1; min-height: 44px; border: 1px solid var(--line); border-radius: 14px; background: var(--card); }
nav button.on { background: var(--wm); border-color: var(--wm); color: var(--on, #fff); font-weight: 600; }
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
.btn.go { background: var(--wm); border-color: var(--wm); color: var(--on, #fff); font-weight: 600; }
.btn.bad { color: color-mix(in srgb, #b3261e 62%, var(--primary-text-color, #222)); }
.btn:disabled { opacity: .5; }
.acts { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 12px; }
.tiles { display: grid; grid-template-columns: repeat(auto-fill, minmax(150px, 1fr)); gap: 8px; }
.tile { padding: 12px; text-align: left; overflow-wrap: anywhere; }
.tile b, .tile small { display: block; }
.tile .late { color: color-mix(in srgb, #b35c00 62%, var(--primary-text-color, #222)); font-weight: 600; }
.cover { padding: 12px; margin: 10px 0; border-radius: 14px; background: var(--wm-soft); line-height: 1.7; }
.cover .warn { color: color-mix(in srgb, #b35c00 62%, var(--primary-text-color, #222)); font-weight: 600; }
.cover .old { opacity: .65; }
.chips { display: flex; flex-wrap: wrap; gap: 6px; margin: 10px 0 0; }
.chips button { min-height: 40px; padding: 4px 12px; border-radius: 20px; border: 1px solid var(--line); background: var(--card); }
.chips button.on { background: var(--wm); border-color: var(--wm); color: var(--on, #fff); }
.pick { max-height: 40vh; overflow-y: auto; margin-top: 8px; padding: 0 10px; border: 1px solid var(--line); border-radius: 12px; }
.pick label.check { border-bottom: 1px solid var(--line); padding: 4px 0; }
.pick label.check:last-child { border: 0; }
.pick span { min-width: 0; overflow-wrap: anywhere; }
.pick small { display: block; }
.file { position: relative; display: inline-flex; align-items: center; margin-top: 10px; color: inherit; font-size: 1rem; }
.file input { position: absolute; inset: 0; width: 100%; height: 100%; min-height: 0; margin: 0; padding: 0; opacity: 0; cursor: pointer; }
.empty { padding: 24px 16px; text-align: center; }
dialog { width: min(560px, 100%); max-width: 100%; max-height: 92%; border: 0; border-radius: 20px; padding: 0; background: var(--card); color: inherit; }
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
.err { min-height: 1.4em; margin: 8px 0 0; color: color-mix(in srgb, #b3261e 62%, var(--primary-text-color, #222)); }
summary { min-height: 44px; display: flex; align-items: center; cursor: pointer; margin-top: 8px; }
summary::before { content: "▸"; margin-right: 8px; }
details[open] > summary::before { content: "▾"; }
#toast { position: fixed; inset: auto; left: 50%; bottom: 88px; transform: translateX(-50%); margin: 0; padding: 12px 18px; border: 0; border-radius: 12px; background: #222; color: #fff; z-index: 9; max-width: 90vw; width: max-content; }
#toast:empty { display: none; }
.now { display: flex; align-items: center; gap: 14px; padding: 16px; border-radius: 16px; border: 1px solid var(--line); background: var(--card); }
.now b { font-size: 1.7rem; display: block; }
.badge { padding: 4px 12px; border-radius: 20px; color: #fff; font-weight: 600; white-space: nowrap; }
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
.when { border: 0; margin: 14px 0 0; padding: 0; display: grid; gap: 8px; }
.when legend { font-weight: 600; padding: 0; margin-bottom: 8px; }
.when label { display: flex; align-items: center; gap: 12px; margin: 0; padding: 10px 12px; min-height: 52px; box-sizing: border-box; border: 2px solid var(--line); border-radius: 12px; cursor: pointer; }
.when label:has(:checked) { border-color: var(--wm); background: var(--wm-soft); }
.when input[type=radio] { width: 22px; height: 22px; margin: 0; flex: none; }
.when input[type=time] { width: auto; margin: 0; }
.when span { flex: 1; min-width: 0; }
.when small { display: block; }
#other { margin-top: 6px; } #other[hidden], #parts:empty { display: none; } #parts { display: grid; gap: 8px; }
.when summary { min-height: 44px; display: flex; align-items: center; font-weight: 600; cursor: pointer; }
.times { display: grid; grid-template-columns: repeat(auto-fill, minmax(92px, 1fr)); gap: 8px; }
.times button { min-height: 52px; padding: 6px 8px; border: 2px solid var(--line); border-radius: 12px; background: none; color: inherit; font: inherit; text-align: center; cursor: pointer; }
.times button[aria-pressed=true] { border-color: var(--wm); background: var(--wm-soft); }
.times i { display: inline-block; width: 10px; height: 10px; margin-right: 5px; border-radius: 50%; }
.quick { flex-basis: 100%; margin-top: 10px; }
.quick .grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(135px, 1fr)); gap: 8px; margin-top: 10px; }
.quick .grid button { display: grid; align-content: center; gap: 2px; min-height: 62px; padding: 8px 12px; border: 1px solid var(--line); border-radius: 14px; background: var(--card); text-align: left; }
.quick .grid .go { grid-column: 1 / -1; background: var(--wm); border-color: var(--wm); color: var(--on, #fff); }
.quick .grid .go * { color: inherit; } .quick .grid .go b { font-size: 1.1rem; }
.quick .grid button:disabled { opacity: .5; cursor: default; }
.quick label { margin-top: 0; }
.prog { display: grid; grid-template-columns: 1fr auto 44px; gap: 10px; align-items: center; padding: 10px 0; border-bottom: 1px solid var(--line); font-variant-numeric: tabular-nums; }
.prog:last-child { border: 0; } .prog b, .prog small { display: block; } .prog div + div { text-align: right; }
.shade { display: grid; grid-template-columns: 52px 1fr; gap: 0 12px; align-items: center; padding: 12px 0; border-bottom: 1px solid var(--line); }
.shade input[type=color] { width: 52px; height: 52px; padding: 3px; border: 1px solid var(--line); border-radius: 12px; background: none; cursor: pointer; }
.shade label { margin: 0; }
.state { margin-top: 14px; padding: 10px 12px; border-radius: 12px; background: var(--wm-soft); line-height: 1.5; }
.state.no { border-left: 5px solid #c77700; background: color-mix(in srgb, #c77700 14%, transparent); }
.bar { height: 8px; margin: 8px 0 2px; border-radius: 4px; background: var(--line); overflow: hidden; }
.bar i { display: block; height: 100%; background: var(--wm); }
.odd { margin-top: 10px; padding: 10px 12px; border-radius: 12px; border-left: 5px solid #c77700; background: color-mix(in srgb, #c77700 14%, transparent); line-height: 1.5; }
.best { margin-top: 10px; padding: 10px 12px; border-radius: 12px; background: var(--wm-soft); line-height: 1.6; }
.tariff { display: grid; grid-template-columns: 1fr 1fr 44px; gap: 0 8px; align-items: end; padding-bottom: 10px; border-bottom: 1px solid var(--line); }
.tariff .x { grid-column: 3; grid-row: 1; }
.row .t small b { display: inline; }
.row .x { width: auto; min-width: 44px; color: color-mix(in srgb, #b3261e 62%, var(--primary-text-color, #222)); }
.pill { display: inline-flex; align-items: center; gap: 10px; min-height: 44px; max-width: 100%; padding: 0 16px; border: 0; border-radius: 22px; background: var(--pill, rgba(27,24,22,.86)); color: var(--pill-ink, #f6efe3); font-weight: 600; white-space: nowrap; overflow: hidden; font-variant-numeric: tabular-nums; }
.pill i { width: 12px; height: 12px; border-radius: 50%; flex: none; box-shadow: 0 0 0 2px #ffffff59; }
.pill span + span { padding-left: 10px; border-left: 1px solid #ffffff40; }
.pill small { color: inherit; opacity: .8; font-weight: 400; }
.page.plain { min-height: 0; padding: 0; background: none; margin-top: 12px; }
ha-card { padding: 14px; }
ha-card .row { border: 0; padding: 8px 0; margin: 0; border-radius: 0; }
`;

/** Fælles for siden og kortet: forbindelsen, teksterne og knapperne. */
class Base extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this.shadowRoot.innerHTML = `<style>${CSS}${PRICE_CSS}${USAGE_CSS}${LIVE_CSS}${COST_CSS}${DRIVE_CSS}${lookCss("--wm")}</style><div id="main"></div><dialog></dialog><div id="toast" role="status" popover="manual"></div>`;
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
    this.shadowRoot.addEventListener("change", (e) => {
      const id = e.target.dataset.program;
      if (!id) return;
      this.chosen[id] = { program: e.target.value, quick: null, focus: true };
      this.reprice(id);
      this.again();
    });
    this.shadowRoot.addEventListener("toggle", (e) => {
      if ("hours" in e.target.dataset) this.allHours = e.target.open;
      if ("split" in e.target.dataset) this.split = e.target.open;
    }, true);
    this.dialog.addEventListener("close", () => {
      this.view = null;
      this.onSave = null;
    });
  }

  chosen = {}; // programmer valgt på kortene: {maskine: {program, quick}}
  busy = new Set(); // maskiner, der er ved at blive sat i gang

  /** Husets egne farver til elprisen. Et kort med sit eget valg beholder det. */
  paint() {
    const { colors = [] } = (this.data && this.data.settings) || {};
    const own = !(this.config && this.config.levels) && colors.length === 3;
    ["cheap", "normal", "dear"].forEach((key, i) => {
      const set = (name, value) => (own ? this.style.setProperty(name, value) : this.style.removeProperty(name));
      set(`--${key}`, colors[i]);
      set(`--${key}-on`, own && on(colors[i]));
    });
  }

  set hass(hass) {
    const first = !this._hass;
    const house = this.data && this.data.house;
    const moved = !first && house && this._hass.states[house] !== hass.states[house];
    this._hass = hass;
    if (first) this.connect();
    else if (moved) this.power();
    this.liveTick();
  }

  liveTick() {} // kun siden har målerne

  get hass() {
    return this._hass;
  }

  connectedCallback() {
    this.connect();
  }

  disconnectedCallback() {
    if (this.link) this.link.removeEventListener("ready", this.reopen);
    this.link = null;
    this.hangUp();
  }

  hangUp() {
    clearTimeout(this.retry);
    if (this.stop) this.stop.then((stop) => stop()).catch(() => {});
    this.stop = null;
  }

  /** Efter en genstart er Home Assistant klar, før WattMate er det. Derfor åbner siden selv igen. */
  reopen = () => {
    this.hangUp();
    this.connect();
  };

  connect() {
    if (!this._hass || !this.isConnected || this.stop) return;
    wear(this, "wattmate", this._hass, (look) => this.dress(look));
    this.draw();
    if (!this.link) {
      this.link = this._hass.connection;
      this.link.addEventListener("ready", this.reopen);
    }
    const stop = (this.stop = follow(this.link, (data) => {
      this.data = data;
      this.paint();
      for (const id of Object.keys(this.chosen)) this.reprice(id);
      this.draw();
      if (this.view) this.view();
    }, { type: "wattmate/subscribe" }));
    stop.catch(() => {
      if (this.stop !== stop) return; // en nyere er i gang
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

  /** Tæller CO₂ med? Uden en prognose er det den billigste tid, der bliver valgt. */
  get green() {
    return this.data && typeof this.data.co2 === "number" ? this.data.settings.green : "";
  }

  t(key, values) {
    const best = BEST[this.green][this.lang];
    return esc(say(this.lang, key, { best, Best: best[0].toUpperCase() + best.slice(1), ...values }));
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

  /** "i dag", "i morgen" eller en dato */
  dayOf(iso) {
    const day = (d) => d.toLocaleDateString("sv", this.zone());
    const [at, now] = [new Date(iso), new Date()];
    if (day(at) === day(now)) return say(this.lang, "today");
    return day(at) === day(new Date(now.getTime() + 864e5)) ? say(this.lang, "tomorrow").toLowerCase() : at.toLocaleDateString(this._hass.language || "en", { day: "numeric", month: "short", ...this.zone() });
  }

  /** "3. nov. 2026" */
  date(iso) {
    return new Date(iso).toLocaleDateString(this._hass.language || "en", { day: "numeric", month: "short", year: "numeric", ...this.zone() });
  }

  /** Hjemmets tidszone, også når telefonen er på rejse. */
  zone() {
    const zone = this._hass.config && this._hass.config.time_zone;
    return zone ? { timeZone: zone } : {};
  }

  clock(iso) {
    return new Date(iso).toLocaleTimeString(this._hass.language || "en", { hour: "2-digit", minute: "2-digit", ...this.zone() });
  }

  /** "02:30" til et tidsfelt, uanset sprog. */
  clock24(iso) {
    return new Date(iso).toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit", hourCycle: "h23", ...this.zone() });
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
    if (el.showPopover && this.isConnected) {
      // Øverst, også over et åbent vindue
      if (el.matches(":popover-open")) el.hidePopover();
      el.showPopover();
    }
    el.textContent = text;
    clearTimeout(this.toasting);
    this.toasting = setTimeout(() => {
      el.textContent = "";
      if (el.hidePopover && el.matches(":popover-open")) el.hidePopover();
    }, 3500);
  }

  problem(err) {
    const code = `e_${(err && err.code) || "failed"}`;
    return say(this.lang, TEXT[code] ? code : "e_failed");
  }

  async do(action, data = {}) {
    try {
      const answer = (await this._hass.connection.sendMessagePromise({ type: "wattmate/do", action, data })) || {};
      if (answer.undo) offerUndo(this._hass, "wattmate", answer.undo);
      return answer;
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
    if (!this.dialog.open && this.isConnected) this.dialog.showModal(); // siden kan være forladt imens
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

  /** Programmets navn, som Home Assistant selv kalder det. */
  program(m, id) {
    const state = m.control && this._hass.states[m.control.names];
    const name = state && this._hass.formatEntityState ? this._hass.formatEntityState(state, id) : "";
    if (name && name !== id) return name;
    const plain = String(id).split("_program_").pop().replaceAll("_", " ");
    return plain.charAt(0).toUpperCase() + plain.slice(1);
  }

  /** Det, maskinen selv fortæller, når den kører eller venter. */
  live(m) {
    const c = m.control;
    if (!c || !["run", "pause", "delayedstart"].includes(c.state) || (m.run && !c.finish)) return "";
    const name = c.program ? ` · ${esc(this.program(m, c.program))}` : "";
    if (c.state === "delayedstart") {
      const start = (m.plan && m.plan.own && m.plan.start) || c.starts;
      const end = m.plan && m.plan.own && (!m.plan.program || m.plan.program === c.program) ? m.ends : "";
      return `⏰ <b>${start ? this.t("planAuto", { time: this.time(start) }) : this.t("waiting")}</b>${name}${end ? `<br><small>${this.t("doneAt", { time: this.time(end) })}</small>` : ""}`;
    }
    return `${c.state === "pause" ? "⏸️" : "🔄"} <b>${this.t(c.state === "pause" ? "paused" : "running")}</b>${name}${c.finish ? `<br>${this.t("doneAt", { time: this.time(c.finish) })}` : ""}
      ${c.progress === null ? "" : `<div class="bar" role="progressbar" aria-label="${this.t("running")}" aria-valuemin="0" aria-valuemax="100" aria-valuenow="${c.progress}"><i style="width:${c.progress}%"></i></div><small>${c.progress} %</small>`}`;
  }

  /** Mangler den noget, så sig det, før den bliver sat i gang. */
  low(m) {
    return m.control ? m.control.low.map((k) => `<p class="sub">🧂 ${this.t(k === "salt" ? "low_salt" : "low_rinse")}</p>`).join("") : "";
  }

  /** "3 t 15 min" til maskiner, hvor man selv stiller en udskudt start. */
  delay(m) {
    if (m.starter || m.plan || m.run || !m.best) return "";
    const minutes = Math.round((new Date(m.best.start) - Date.now()) / 6e4);
    if (minutes < 30) return "";
    const left = (n) => this.hours(Math.max(1, Math.round(n)) / 60);
    return `<br><small>${this.t("delayHint", { start: left(minutes), end: left((new Date(m.best.end) - Date.now()) / 6e4) })}</small>`;
  }

  hours(n) {
    const minutes = Math.round(n * 60);
    const h = Math.floor(minutes / 60);
    return [h && `${h} ${say(this.lang, "h")}`, minutes % 60 && `${minutes % 60} min`].filter(Boolean).join(" ") || "0 min";
  }

  /** Er det lige så godt at starte nu? Tæller CO₂ med, er det tiden, der afgør det. */
  isNow(best, now) {
    if (!best || now === null) return false;
    return this.green ? new Date(best.start) - new Date(this.data.now) < 9e5 : now <= best.cost + 0.005;
  }

  grams(n) {
    return n >= 1000 ? `${this.num(n / 1000, 1)} kg` : `${this.num(n, 0)} g`;
  }

  /** " · 🌿 120 g CO₂ mindre end nu" */
  co2(best, now) {
    if (!best || typeof best.co2 !== "number") return "";
    const less = typeof now === "number" ? now - best.co2 : 0;
    return ` · 🌿 ${less >= 10 ? this.t("co2Less", { n: this.grams(less) }) : this.t("co2", { n: this.grams(best.co2) })}`;
  }

  /** Den bedste tid i ord. Er det lige så billigt nu, så sig det. */
  bestText(m) {
    const live = this.live(m);
    if (live) return live;
    if (m.run) return `🔄 ${this.t("running")} · ${esc(this.num(m.run.kwh))} kWh${m.run.cost === null ? "" : ` · ${esc(this.money(m.run.cost))}`}`;
    if (m.plan) return `⏰ ${this.t(m.plan.auto ? "planAuto" : "planTell", { time: this.time(m.plan.start) })}${m.planned === null ? "" : ` · ${esc(this.money(m.planned))}`}`;
    if (!m.best) return this.t("noBest");
    if (this.isNow(m.best, m.now) && !m.quiet && m.ready === null) return `✅ <b>${this.t("nowBest")}</b> · ${esc(this.money(m.now))}`;
    const save = m.now === null ? 0 : m.now - m.best.cost;
    return `⚡ <b>${this.t("bestAt", { time: this.time(m.best.start) })}</b><br>${esc(this.money(m.best.cost))}${save >= 0.01 ? ` · ${this.t("cheaper", { cost: this.money(save) })}` : ""}${this.co2(m.best, m.co2)}${m.best.sun >= 0.05 ? ` · ☀️ ${this.t("ownSun", { n: Math.round(m.best.sun * 100) })}` : ""}${m.level === null || !m.battery ? "" : `<br><small>🔋 ${this.t("levelTo", { now: Math.round(m.level), to: m.target })}</small>`}${this.delay(m)}`;
  }

  act(act, { id }, el) {
    if (act === "close") this.dialog.close();
    else if (act === "cancel") this.do("cancel", { id });
    else if (act === "started") this.do("started", { id }).then((ok) => ok && this.toast(say(this.lang, "noted")));
    else if (act === "plan") this.planForm(id);
    else if (act === "quick") this.startAt(id, el.dataset.start);
    else if (act === "favourite") this.favourite(id, el.dataset.programId);
    else if (act === "compare") this.compare(id);
    else if (act === "shades") this.shades();
    else if (act === "auto-shades") {
      this.do("settings", { settings: { colors: [], cheap_to: "", dear_from: "" } }).then((ok) => ok && this.dialog.close());
    }
    else if (act === "stop") {
      if (this.armed(el)) this.do("stop", { id }).then((ok) => ok && this.toast(say(this.lang, "stopped")));
    } else if (act === "silent") this.do("silent", { id, on: el.dataset.on === "1" }).then((ok) => ok && this.toast(say(this.lang, "noted")));
    else if (act === "calm") this.do("calm", { id });
    else if (act === "fixmate") this.go("/fixmate");
    else if (act === "look") this.looks();
    else if (act === "cost") costView(this);
    else if (act === "cost-step") costStep(this, id, el.dataset.n);
    else if (act === "cost-drop" && this.armed(el)) costDrop(this, id);
    else if (act === "cost-add") costAdd(this);
    else if (act === "cost-setup") costSetup(this);
    else if (act === "tour") tourForm(this, id);
    else if (act === "tour-off") this.do("tour", { id }).then((ok) => ok && this.dialog.close());
    else if (act === "rush") this.do("rush", { id, on: el.dataset.on === "1" });
    else if (act === "house") this.do("settings", { settings: { house: id } });
    else if (act === "hour") {
      this.picked = id;
      this.again();
      const bar = this.shadowRoot.querySelector(`.bars [data-id="${id}"]`);
      if (bar) bar.focus();
    }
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

  /** Kan den sættes i gang lige nu, så vis tiderne som knapper. */
  idle(m) {
    return !!(m.starter && m.quick && !m.plan && !m.run && !["run", "pause", "delayedstart", "aborting"].includes(m.control.state));
  }

  /** Det program, maskinen starter med. */
  programOf(m) {
    const own = this.chosen[m.id];
    return (own && own.program) || m.program || m.control.program || "";
  }

  /** Ét tryk: nu, når det er billigst, eller på et af de gode tidspunkter. Prisen står på knappen. */
  quick(m) {
    const { programs, state, remote } = m.control;
    const program = this.programOf(m);
    const own = this.chosen[m.id];
    const { now, best, parts, co2 } = own ? own.quick || { now: null, best: null, parts: [] } : m.quick;
    const waits = this.busy.has(m.id);
    const wrong = state === null ? "e_offline" : remote === false ? "e_remote" : "";
    const off = waits || wrong || (own && !own.quick) ? "disabled" : "";
    const bestNow = this.isNow(best, now);
    const price = (n) => (n === null ? "" : `<small>${esc(this.money(n))}</small>`);
    const button = (start, title, sub, cls = "") => `<button class="${cls}" data-act="quick" data-id="${esc(m.id)}" data-start="${esc(start)}" ${off}><b>${title}</b>${sub}</button>`;
    const main = bestNow ? button("", `▶️ ${this.t("startNow")}`, `<span>${this.t("nowBest")} · ${esc(this.money(now))}</span>`, "go") : best ? button(best.start, `⚡ ${this.t("startAt", { time: this.time(best.start) })}`, `<span>${this.t("theBest")} · ${esc(this.money(best.cost))}${now !== null && now - best.cost >= 0.01 ? ` · ${this.t("cheaper", { cost: this.money(now - best.cost) })}` : ""}${this.co2(best, co2)}</span>`, "go") : "";
    return `<div class="quick">${programs.length ? `<label>${this.t("program")}<select data-program="${esc(m.id)}" ${waits ? "disabled" : ""}>${programs.map((p) => `<option value="${esc(p)}" ${p === program ? "selected" : ""}>${esc(this.programLine(m, p))}</option>`).join("")}</select></label>
      <div class="acts">${program ? this.star(m, program) : ""}<button class="btn" data-act="compare" data-id="${esc(m.id)}">📊 ${this.t("compare")}</button></div>` : ""}
      ${waits || wrong ? `<div class="state ${wrong && !waits ? "no" : ""}" role="status">${this.t(waits ? "starting_now" : wrong)}</div>` : ""}
      <div class="grid">${main}${bestNow ? "" : button("", `▶️ ${this.t("startNow")}`, price(now))}${parts.map((x) => button(x.start, `${PARTS[x.part]} ${this.t("startClock", { clock: this.clock(x.start) })}`, `<small>${esc(this.dayOf(x.start))} · ${esc(this.money(x.cost))}</small>`)).join("")}
        <button data-act="plan" data-id="${esc(m.id)}"><b>🕒 ${this.t("otherTime")}</b></button></div></div>`;
  }

  /** "★ Eco 50 °C · 0,75 kWh" */
  programLine(m, p) {
    const use = (m.guide || {})[p];
    return `${m.program === p ? "★ " : ""}${this.program(m, p)}${use ? ` · ${use.measured ? "" : "ca. "}${this.num(use.kwh)} kWh` : ""}`;
  }

  /** Favoritten er det program, der altid bliver brugt. */
  star(m, program, short = false) {
    const mine = m.program === program;
    const text = this.t(mine ? "isFavourite" : "makeFavourite");
    return `<button class="${short ? "x" : "btn"}" type="button" data-act="favourite" data-id="${esc(m.id)}" data-program-id="${esc(mine ? "" : program)}" aria-pressed="${mine}" ${short ? `aria-label="${text}: ${esc(this.program(m, program))}" title="${text}"` : ""}>${mine ? "★" : "☆"}${short ? "" : ` ${text}`}</button>`;
  }

  async favourite(id, program) {
    if (!(await this.do("favourite", { id, program }))) return;
    delete this.chosen[id];
    this.again();
    this.toast(program ? say(this.lang, "favouriteSet", { name: this.program(this.machine(id), program) }) : say(this.lang, "favouriteOff"));
  }

  /** Hvilken maskine det er, og hvor skønnet kommer fra. */
  modelText(m) {
    const { maker = "", model = "" } = m.control || {};
    const name = [maker, model].filter(Boolean).join(" ");
    const text = m.label ? this.t("fromLabel", { kwh: this.num(m.label, 1) }) : m.sheet ? this.t("fromSheet", { kwh: this.num(m.sheet.kwh, 3) }) : this.t("fromTypical");
    return `<p class="sub">${name ? `<b>${esc(name)}</b><br>` : ""}${text}</p>`;
  }

  /** Alle programmer side om side: tid, strøm og pris. */
  async compare(id) {
    const m = this.machine(id);
    const found = m && (await this.do("programs", { id }));
    if (!found) return;
    const show = () => {
      const now = this.machine(id);
      if (!now) return this.dialog.close();
      const price = (n) => (n === null ? "–" : esc(this.money(n)));
      const rows = [...found.programs].sort((a, b) => a.kwh - b.kwh);
      return this.open(`${this.head(`📊 ${esc(now.name)}`)}${this.modelText(now)}
        <div class="eat">${rows.map((r) => `<div class="prog"><div><b>${esc(this.program(now, r.program))}</b><small>${esc(this.hours(r.hours))} · ${r.measured ? "" : "ca. "}${esc(this.num(r.kwh))} kWh · ${this.t(r.measured ? "measured" : "estimated")}</small></div><div><b>${price(r.best)}</b><small>${this.t("priceNowIs", { cost: r.now === null ? "–" : this.money(r.now) })}</small></div>${this.star(now, r.program, true)}</div>`).join("")}</div>
        <p class="sub">${this.t("compareHint")}</p><p class="err" role="alert"></p>`, show);
    };
    show();
  }

  async startAt(id, start) {
    const m = this.machine(id);
    if (!m || this.busy.has(id)) return;
    this.busy.add(id);
    this.again();
    const answer = await this.do("run", { id, program: this.programOf(m), ...(start && { start }) });
    this.busy.delete(id);
    if (answer) delete this.chosen[id];
    this.again();
    if (answer) this.toast(answer.start ? say(this.lang, "willStart", { time: this.time(answer.start) }) : say(this.lang, "itRuns"));
  }

  /** Et andet program har andre priser. */
  async reprice(id) {
    const own = this.chosen[id];
    const m = this.machine(id);
    if (!m || !this.idle(m)) {
      delete this.chosen[id];
      return;
    }
    const found = await this.do("offer", { id, program: own.program, ready: this.input(m.ready) });
    if (!found || this.chosen[id] !== own) return;
    own.quick = found;
    this.again();
    const el = this.shadowRoot.querySelector(`[data-program="${id}"]`);
    if (el && own.focus) el.focus();
    own.focus = false;
  }

  /** Farverne og grænserne for elprisen. De gælder for hele huset. */
  shades() {
    const s = this.data.settings;
    const look = getComputedStyle(this);
    const shade = (key, i) => (s.colors[i] || look.getPropertyValue(`--${key}`).trim() || SHADES[i]);
    const row = (key, i, more) => `<div class="shade"><input type="color" name="c_${key}" value="${esc(shade(key, i))}" aria-label="${this.t("shadeOf", { name: say(this.lang, key) })}"><div>${more}</div></div>`;
    const limit = (name, key) => `<label>${this.t(key)}<input name="${name}" inputmode="decimal" placeholder="${this.t("byItself")}" value="${s[name] === null ? "" : this.plain(s[name])}"></label>`;
    this.open(`${this.head(`🎨 ${this.t("shades")}`)}<form><p class="sub">${this.t("shadesHint")}</p>
      ${row("cheap", 0, limit("cheap_to", "cheapTo"))}${row("normal", 1, `<b>${this.t("normal")}</b><br><small>${this.t("between")}</small>`)}${row("dear", 2, limit("dear_from", "dearFrom"))}
      <p class="sub">${this.t("limitsHint")}</p>
      <p class="err" role="alert"></p><div class="acts"><button class="btn go">${this.t("save")}</button><button class="btn" type="button" data-act="auto-shades">${this.t("resetShades")}</button></div></form>`);
    const before = ["cheap", "normal", "dear"].map(shade);
    this.onSave = async (data) => {
      const colors = ["cheap", "normal", "dear"].map((key) => data.get(`c_${key}`));
      // Er farverne ikke rørt, så følger de stadig udseendet
      const same = !s.colors.length && colors.every((c, i) => c.toLowerCase() === before[i].toLowerCase());
      if (await this.do("settings", { settings: { colors: same ? [] : colors, cheap_to: data.get("cheap_to"), dear_from: data.get("dear_from") } })) this.dialog.close();
    };
  }

  buttons(m) {
    if (m.charge && !m.plan) return driveView(this, m);
    if (this.idle(m)) return this.quick(m);
    const state = m.control && m.control.state;
    if (["run", "pause"].includes(state) && m.control.stop) {
      const silent = (on) => `<button class="btn" data-act="silent" data-on="${on}" data-id="${esc(m.id)}">${on ? "🔇" : "🔊"} ${this.t(on ? "silentOn" : "silentOff")}</button>`;
      return `<div class="acts">${m.control.silent && state === "run" ? silent(1) + silent(0) : ""}<button class="btn bad" data-act="stop" data-id="${esc(m.id)}">⏹️ ${this.t("stop")}</button></div>`;
    }
    if (state === "delayedstart") return m.control.stop ? `<div class="acts"><button class="btn bad" data-act="stop" data-id="${esc(m.id)}">${this.t("cancelStart")}</button></div>` : "";
    if (m.run) return "";
    const plan = m.plan ? `<button class="btn" data-act="cancel" data-id="${esc(m.id)}">${this.t("cancelPlan")}</button>` : m.starter || m.best ? `<button class="btn go" data-act="plan" data-id="${esc(m.id)}">${m.starter ? `▶️ ${this.t("startDots")}` : `🔔 ${this.t("tellMe")}`}</button>` : "";
    const started = m.meter || m.starter ? "" : `<button class="btn" data-act="started" data-id="${esc(m.id)}">${this.t("startedNow")}</button>`;
    return plan || started ? `<div class="acts">${plan}${started}</div>` : "";
  }

  /** Program, hvornår og færdig senest. Det samme for alle mærker, og også når man selv starter den. */
  planForm(id) {
    const m = this.machine(id);
    if (!m) return;
    const c = m.control;
    const programs = c ? c.programs : [];
    const mine = this.chosen[id] && this.chosen[id].program;
    const chosen = programs.includes(mine) ? mine : programs.includes(m.program) ? m.program : c && programs.includes(c.program) ? c.program : programs[0];
    const ready = m.ready === null ? "" : this.input(m.ready);
    const opt = (value, icon, key, more = "") => `<label><input type="radio" name="when" value="${value}"><span><b>${icon} ${this.t(key)}</b><small id="w_${value}"></small></span>${more}</label>`;
    this.open(`${this.head(`${KINDS[m.kind][0]} ${esc(m.name)}`)}<form>
      ${programs.length ? `<label>${this.t("program")}<select name="program">${programs.map((p) => `<option value="${esc(p)}" ${p === chosen ? "selected" : ""}>${esc(this.program(m, p))}</option>`).join("")}</select></label>` : ""}
      <label>${this.t("ready")}<input name="ready" type="time" value="${ready}"></label><small>${this.t("readyHint")}</small>
      <fieldset class="when"><legend>${this.t("whenStart")}</legend>
        ${opt("best", "⚡", "whenBest")}${c ? opt("now", "▶️", "whenNow") : ""}
        <b id="other" hidden>${this.t("otherTimes")}</b><div id="parts"></div>
        ${opt("at", "🕒", "whenAt", `<input name="at" type="time" aria-label="${this.t("whenAt")}">`)}
        <details id="all" hidden><summary>${this.t("allTimes")}</summary><div class="times"></div></details></fieldset>
      ${c ? `<label class="check"><input type="checkbox" name="tell">🔔 ${this.t("justTell")}</label>` : ""}
      <div id="state" role="status"></div>${c ? `<small>${this.t("startHint")}</small>` : ""}${this.data.settings.phones.length ? "" : `<p class="sub">${this.t("needPhone")}</p>`}
      <p class="err" role="alert"></p><div class="acts"><button class="btn go"></button><button class="btn" type="button" data-act="close">${this.t("cancel")}</button>${this.about ? `<button class="btn" type="button" data-act="about">${this.t("about")}</button>` : ""}</div></form>`);
    const form = this.dialog.querySelector("form");
    const f = form.elements;
    const go = form.querySelector(".btn.go");
    let offer = null;
    let busy = false;
    let asked = 0;
    // Home Assistant skifter formularens egen liste ud, så de runde knapper findes selv
    const radio = (value) => form.querySelector(`[name="when"][value="${value}"]`);
    const pick = () => form.querySelector('[name="when"]:checked').value;
    radio("best").checked = true;
    const tells = () => !c || f.tell.checked;
    const cost = (n) => (n === null ? "" : ` · ${this.money(n)}`);
    const cheaper = (n) => (offer.now !== null && offer.now - n >= 0.01 ? ` · ${say(this.lang, "cheaper", { cost: this.money(offer.now - n) })}` : "");
    const line = (x) => `${this.time(x.start)}${cost(x.cost)}${cheaper(x.cost)} · ${say(this.lang, "doneAt", { time: this.time(x.end) })}`;
    /** Det, der er valgt: start, slut og pris. */
    const picked = () => (pick() === "best" ? offer.best : pick() === "at" ? offer.at : offer.times.find((x) => x.start === pick()));
    /** Den billigste start i hvert tidsrum, og alle tider med pris. */
    const fill = () => {
      const before = pick();
      const names = this.t("parts").split(", ");
      const rows = offer.parts;
      form.querySelector("#other").hidden = !rows.length;
      form.querySelector("#parts").innerHTML = rows.map((x) => `<label><input type="radio" name="when" value="${esc(x.start)}"><span><b>${PARTS[x.part]} ${names[x.part]}</b><small>${esc(line(x))}</small></span></label>`).join("");
      if (!form.querySelector('[name="when"]:checked')) (radio(before) || radio("best")).checked = true;
      const costs = offer.times.map((x) => x.cost);
      const [low, high] = [Math.min(...costs), Math.max(...costs)];
      const level = (n) => (high - low < 0.01 ? "normal" : n <= low + (high - low) / 3 ? "cheap" : n >= high - (high - low) / 3 ? "dear" : "normal");
      form.querySelector("#all").hidden = !costs.length;
      form.querySelector(".times").innerHTML = offer.times.map((x) => `<button type="button" data-at="${this.clock24(x.start)}" title="${this.t(level(x.cost))}"><b>${esc(this.clock(x.start))}</b><small><i class="${level(x.cost)}"></i>${esc(this.money(x.cost))}</small></button>`).join("");
    };
    const show = () => {
      const now = (this.machine(id) || {}).control;
      const place = form.querySelector("#state");
      // Fjernstart kan blive slået til, mens vinduet er åbent
      const wrong = tells() || !now ? "" : now.state === null ? "e_offline" : ["run", "pause", "delayedstart", "aborting"].includes(now.state) ? "e_running" : now.remote === false ? "e_remote" : "";
      const text = wrong ? say(this.lang, wrong) : now && now.remote && !tells() ? say(this.lang, "remoteOn") : "";
      if (place.textContent !== text) place.textContent = text;
      place.className = text ? `state ${wrong ? "no" : ""}` : "";
      const none = offer && pick() !== "now" && !picked();
      for (const el of form.querySelectorAll("[data-at]")) el.setAttribute("aria-pressed", pick() === "at" && el.dataset.at === f.at.value);
      go.disabled = busy || !offer || !!wrong || !!none;
      go.textContent = say(this.lang, busy ? "starting_now" : tells() ? "tellMe" : pick() === "now" ? "startNow" : "planStart");
      if (c) {
        const only = f.tell.checked;
        const first = radio("now");
        first.disabled = only;
        if (only && first.checked) radio("best").checked = true;
      }
      if (!offer) return;
      const put = (key, value) => {
        const el = form.querySelector(`#w_${key}`);
        if (el) el.textContent = value;
      };
      put("best", offer.best ? `${line(offer.best)}${typeof offer.best.co2 === "number" ? ` · 🌿 ${this.grams(offer.best.co2)} CO₂` : ""}` : say(this.lang, "noBest"));
      put("now", `${say(this.lang, "doneAt", { time: this.time(offer.end) })}${cost(offer.now)}`);
      put("at", offer.at ? `${this.time(offer.at.start)}${cost(offer.at.cost)} · ${say(this.lang, "doneAt", { time: this.time(offer.at.end) })}` : say(this.lang, "atHint"));
    };
    const ask = async () => {
      const turn = ++asked;
      const found = await this.do("offer", { id, program: f.program ? f.program.value : "", ready: f.ready.value, at: f.at.value });
      if (turn !== asked || !form.isConnected || !found) return;
      const first = !offer;
      offer = found;
      fill();
      if (first && !offer.best && c) radio("now").checked = true;
      show();
    };
    form.addEventListener("change", (e) => {
      if (e.target.name === "at" && e.target.value) radio("at").checked = true;
      show();
      if (["program", "ready", "at"].includes(e.target.name)) ask();
    });
    form.querySelector(".times").addEventListener("click", (e) => {
      const el = e.target.closest("[data-at]");
      if (!el) return;
      f.at.value = el.dataset.at;
      radio("at").checked = true;
      offer.at = offer.times[[...el.parentNode.children].indexOf(el)];
      show();
    });
    this.view = show;
    show();
    ask();
    this.onSave = async () => {
      if (busy || go.disabled) return;
      const when = pick();
      const data = { id, program: f.program ? f.program.value : "", ...(when === "at" ? { at: f.at.value } : when === "now" ? {} : { start: picked().start }) };
      busy = true;
      form.querySelector(".err").textContent = "";
      show();
      const answer = await this.do(tells() ? "plan" : "run", data);
      busy = false;
      if (form.isConnected) show();
      if (!answer) return;
      if (form.isConnected) this.dialog.close();
      const start = answer.start || (when !== "now" && picked().start);
      this.toast(answer.state === "run" ? say(this.lang, "itRuns") : say(this.lang, tells() ? "willTell" : "willStart", { time: this.time(start) }));
    };
  }

  card(m) {
    const { usual } = m;
    // Tid og forbrug hører til det valgte program
    const { hours, kwh } = this.idle(m) ? (this.chosen[m.id] || {}).quick || m.quick : usual;
    const how = m.meter ? (usual.measured ? say(this.lang, "measuredRuns", { n: usual.measured }) : say(this.lang, "learning")) : say(this.lang, "estimated");
    return `<div class="machine"><div class="top"><span class="ico" aria-hidden="true">${KINDS[m.kind][0]}</span>
        <div class="t"><b>${esc(m.name)}</b><small>${m.meter ? "📟 " : ""}${esc(this.hours(hours))} · ${esc(this.num(kwh))} kWh · ${esc(how)}</small></div>
        ${this.admin && this.edits ? `<button class="x" data-act="edit-machine" data-id="${esc(m.id)}" aria-label="${this.t("editMachine")}">✏️</button>` : ""}</div>
      ${this.odd(m)}${this.low(m)}${this.idle(m) || (m.charge && !m.plan) ? "" : `<div class="best">${this.bestText(m)}</div>`}${this.buttons(m)}</div>`;
  }

  /** Søjler time for time. Et tryk viser prisen, så farven aldrig er det eneste, der siger noget. */
  chart() {
    const rows = this.data.hours;
    if (!rows.length) return `<div class="chart">${this.t(this.data.settings.price === "stromligning" ? "noDealPrices" : "noPrices")}</div>`;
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
      <div class="bars">${bars}</div><div class="axis"><small>${esc(this.clock(rows[0].start))}</small><small>${esc(this.time(rows[rows.length - 1].start))}</small></div>${picked.sun ? `<p style="margin:8px 0 0">☀️ ${this.t("sunHour", { kwh: this.num(picked.sun, 1) })}</p>` : ""}${this.parts(picked)}</div>`;
  }

  /** Hvad den valgte times pris består af. */
  parts(row) {
    if (this.data.settings.price !== "stromligning") return "";
    const link = `<p style="margin:10px 0 0">${this.t("credit")} <a href="https://stromligning.dk" target="_blank" rel="noopener">Strømligning</a></p>`;
    if (!row.parts) return link;
    const lines = Object.entries(row.parts).map(([k, n]) => `<tr><td>${this.t(`p_${k}`)}</td><td>${esc(this.money(n))}</td></tr>`).join("");
    return `<details ${this.split ? "open" : ""} data-split><summary>${this.t("split_price")}</summary><table>${lines}<tr><th>${this.t("p_total")}</th><th>${esc(this.money(row.price))}</th></tr></table><small>${this.t("p_vat")}</small></details>${link}`;
  }

  get admin() {
    return !!(this._hass.user && this._hass.user.is_admin);
  }

  /** Hele husets forbrug i watt, eller null. */
  watts() {
    const state = this.data && this.data.house && this._hass.states[this.data.house];
    const factor = state && { W: 1, kW: 1000, MW: 1e6 }[state.attributes.unit_of_measurement];
    const n = factor ? Number(state.state || NaN) * factor : NaN;
    return Number.isFinite(n) ? n : null;
  }

  wattText() {
    const n = this.watts();
    return n === null ? "–" : `${this.num(Math.round(n), 0)} W`;
  }

  costText() {
    const n = this.watts();
    return n === null || this.data.price === null ? "" : `· ${say(this.lang, "perHour", { cost: this.money((n / 1000) * this.data.price) })}`;
  }

  /** Måleren melder tit. Skift kun tallene, så intet hopper eller mister fokus. */
  power() {
    for (const el of this.shadowRoot.querySelectorAll("[data-watts]")) el.textContent = this.wattText();
    for (const el of this.shadowRoot.querySelectorAll("[data-cost]")) el.textContent = this.costText();
  }

  get look() {
    return lookOf("wattmate");
  }

  dress(look) {
    const own = this.config || {};
    const color = Array.isArray(own.color) ? `#${own.color.map((n) => Number(n).toString(16).padStart(2, "0")).join("")}` : own.color;
    dress(this, { ...look, ...(color ? { color } : {}), ...(this.dark && !look.tone ? { tone: "dark" } : {}) }, "--wm");
    this.dataset.levels = own.levels || look.levels || "";
    this.paint();
    if (this.designed !== look.design) {
      this.designed = look.design;
      if (this._hass) this.draw();
    }
  }

  looks() {
    const n = this.lang;
    const list = (rows) => rows.map(([v, da, en]) => [v, n ? en : da]);
    openLook(this._hass, "wattmate", { accent: "#8a5a00", more: [{ key: "design", label: say(n, "design"), options: list(DESIGNS.map(([k, ...names]) => [k === "bars" ? "" : k, ...names])) }, ...(this.data && this.data.settings.colors.length ? [] : [{ key: "levels", label: say(n, "levels"), options: list(LEVELS) }])] });
  }

  /** Tegn det, der er fremme, igen. */
  again() {
    if (this.dialog.open && this.view) this.view();
    else this.draw();
  }

  /** Minutter efter midnat til et felt med klokkeslæt. */
  input(n) {
    return n === null || n === undefined ? "" : `${String(Math.floor(n / 60)).padStart(2, "0")}:${String(n % 60).padStart(2, "0")}`;
  }
}

class WattMatePanel extends Base {
  tab = "now";
  edits = true;
  usage = null; // brugt strøm, hentet når fanen bliver åbnet, og så hvert femte minut
  usageAt = 0;

  liveData = null; // enheder med en måler. Tallene selv læses direkte fra Home Assistant
  liveAt = 0;
  liveOff = false; // vis også dem, der er slukket

  async loadLive() {
    this.liveAt = Date.now();
    const found = await this.do("live");
    this.liveFailed = !found;
    if (found) this.liveData = found;
    if (this.tab === "live") this.draw();
  }

  /** Målerne kan melde mange gange i sekundet. Én gang i sekundet er nok at se på. */
  liveTick() {
    if (this.tab !== "live" || this.soon) return;
    this.soon = setTimeout(() => {
      this.soon = null;
      if (this.tab === "live" && this.isConnected) liveNumbers(this);
    }, 1000);
  }

  async loadUsage() {
    this.usageAt = Date.now();
    const found = await this.do("usage");
    this.usageFailed = !found;
    if (found) this.usage = found;
    if (this.tab === "usage") this.draw();
  }

  set narrow(value) {
    this._narrow = value;
    if (this._hass) this.draw();
  }

  draw() {
    if (!this._hass) return;
    const body = !this.data ? `<div class="empty">${this.t(this.failed ? "off" : "loading")}</div>` : this.tab === "now" ? this.overview() : this.tab === "usage" ? usageView(this) : this.tab === "live" ? liveView(this) : this.history();
    if (this.data && this.tab === "usage" && Date.now() - this.usageAt > 3e5) this.loadUsage();
    if (this.data && this.tab === "live" && Date.now() - this.liveAt > 3e5) this.loadLive();
    this.main.innerHTML = `<div class="page"><header>
        <button data-act="menu" aria-label="${this.t("menu")}">☰</button><h1>⚡ WattMate</h1>
        <button data-act="planner" ${this.data ? "" : "disabled"} aria-label="${this.lang ? "Energy budget" : "Energibudget"}" title="${this.lang ? "Energy budget" : "Energibudget"}">📋</button>
        <button data-act="hub" aria-label="${esc(hubTitle(this._hass))}" title="${esc(hubTitle(this._hass))}">✨</button>
        <button data-act="look" aria-label="${esc(lookTitle(this._hass))}" title="${esc(lookTitle(this._hass))}">🎨</button>${this.data && this.admin ? `<button data-act="settings" aria-label="${this.t("settings")}">⚙️</button>` : ""}</header>
      <nav>${["now", "live", "usage", "history"].map((k) => `<button class="${this.tab === k ? "on" : ""}" data-act="tab" data-id="${k}" aria-pressed="${this.tab === k}">${this.t(k)}</button>`).join("")}</nav>
      <main>${body}</main></div>`;
    if (this.data && this.tab === "live") liveNumbers(this);
  }

  get danish() {
    const { country, currency } = this._hass.config || {};
    return country ? country === "DK" : currency === "DKK";
  }

  overview() {
    const { machines, settings } = this.data;
    const ask = this.admin ? "" : `<p class="sub">${this.t("askAdmin")}</p>`;
    if (!settings.price) return `<div class="empty"><div class="ico">⚡</div><p>${this.t("noSource")}</p>${ask || `<div class="acts" style="justify-content:center">${this.danish ? `<button class="btn go" data-act="deal">🇩🇰 ${this.t("findDeal")}</button>` : ""}<button class="btn ${this.danish ? "" : "go"}" data-act="settings">${this.t("choosePrice")}</button></div>`}</div>`;
    return `${priceView(this, this.look.design || "bars")}${daysView(this)}<div class="acts"><button class="btn" data-act="cost">💰 ${this.t("k_title")}</button></div>${this.freePower()}${this.battery()}${this.leaks()}${this.dealNews()}${this.suggest()}
      ${this.data.paused ? `<div class="best">🧳 ${this.t("pausedTrip")}</div>` : ""}<h2>${this.t("machines")}</h2>${this.admin ? this.data.found.map((x) => `<div class="machine"><div class="top"><span class="ico" aria-hidden="true">${KINDS[x.kind][0]}</span><div class="t"><b>${esc(x.name)}</b><small>${this.t("foundOwn")}</small></div></div><div class="acts"><button class="btn go" data-act="add-found" data-id="${esc(x.id)}">＋ ${this.t("addThis")}</button></div></div>`).join("") : ""}${machines.map((m) => this.card(m)).join("") || (this.admin && this.data.found.length ? "" : `<div class="empty">${this.t("noMachines")}${ask}</div>`)}
      ${this.admin ? `<div class="acts"><button class="btn go" data-act="new-machine">＋ ${this.t("addMachine")}</button></div>` : ""}`;
  }

  /** Tidsrum, hvor strømmen er næsten gratis. */
  freePower() {
    const rows = this.data.free || [];
    if (!rows.length) return "";
    const line = (r) => `<br>${this.t("freeRow", { from: this.time(r.start), to: this.clock(r.end), low: this.money(r.low) })}`;
    return `<div class="best"><b>🎉 ${this.t(rows.some((r) => r.low < 0) ? "freeBelow" : "freeTitle")}</b>${rows.map(line).join("")}</div>`;
  }

  /** Planen for husbatteriet. Uden et batteri er her ikke noget. */
  battery() {
    const b = this.data.battery;
    if (!b) return "";
    const icon = { charge: "🔋⬆️", use: "🔋⬇️" };
    const rows = b.parts.map((p) => `<div class="row"><span class="ico" aria-hidden="true">${icon[p.what]}</span><div class="t"><b>${this.t(`b_${p.what}`)}</b><small>${this.t("b_line", { from: this.time(p.start), to: this.clock(p.end), kwh: this.num(p.kwh, 1), price: this.money(p.price) })}</small></div></div>`).join("");
    return `<h2>🔋 ${this.t("batt")}${b.level === null ? "" : ` · ${this.t("b_level", { n: this.num(b.level, 0) })}`}</h2>${rows ? `<div class="best"><b>${this.t(`b_${b.now}`)}</b><br>${this.t("b_gain", { cost: this.money(b.gain) })}</div>${rows}` : `<div class="empty">${this.t("b_none")}</div>`}`;
  }

  leaks() {
    return Object.values(this.data.leaks || {}).map((x) => `<div class="best"><b>💧 ${this.t("leak")}</b><br>${this.t("leakText", { n: this.num(x.litres, 0) })}</div>`).join("");
  }

  /** Er aftalen væk fra listen, eller er der nye tariffer? */
  dealNews() {
    const { gone, change } = this.data;
    const lost = gone ? `<div class="best"><b>⚠️ ${this.t("dealGone")}</b><br>${this.t("dealGoneHint")}${this.admin ? `<div class="acts"><button class="btn go" data-act="deals">${this.t("showSame")}</button><button class="btn" data-act="deal">${this.t("changeDeal")}</button></div>` : ""}</div>` : "";
    if (!change) return lost;
    const day = new Date(`${change.day}T12:00:00`).toLocaleDateString(this._hass.language || "en", { day: "numeric", month: "long" });
    const ore = (n) => this.num(n * 100, 1);
    const lines = Object.entries(change.parts).map(([k, [old, now]]) => `<br>${now > old ? "🔺" : "🔻"} ${this.t(`p_${k}`)}: ${this.t("oreChange", { old: ore(old), now: ore(now) })}`).join("");
    return `${lost}<div class="best"><b>${this.t("newRates", { day })}</b>${lines}<br><small>${this.t("newRatesHint")}</small></div>`;
  }

  /** Ligner en måler hele huset, så spørg én gang. */
  suggest() {
    const { guess } = this.data;
    const state = guess && this.admin && this._hass.states[guess];
    if (!state) return "";
    return `<div class="best"><b>${this.t("isHouse")}</b><br>${esc(state.attributes.friendly_name || guess)}: ${esc(state.state)} ${esc(state.attributes.unit_of_measurement)}<div class="acts"><button class="btn go" data-act="house" data-id="${esc(guess)}">${this.t("yesHouse")}</button><button class="btn" data-act="settings">${this.t("otherMeter")}</button><button class="btn" data-act="house" data-id="-">${this.t("noThanks")}</button></div></div>`;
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
    } else if (act === "settings") this.settings();
    else if (act === "live-choose") liveForm(this);
    else if (act === "live-off") {
      this.liveOff = !this.liveOff;
      el.setAttribute("aria-expanded", this.liveOff);
      liveNumbers(this);
    } else if (act === "live-info") this.dispatchEvent(new CustomEvent("hass-more-info", { bubbles: true, composed: true, detail: { entityId: id } }));
    else if (act === "usage-add") usageAdd(this);
    else if (act === "usage-choose") usageForm(this);
    else if (act === "flows") flowsForm(this);
    else if (act === "flow-months") {
      this.openFlows ||= new Set();
      if (!this.openFlows.delete(id)) this.openFlows.add(id);
      this.draw();
    }
    else if (act === "planner") openPlanner(this);
    else if (act === "hub") openHub(this._hass);
    else if (act === "new-machine") this.machineForm({});
    else if (act === "add-found") {
      const x = this.data.found.find((row) => row.id === id);
      if (x) {
        el.disabled = true;
        this.do("machine", { machine: { kind: x.kind, name: x.name, starter: x.id, tell: true } }).then((ok) => (ok ? this.toast(say(this.lang, "added")) : (el.disabled = false)));
      }
    } else if (act === "edit-machine") this.machineForm(this.machine(id));
    else if (act === "test") this.test(el);
    else if (act === "backup") this.backup();
    else if (act === "deal") this.dealForm();
    else if (act === "deals") compareForm(this);
    else if (act === "find-address") this.findAddress(el);
    else if (act === "address") this.useAddress(id, el);
    else if (act === "water-price") waterPrice(this, data.row, id, el);
    else if (act === "water-address") waterAddress(this, data.row, el);
    else if (act === "water-use") this.useWater(data.row, data.n);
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
    const own = this.data.found.map((x) => [x.id, x.name]);
    const isOwn = (id) => String(id || "").startsWith("home_connect:");
    if (isOwn(m.starter) && !own.some(([x]) => x === m.starter)) own.unshift([m.starter, m.name]);
    const starters = this.entities(isOwn(m.starter) ? "" : m.starter, (s) => /^(switch|input_boolean|script|button|input_button)\./.test(s.entity_id));
    const clock = (n) => this.input(n);
    const choosers = this.entities(m.chooser, (s) => /^(select|input_select)\./.test(s.entity_id));
    const triggers = this.entities(m.trigger, (s) => /^(binary_sensor|switch|input_boolean|button|input_button)\./.test(s.entity_id));
    this.open(`${this.head(this.t(isNew ? "addMachine" : "editMachine"))}<form>
      <label>${this.t("kind")}<select name="kind">${this.options(kinds, m.kind || "washer")}</select></label>
      ${this.field("name", m.name, 'maxlength="80" required')}
      <label>📟 ${this.t("meter")}<select name="meter">${this.options([["", say(this.lang, "noMeter")], ...lost], m.meter || "")}<optgroup label="${this.t("byWatts")}">${this.options(watts, m.meter)}</optgroup><optgroup label="${this.t("byKwh")}">${this.options(kwh, m.meter)}</optgroup></select></label>
      <small id="how"></small>
      <div class="two">${this.field("hours", m.hours, 'inputmode="decimal"')}${this.field("kwh", m.kwh, 'inputmode="decimal"')}</div>
      <div id="energy">${isNew ? "" : this.modelText(m)}${this.field("label", m.label ? this.plain(m.label, 1) : "", 'inputmode="decimal"')}<small>${this.t("labelHint")}</small></div>
      <div id="car"><label>🔋 ${this.t("battery")}<select name="battery">${this.options([["", say(this.lang, "none")], ...this.entities(m.battery, (s) => /^(sensor|number|input_number)\./.test(s.entity_id) && unit(s) === "%")], m.battery || "")}</select></label><small>${this.t("batteryHint")}</small>
        <div class="two">${this.field("size", m.size ? this.plain(m.size) : "", 'inputmode="decimal"')}${this.field("power", m.power ? this.plain(m.power) : "", 'inputmode="decimal"')}</div>
        ${this.field("target", this.plain(m.target || 80, 0), 'type="number" min="10" max="100"')}${weekForm(this, m)}</div>
      <details ${m.ready !== null && m.ready !== undefined || m.quiet ? "open" : ""}><summary>${this.t("when")}</summary>
        ${this.field("ready", clock(m.ready), 'type="time"')}
        <div class="two">${this.field("quiet_from", m.quiet ? clock(m.quiet[0]) : "", 'type="time"')}${this.field("quiet_to", m.quiet ? clock(m.quiet[1]) : "", 'type="time"')}</div></details>
      <details ${m.starter ? "open" : ""}><summary>${this.t("starting")}</summary>
        <label>${this.t("starter")}<select name="starter">${this.options([["", say(this.lang, "noStarter")]], m.starter || "")}${own.length ? `<optgroup label="${this.t("ownStarter")}">${this.options(own, m.starter)}</optgroup>` : ""}<optgroup label="${this.t("otherStarter")}">${this.options(starters, m.starter)}</optgroup></select></label><small id="starthow"></small>
        <label id="chooser">${this.t("chooser")}<select name="chooser">${this.options([["", say(this.lang, "noChooser")], ...choosers], m.chooser || "")}</select></label>
        <label id="programs">${this.t("usualProgram")}<select name="program"></select></label>
        <div id="auto"><label class="check"><input type="checkbox" name="auto" ${m.auto ? "checked" : ""}>🪄 ${this.t("auto")}</label><small id="autohow"></small>
          <label id="trigger"><span id="triggername">${this.t("trigger")}</span><select name="trigger">${this.options([["", say(this.lang, "choose")], ...triggers], m.trigger || "")}</select></label></div></details>
      <label class="check"><input type="checkbox" name="daily" ${m.daily ? "checked" : ""}>${this.t("daily")}</label><small>${this.t("dailyHint")}</small>
      <label class="check" id="telldone"><input type="checkbox" name="tell" ${isNew || m.tell ? "checked" : ""}>${this.t("tell")}</label>
      <div id="metered"><label class="check"><input type="checkbox" name="watch" ${isNew || m.watch ? "checked" : ""}>${this.t("watch")}</label><small>${this.t(this.data.mates.fixmate ? "watchFix" : "watchHint")}</small>
        <details><summary>${this.t("fine")}</summary><div class="two">${this.field("watts", m.watts, 'inputmode="numeric"')}${this.field("pause", m.pause, 'inputmode="numeric"')}</div><small>${this.t("fineHint")}</small></details></div>
      <p class="err" role="alert"></p><div class="acts"><button class="btn go">${this.t("save")}</button><button class="btn" type="button" data-act="close">${this.t("cancel")}</button>${isNew ? "" : `<button class="btn bad" type="button" data-act="remove_machine" data-id="${esc(m.id)}">${this.t("remove")}</button>`}</div></form>`);
    const form = this.dialog.querySelector("form");
    const metered = () => {
      const on = !!form.elements.meter.value;
      const mine = isOwn(form.elements.starter.value);
      this.dialog.querySelector("#metered").hidden = !on;
      this.dialog.querySelector("#telldone").hidden = !on && !mine;
      this.dialog.querySelector("#how").textContent = say(this.lang, on ? "withMeter" : "withoutMeter");
    };
    // Kun det, der hører til den valgte måde at starte på, bliver vist
    const starting = () => {
      const f = form.elements;
      const id = f.starter.value;
      const mine = isOwn(id);
      const part = (key, show) => (this.dialog.querySelector(key).hidden = !show);
      const names = mine ? (id === m.starter ? m.control : (this.data.found.find((x) => x.id === id) || {}).control) || {} : { names: f.chooser.value, programs: ((this._hass.states[f.chooser.value] || {}).attributes || {}).options };
      const programs = names.programs || [];
      const keep = f.program.value || m.program || "";
      f.program.innerHTML = this.options([["", say(this.lang, "anyProgram")], ...programs.map((p) => [p, this.program({ control: names }, p)])], programs.includes(keep) ? keep : "");
      part("#chooser", id && !mine);
      part("#programs", programs.length);
      part("#auto", id);
      const car = f.kind.value === "car";
      part("#trigger", !mine && (f.auto.checked || car));
      const pausable = /^(switch|input_boolean)\./.test(id);
      part("#smart", pausable);
      part("#smartno", !pausable);
      this.dialog.querySelector("#triggername").textContent = say(this.lang, car ? "dr_plug" : "trigger");
      f.trigger.required = !!id && !mine && f.auto.checked;
      this.dialog.querySelector("#starthow").textContent = say(this.lang, mine ? "ownHow" : "starterHint");
      this.dialog.querySelector("#autohow").textContent = say(this.lang, mine ? "autoOwn" : "autoOther");
      metered();
      part("#car", f.kind.value === "car");
      part("#energy", ["dishwasher", "washer", "dryer"].includes(f.kind.value));
    };
    let named = !isNew || !!m.name;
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
    form.elements.kind.addEventListener("change", () => {
      kind();
      starting();
      if (form.elements.kind.value === "car" && !form.elements.ready.value) form.elements.ready.value = "07:00";
    });
    for (const name of ["starter", "chooser", "auto"]) form.elements[name].addEventListener("change", starting);
    if (isNew) kind();
    starting();
    this.onSave = async (data) => {
      const row = Object.fromEntries(data);
      const days = Array.from({ length: 7 }, (_, i) => data.get(`day_${i}`));
      if (await this.do("machine", { machine: { ...row, tell: !!row.tell, watch: !!row.watch, auto: !!row.auto, daily: !!row.daily, smart: !!row.smart, split: !!row.split, days, id: m.id || "" } })) this.dialog.close();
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
    const meters = ((found && found.meters) || []).map((x) => [x.id, x.name]);
    if (s.house && s.house !== "-" && !meters.some(([x]) => x === s.house)) meters.unshift([s.house, s.house]);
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
      <label>${this.t("house")}<select name="house">${this.options([["", say(this.lang, "houseAuto")], ["-", say(this.lang, "houseNo")], ...meters], s.house)}</select></label><small>${this.t("houseHint")}</small>
      <label>🔌 ${this.t("limit")}<select name="limit">${this.options([["0", say(this.lang, "noLimit")], ...[...new Set([3.7, 6, 11, 17, s.limit || 6])].sort((a, b) => a - b).map((n) => [String(n), `${this.num(n)} kW`])], String(s.limit || 0))}</select></label><small>${this.t("limitHint")}</small>
      ${this.data.grid || s.green ? `<label>🌿 ${this.t("green")}<select name="green">${this.options([["", say(this.lang, "greenNo")], ["mix", say(this.lang, "greenMix")], ["green", say(this.lang, "greenYes")]], s.green)}</select></label><small>${this.t("greenHint")}</small>` : ""}
      ${this.field("fees", s.fees ? this.plain(s.fees) : "", 'inputmode="decimal"')}<small>${this.t("feesHint")}</small>
      ${this.field("budget", s.budget ? this.plain(s.budget) : "", 'inputmode="decimal"')}<small>${this.t("budgetHint")}</small>
      ${this.data.solar || !s.solar ? `<h3>☀️ ${this.t("sunTitle")}</h3><input type="hidden" name="has_sun" value="1"><label class="check"><input type="checkbox" name="solar" ${s.solar ? "checked" : ""}>${this.t("solar")}</label><div class="two">${this.field("base", this.plain(s.base, 0), 'inputmode="numeric"')}${this.field("sell", this.plain(s.sell, 4), 'inputmode="decimal"')}</div><small>${this.t("sunHint")}</small>` : ""}
      <h3>🎉 ${this.t("freeTitle")}</h3><label class="check"><input type="checkbox" name="free" ${s.free ? "checked" : ""}>${this.t("freeTell")}</label><label>${this.t("free_to")}<input name="free_to" inputmode="decimal" value="${s.free_to === null ? "" : esc(this.plain(s.free_to, 4))}" placeholder="${esc(this.plain(this.data.free_to, 4))}"></label>
      <h3>👻 ${this.t("h_title")}</h3><label class="check"><input type="checkbox" name="grow" ${s.grow ? "checked" : ""}>${this.t("h_tell")}</label><label class="check"><input type="checkbox" name="left" ${s.left ? "checked" : ""}>${this.t("h_left")}</label>
      <details ${s.battery ? "open" : ""}><summary>🔋 ${this.t("batt")}</summary><small>${this.t("battHint")}</small>
        <div class="two">${["size", "power", "loss", "keep", "wear"].map((k) => this.field(`b_${k}`, s.battery ? this.plain(s.battery[k], 4) : "", 'inputmode="decimal"')).join("")}</div>
        <label>${this.t("b_sensor")}<select name="b_sensor">${this.options([["", say(this.lang, "choose")], ...this.levels(s.battery && s.battery.sensor)], (s.battery && s.battery.sensor) || "")}</select></label></details>
      <label class="check"><input type="checkbox" name="voice" ${s.voice ? "checked" : ""}>${this.t("voice")}</label><small>${this.t("voiceHint")}</small>
      <h3>${this.t("phones")}</h3>${phones.map((p) => `<label class="check"><input type="checkbox" name="phone" value="${esc(p)}" ${s.phones.includes(p) ? "checked" : ""}>${esc(p.replace("mobile_app_", "").replaceAll("_", " "))}</label>`).join("") || `<p class="sub">${this.t("noPhones")}</p>`}
      <label>${this.t("morning")}<select name="morning">${this.options([["", say(this.lang, "never")], ...hours], s.morning === null ? "" : String(s.morning))}</select></label>
      <p class="err" role="alert"></p><div class="acts"><button class="btn go">${this.t("save")}</button><button class="btn" type="button" data-act="test">${this.t("test")}</button></div></form>
      <h3>${this.t("backup")}</h3><button class="btn" data-act="backup">💾 ${this.t("backupOpen")}</button>`);
    this.onSave = async (data) => {
      if (await this.saveSettings(data)) this.dialog.close();
    };
  }

  /** Målere, der viser procent på et batteri. */
  levels(chosen) {
    const rows = Object.values(this._hass.states).filter((x) => x.entity_id === chosen || (x.entity_id.startsWith("sensor.") && x.attributes.device_class === "battery"));
    const list = rows.map((x) => [x.entity_id, `${x.attributes.friendly_name || x.entity_id} (${x.state} %)`]);
    if (chosen && !list.some(([id]) => id === chosen)) list.unshift([chosen, chosen]);
    return list.sort((a, b) => a[1].localeCompare(b[1]));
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
    this.dialog.querySelector("#address").addEventListener("keydown", (e) => {
      if (e.key !== "Enter") return;
      e.preventDefault(); // søg i stedet for at gemme
      this.dialog.querySelector("[data-act=find-address]").click();
    });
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
    return this.do("settings", { settings: { price: data.get("price"), tomorrow: data.get("tomorrow"), vat: data.get("vat"), extra: data.get("extra"), tariffs, phones: all("phone"), morning: data.get("morning"), house: data.get("house"), limit: data.get("limit"), fees: data.get("fees"), budget: data.get("budget"), voice: data.has("voice"), free: data.has("free"), grow: data.has("grow"), left: data.has("left"), free_to: data.get("free_to"), battery: Object.fromEntries(["size", "power", "loss", "keep", "wear", "sensor"].map((k) => [k, data.get(`b_${k}`)])), ...(data.has("green") && { green: data.get("green") }), ...(data.has("has_sun") && { solar: data.has("solar"), base: data.get("base"), sell: data.get("sell") }) } });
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
    if (!this._hass) return;
    this.dress(this.look);
    this.draw();
  }

  static getStubConfig() {
    return {};
  }

  static getConfigForm() {
    const lang = ((document.querySelector("home-assistant") || {}).hass || {}).language || "en";
    const n = lang.startsWith("da") ? 0 : 1;
    const list = (rows) => ({ select: { mode: "dropdown", options: rows.map(([value, ...names]) => ({ value: value || "green", label: names[n] })) } });
    return {
      schema: [{ name: "title", selector: { text: {} } }, { name: "design", selector: list(DESIGNS) }, { name: "color", selector: { color_rgb: {} } }, { name: "levels", selector: list(LEVELS) }, { name: "machines", default: true, selector: { boolean: {} } }],
      computeLabel: (row) => TEXT[{ title: "cardTitle", design: "design", color: "cardColor", levels: "levels", machines: "machines" }[row.name]][n],
    };
  }

  getCardSize() {
    return 4;
  }

  draw() {
    if (!this._hass) return;
    const { title, design, machines } = this.config || {};
    const body = this.data && `${priceView(this, design || this.look.design || "number")}
      ${machines === false ? "" : this.data.machines.slice(0, 6).map((m) => `<div class="row"><span class="ico" aria-hidden="true">${KINDS[m.kind][0]}</span><div class="t"><b>${esc(m.name)}</b>${this.idle(m) || (m.charge && !m.plan) ? "" : `<small>${this.bestText(m)}</small>`}</div>${this.buttons(m)}</div>`).join("")}`;
    this.main.innerHTML = `<ha-card><h2 style="margin:0 0 6px"><button class="link" data-act="page">⚡ ${esc(title || "WattMate")}</button></h2>${body || this.t(this.failed ? "off" : "loading")}</ha-card>`;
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

/** Bjælken til RoomMate: forbrug og pris lige nu. Et tryk viser resten. RoomMate sætter den ind og kan
 * bede den åbne den maskine, man har trykket på i huset. */
class WattMateHome extends Base {
  dark = true;

  draw() {
    if (!this._hass) return;
    if (!this.data || (!this.data.settings.price && !this.data.house)) {
      this.main.innerHTML = "";
      this.tell(this.data ? this.data.machines : []);
      return;
    }
    const { price, level, machines } = this.data;
    const busy = machines.find((m) => m.run || (m.control && ["run", "pause"].includes(m.control.state)));
    const end = busy && busy.control && busy.control.finish;
    const parts = [this.watts() === null ? "" : `<span data-watts>${esc(this.wattText())}</span>`, price === null ? "" : `<span>${esc(this.money(price))}<small> ${this.t("perKwh")}</small></span>`, busy ? `<span>${KINDS[busy.kind][0]} ${end ? esc(this.clock(end)) : this.t("running")}</span>` : ""].filter(Boolean);
    const focused = this.shadowRoot.activeElement && this.shadowRoot.activeElement.classList.contains("pill");
    this.main.innerHTML = `<button class="pill" data-act="home" aria-haspopup="dialog" aria-label="${esc(say(this.lang, "homeBar"))}">${level ? `<i class="${level}"></i>` : "⚡ "}${parts.join("") || "⚡"}</button>`;
    if (focused) this.main.querySelector(".pill").focus();
    this.tell(machines);
  }

  /** Sig til RoomMate, når der er noget at vise, og når maskinerne er skiftet ud. */
  tell(machines) {
    this.known = !!this.main.firstChild || machines.length > 0;
    const detail = JSON.stringify([!!this.main.firstChild, machines.map((m) => [m.id, m.starter, m.meter]), this.data ? this.data.found.map((x) => x.id) : []]);
    this.dispatchEvent(new CustomEvent("wattmate-data", { detail }));
  }

  home() {
    const draw = () => {
      const top = this.dialog.scrollTop;
      const { machines } = this.data;
      this.open(`${this.head(`⚡ ${this.t("homeTitle")}`)}<div class="page plain">${this.data.settings.price ? priceView(this, this.look.design || "bars") + daysView(this) : ""}${this.eaters()}${machines.length ? `<h2>${this.t("machines")}</h2>` : ""}${machines.map((m) => this.card(m)).join("")}</div><div class="acts"><button class="btn" data-act="page">${this.t("openApp")}</button><button class="btn" data-act="look">🎨 ${esc(lookTitle(this._hass))}</button></div>`, draw);
      this.dialog.scrollTop = top;
    };
    draw();
  }

  /** Det, der bruger mest lige nu, ud fra stikkontakter og maskiner med måler. */
  eaters() {
    const { states, entities = {}, devices = {} } = this._hass;
    const most = {};
    for (const [id, state] of Object.entries(states)) {
      const factor = id.startsWith("sensor.") && state.attributes.device_class === "power" && { W: 1, kW: 1000 }[state.attributes.unit_of_measurement];
      const device = entities[id] && entities[id].device_id;
      const watts = factor ? Number(state.state || NaN) * factor : 0;
      if (!device || !(watts >= 5) || (entities[this.data.house] || {}).device_id === device) continue;
      if (!most[device] || most[device].watts < watts) most[device] = { watts, name: (devices[device] || {}).name_by_user || (devices[device] || {}).name || state.attributes.friendly_name };
    }
    const house = this.watts();
    const rows = Object.values(most).filter((r) => house === null || r.watts <= house * 1.1).sort((a, b) => b.watts - a.watts).slice(0, 4);
    return rows.length ? `<h2>${this.t("eaters")}</h2>${rows.map((r) => `<div class="row"><div class="t">${esc(r.name)}</div><b>${esc(this.num(Math.round(r.watts), 0))} W</b></div>`).join("")}` : "";
  }

  /** Den maskine, en enhed i huset hører til. */
  owner(entity) {
    if (!this.data) return null;
    const device = (id) => ((this._hass.entities || {})[id] || {}).device_id;
    const own = device(entity);
    const mine = (x) => [x.starter, x.meter, x.chooser, x.trigger].some((e) => e && (e === entity || (own && (e === `home_connect:${own}` || device(e) === own))));
    const machine = this.data.machines.find(mine);
    if (machine) return { machine };
    const found = own && this.data.found.find((x) => x.id === `home_connect:${own}`);
    return found && this.admin ? { found } : null;
  }

  /** Åbn maskinen bag en enhed. false = den kender WattMate ikke. */
  show(entity) {
    const { machine, found } = this.owner(entity) || {};
    if (!machine && !found) return false;
    this.about = entity;
    if (found) this.adopt(found);
    else this.one(machine.id);
    return true;
  }

  adopt(found) {
    this.open(`${this.head(`${KINDS[found.kind][0]} ${esc(found.name)}`)}<p>${this.t("foundOwn")}</p><p class="err" role="alert"></p><div class="acts"><button class="btn go" data-act="adopt" data-id="${esc(found.id)}">＋ ${this.t("addThis")}</button><button class="btn" data-act="about">${this.t("about")}</button></div>`);
  }

  one(id) {
    const m = this.machine(id);
    if (!m) return this.dialog.close();
    const busy = m.run || m.plan || (m.control && ["run", "pause", "delayedstart", "aborting"].includes(m.control.state));
    if (!busy && !m.charge && (m.starter || m.best)) return this.planForm(id);
    return this.open(`${this.head(`${KINDS[m.kind][0]} ${esc(m.name)}`)}${this.card(m)}<div class="acts"><button class="btn" data-act="about">${this.t("about")}</button></div>`, () => this.one(id));
  }

  act(act, data, el) {
    if (super.act(act, data, el)) return true;
    if (act === "home") {
      this.about = null; // ellers peger "Om enheden" på den, der sidst blev trykket på i huset
      this.home();
    }
    else if (act === "page") {
      this.dialog.close();
      this.go("/wattmate");
    } else if (act === "about") {
      this.dialog.close();
      this.dispatchEvent(new CustomEvent("wattmate-about", { detail: this.about }));
    } else if (act === "adopt") {
      const x = this.data.found.find((row) => row.id === data.id);
      if (x) this.do("machine", { machine: { kind: x.kind, name: x.name, starter: x.id, tell: true } }).then((ok) => ok && ok.id && this.follow(ok.id));
    }
    return true;
  }

  /** Den nye maskine kommer først, når Home Assistant har sendt listen igen. */
  follow(id, left = 20) {
    if (this.machine(id)) this.one(id);
    else if (left && this.dialog.open) setTimeout(() => this.follow(id, left - 1), 100);
  }
}

const register = () => {
  if (customElements.get("wattmate-panel")) return;
  customElements.define("wattmate-panel", WattMatePanel);
  customElements.define("wattmate-card", WattMateCard);
  customElements.define("wattmate-home", WattMateHome);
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
