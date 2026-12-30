// Hvad koster det? Et bad, en vask eller en time med ovnen, regnet ud med prisen lige nu.
import { KINDS } from "./text.js";

const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
// De samme ting står i cost.py: [ikon, dansk, engelsk, trin]
export const THINGS = {
  shower: ["🚿", "Et brusebad", "A shower", 1], bath: ["🛁", "Et karbad", "A bath", 10], washer: ["🧺", "En vask", "A load of laundry", 1], dryer: ["🌀", "En tørretumbling", "A tumble dry", 1],
  dishwasher: ["🍽️", "En opvask i maskinen", "A dishwasher run", 1], sink: ["🧽", "En opvask i hånden", "Dishes by hand", 5], oven: ["🍕", "Ovnen", "The oven", 15], airfryer: ["🍟", "Airfryeren", "The air fryer", 5],
  hob: ["🍳", "En kogeplade", "A hob", 10], kettle: ["🫖", "Elkedlen", "The kettle", 1], coffee: ["☕", "En kande kaffe", "A pot of coffee", 1], tv: ["📺", "Fjernsynet", "The TV", 1],
  gaming: ["🎮", "En spilcomputer", "A gaming PC", 1], radiator: ["🔥", "En elvarmer", "An electric heater", 1], vacuum: ["🧹", "Støvsugeren", "The vacuum cleaner", 10], iron: ["👕", "Strygejernet", "The iron", 10],
  car: ["🚗", "En tur i elbilen", "A trip in the electric car", 10], garden: ["🪴", "Havevanding", "Watering the garden", 10], toilet: ["🚽", "Et skyl i toilettet", "A toilet flush", 1],
};

export const COST_CSS = `
.price { display: grid; grid-template-columns: 34px 1fr auto; gap: 4px 10px; align-items: center; padding: 12px 0; border-bottom: 1px solid var(--line); }
.price .ico { grid-row: span 2; font-size: 1.5rem; } .price b, .price small { overflow-wrap: anywhere; } .price > b:last-of-type { text-align: right; font-variant-numeric: tabular-nums; }
.price .under { grid-column: 2 / -1; display: flex; flex-wrap: wrap; align-items: center; gap: 8px; } .price .under small { flex: 1 1 140px; }
.step { display: inline-flex; align-items: center; gap: 4px; font-variant-numeric: tabular-nums; }
.step button { width: 44px; height: 44px; border: 1px solid var(--line); border-radius: 12px; background: var(--card); font-size: 1.2rem; } .step span { min-width: 4.6em; text-align: center; }
`;

const UNITS = { min: "k_min", l: "k_l", km: "k_km", h: "k_h", x: "k_x" };

const line = (app, r) => {
  const known = THINGS[r.id];
  const [icon, name] = known ? [known[0], known[1 + app.lang]] : [r.kind ? KINDS[r.kind][0] : "⭐", r.name];
  const parts = Object.entries(r.lines).filter(([, n]) => n !== null).map(([k, n]) => `${app.t({ power: "k_power", water: "k_water", heat: "k_heat" }[k])} ${esc(app.money(n))}`);
  const use = [r.kwh ? `${esc(app.num(r.kwh))} kWh` : "", r.litres ? app.t("f_litres", { n: app.num(r.litres, 0) }) : ""].filter(Boolean).join(" · ");
  const later = r.later ? `<small>⚡ ${app.t("k_later", { cost: app.money(r.later.sum), time: app.time(r.later.start) })}</small>` : "";
  const missing = r.missing.length ? `<small>${r.missing.map((k) => app.t({ power: "k_noPower", water: "k_noWater", heat: "k_noHeat" }[k])).join(" ")}</small>` : "";
  const step = known ? `<span class="step"><button type="button" data-act="cost-step" data-id="${esc(r.id)}" data-n="-1" aria-label="${app.t("k_less", { name })}" ${r.amount <= known[3] ? "disabled" : ""}>−</button><span>${app.t(UNITS[r.unit], { n: app.num(r.amount, 0) })}</span><button type="button" data-act="cost-step" data-id="${esc(r.id)}" data-n="1" aria-label="${app.t("k_more", { name })}" ${r.amount + known[3] > r.top ? "disabled" : ""}>＋</button></span>` : "";
  const drop = r.own && app.admin ? `<button class="x" type="button" data-act="cost-drop" data-id="${esc(r.id)}" aria-label="${app.t("remove")}: ${esc(name)}">🗑️</button>` : "";
  return `<div class="price"><span class="ico" aria-hidden="true">${icon}</span><b>${esc(name)}</b><b>${r.sum === null ? "–" : esc(app.money(r.sum))}</b><div class="under"><small>${[use, parts.length > 1 ? parts.join(" + ") : ""].filter(Boolean).join("<br>")}</small>${step}${drop}${later}${missing}</div></div>`;
};

const load = async (app) => {
  const turn = (app.costTurn = (app.costTurn || 0) + 1);
  const found = await app.do("costs", { amounts: app.amounts });
  if (!found || turn !== app.costTurn) return false;
  app.costs = found;
  return true;
};

export function payback(values) {
  const nums = values.map((value) => String(value).trim().replace(",", "."));
  if (nums.length !== 4 || nums.some((n) => !/^\d+(\.\d+)?$/.test(n) || !Number.isFinite(Number(n)))) return null;
  const [before, after, rate, cost] = nums.map(Number);
  const annual = (before - after) * rate;
  if (!Number.isFinite(annual) || (annual > 0 && !Number.isFinite(cost / annual))) return null;
  return { annual, years: annual > 0 ? cost / annual : null };
}

const draw = (app) => {
  const { rows, way } = app.costs;
  const top = app.dialog.scrollTop;
  const active = app.shadowRoot.activeElement;
  const back = active && active.dataset && active.dataset.act === "cost-step" ? `[data-act="cost-step"][data-id="${active.dataset.id}"][data-n="${active.dataset.n}"]` : "";
  app.open(`${app.head(`💰 ${app.t("k_title")}`)}<p class="sub">${app.t("k_hint")}</p>
    ${way ? "" : `<div class="state no">${app.t("k_way")}${app.admin ? `<div class="acts"><button class="btn" data-act="cost-setup">${app.t("k_choose")}</button></div>` : ""}</div>`}
    <details class="compare"><summary>${app.t("applianceCompare")}</summary><p class="sub">${app.t("applianceCompareHint")}</p>
    ${["beforeKwh", "afterKwh", "averageRate", "buyCost"].map((key) => `<label>${app.t(key)}<input type="text" inputmode="decimal" maxlength="12" value="${esc(app.comparison?.[key])}" data-compare="${key}"></label>`).join("")}
    <p role="status"></p></details>
    ${rows.map((r) => line(app, r)).join("")}<p class="err" role="alert"></p>
    <div class="acts">${app.admin ? `<button class="btn go" data-act="cost-add">＋ ${app.t("k_add")}</button>${way ? `<button class="btn" data-act="cost-setup">🚿 ${app.t("k_hot")}</button>` : ""}` : ""}<button class="btn" data-act="close">${app.t("close")}</button></div>`);
  const compare = app.dialog.querySelector(".compare");
  const calculate = () => {
    const inputs = [...compare.querySelectorAll("input")];
    app.comparison = Object.fromEntries(inputs.map((e) => [e.dataset.compare, e.value]));
    const result = payback(inputs.map((e) => e.value));
    compare.querySelector("[role=status]").textContent = !result ? app.t("fillCompare") : result.years === null ? app.t("noGain")
      : app.t("gain", { annual: app.money(result.annual), years: app.num(result.years, 1) });
  };
  compare.addEventListener("input", calculate);
  calculate();
  app.dialog.scrollTop = top;
  const again = back && app.dialog.querySelector(back);
  if (again) again.focus();
};

export const costView = async (app) => {
  app.amounts ||= {};
  if (!app.dialog.open) app.open(`${app.head(`💰 ${app.t("k_title")}`)}<p>${app.t("loading")}</p><p class="err" role="alert"></p>`);
  const box = app.dialog.querySelector(".box");
  if ((await load(app)) && box.isConnected && app.dialog.open) draw(app);
};

export const costStep = (app, id, n) => {
  const row = app.costs.rows.find((r) => r.id === id);
  const step = THINGS[id][3];
  // Er der trykket flere gange, før svaret er her, tæller alle tryk
  const now = app.amounts[id] || row.amount;
  app.amounts[id] = Math.min(row.top, Math.max(step, now + step * Number(n)));
  return costView(app);
};

const things = (app) => app.data.settings.things;
const keep = async (app, settings) => {
  if (await app.do("settings", { settings })) await costView(app);
};

export const costDrop = (app, id) => keep(app, { things: things(app).filter((x) => x.id !== id) });

export const costAdd = (app) => {
  app.open(`${app.head(app.t("k_add"))}<form><p class="sub">${app.t("k_addHint")}</p>${app.field("name", "", 'maxlength="80" required')}
    <div class="two">${app.field("k_watts", "", 'inputmode="decimal"')}${app.field("k_minutes", "", 'inputmode="decimal"')}</div>${app.field("k_litres", "", 'inputmode="decimal"')}
    <label class="check"><input type="checkbox" name="hot">${app.t("k_isHot")}</label>
    <p class="err" role="alert"></p><div class="acts"><button class="btn go">${app.t("save")}</button><button class="btn" type="button" data-act="cost">${app.t("cancel")}</button></div></form>`);
  app.onSave = (data) => keep(app, { things: [...things(app), { name: data.get("name"), watts: data.get("k_watts"), minutes: data.get("k_minutes"), litres: data.get("k_litres"), hot: data.has("hot") }] });
};

export const costSetup = (app) => {
  const s = app.data.settings;
  const ways = [["", app.t("k_auto")], ["heat", app.t("k_district")], ["pump", app.t("k_pump")], ["power", app.t("k_electric")]];
  app.open(`${app.head(app.t("k_hot"))}<form><label>${app.t("k_hot")}<select name="hot">${ways.map(([v, name]) => `<option value="${v}" ${v === s.hot ? "selected" : ""}>${name}</option>`).join("")}</select></label>
    <label>${app.t("k_heatPrice")}<input name="hot_price" inputmode="decimal" value="${s.hot_price === null ? "" : esc(app.plain(s.hot_price, 4))}" placeholder="${app.costs.heat === null ? "" : esc(app.plain(app.costs.heat, 4))}"></label><small>${app.t("k_heatHint")}</small>
    <p class="err" role="alert"></p><div class="acts"><button class="btn go">${app.t("save")}</button><button class="btn" type="button" data-act="cost">${app.t("cancel")}</button></div></form>`);
  app.onSave = (data) => keep(app, { hot: data.get("hot"), hot_price: data.get("hot_price") });
};
