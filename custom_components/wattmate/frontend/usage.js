// Siden med brugt strøm: hele huset og hver enhed, i kWh og penge. Siden selv kommer med som `app`.
const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
const NAMES = { today: "u_today", day: "u_day", week: "u_week", month: "u_month", quarter: "u_quarter", half: "u_half", year: "u_year" };

export const USAGE_CSS = `
.used { display: grid; grid-template-columns: repeat(auto-fill, minmax(145px, 1fr)); gap: 8px; }
.used .stat { text-align: left; font-variant-numeric: tabular-nums; }
.used .stat b { font-size: 1.35rem; } .used .stat span, .used .stat small { display: block; }
.eat { padding: 14px; margin-bottom: 8px; border-radius: 16px; border: 1px solid var(--line); background: var(--card); overflow-wrap: anywhere; }
.eat table { width: 100%; margin-top: 6px; border-collapse: collapse; font-variant-numeric: tabular-nums; }
.eat th { text-align: right; } .eat td { padding: 6px 0; border-top: 1px solid var(--line); text-align: right; } .eat td:first-child { text-align: left; }
.months > div { display: grid; grid-template-columns: 4.6em 1fr 6.6em; gap: 10px; align-items: center; padding: 5px 0; font-variant-numeric: tabular-nums; }
.months i { display: block; } .months i b { display: block; height: 14px; border-radius: 0 4px 4px 0; background: var(--wm); }
.months .about i b { opacity: 0.45; } .months span:last-child { text-align: right; } .months small { display: block; }
.flow { padding: 8px 0; border-bottom: 1px solid var(--line); } .flow small { display: block; overflow-wrap: anywhere; }
.meter { display: grid; grid-template-columns: 22px 1fr; gap: 12px; align-items: center; padding: 6px 0; border-bottom: 1px solid var(--line); }
.meter > input[type=checkbox] { width: 22px; height: 22px; margin: 0; } .meter label { margin: 0; } .meter small { display: block; overflow-wrap: anywhere; }
`;

const kwh = (app, n) => `${esc(app.num(n, n < 10 ? 2 : n < 100 ? 1 : 0))} kWh`;
const cost = (app, row) => (row.cost === null ? "–" : esc(app.money(row.cost)));

/** Er der ikke data for hele perioden, så sig, hvor langt de går tilbage. */
const since = (app, one, row) => (row.full || !one.from ? "" : app.t("u_since", { day: app.date(one.from) }));

const house = (app, { house: one, periods }) => {
  if (!one) return `<div class="empty">${app.t("u_nohouse")}</div>`;
  if (!one.from) return `<div class="empty">${app.t("u_nodata")}</div>`;
  const shown = periods.house.map((key) => [key, one.periods[key]]);
  const tiles = shown.map(([key, row]) => `<div class="stat"><small>${app.t(NAMES[key])}</small><b>${cost(app, row)}</b><span>${kwh(app, row.kwh)}</span><small>${since(app, one, row)}</small></div>`).join("");
  // Under en halv procent uden pris er ikke værd at nævne
  const missing = Math.max(0, ...shown.map(([, row]) => (row.missing > row.kwh * 0.005 ? row.missing : 0)));
  return `<div class="used">${tiles}</div><p class="sub">${app.t("u_costHint")}${missing ? ` ${app.t("u_missing", { kwh: app.num(missing, 1) })}` : ""}</p>`;
};

/** Regningen for måneden: strømmen time for time og de faste beløb. */
const bill = (app, row) => {
  if (!row) return "";
  const { now, about, last, fees } = row;
  const month = new Date(`${row.month}-15T12:00:00`).toLocaleDateString(app._hass.language || "en", { month: "long" });
  const tile = (key, money, used) => `<div class="stat"><small>${app.t(key)}</small><b>${esc(money)}</b><span>${kwh(app, used)}</span></div>`;
  const tiles = [
    tile("b_now", now.cost === null ? "–" : app.money(now.cost), now.kwh),
    about ? tile("b_about", app.money(about.sum), about.kwh) : `<div class="stat"><small>${app.t("b_about")}</small><b>–</b><small>${app.t("b_soon")}</small></div>`,
    last ? tile("b_last", app.money(last.sum), last.kwh) : "",
  ].join("");
  const { settings, solar } = app.data;
  const known = settings.price === "stromligning" && settings.deal;
  return `<h2>${app.t("b_title", { month })}</h2><div class="used">${tiles}</div>${limit(app, settings.budget, row)}
    <p class="sub">${fees ? app.t("b_fees", { cost: app.money(fees) }) : app.t("b_nofees")}${solar ? ` ${app.t("b_sold")}` : ""}</p>
    ${app.admin && known ? `<div class="acts"><button class="btn" data-act="deals">⚖️ ${app.t("c_title")}</button></div>` : ""}`;
};

const limit = (app, budget, { now, about, fees }) => {
  if (!budget) return "";
  const spent = (now.cost || 0) + fees;
  const high = Math.max(about ? about.sum : 0, spent) > budget;
  return `<div class="state ${high ? "no" : ""}">${high ? "⚠️" : "✓"} ${app.t(high ? "bu_high" : "bu_ok", { cost: app.money(budget) })}</div>`;
};

/** Måned for måned. Tallene står på hver linje, så søjlen er kun til at se forskellen med. */
const monthRows = (app, { months, bill: now }, used, hints) => {
  const about = now && now.about;
  const rows = [...months, ...(about ? [{ month: now.month, kwh: about.kwh, cost: about.sum, about: true }] : [])];
  if (rows.length < 2) return "";
  const money = rows.every((r) => r.cost !== null);
  const size = (r) => (money ? r.cost : r.kwh);
  const top = Math.max(...rows.map(size), 0.001);
  const long = (m) => new Date(`${m}-15T12:00:00`).toLocaleDateString(app._hass.language || "en", { month: "long", year: "numeric" });
  const name = (m) => new Date(`${m}-15T12:00:00`).toLocaleDateString(app._hass.language || "en", { month: "short", year: "2-digit" });
  const last = rows.at(-1);
  const [year, month] = last.month.split("-");
  const against = [rows.at(-2), rows.find((r) => r.month === `${year - 1}-${month}`)].filter((r, i, all) => r && all.indexOf(r) === i && size(r) > 0);
  const lines = against.map((r) => {
    const diff = Math.round((size(last) / size(r) - 1) * 100);
    const key = diff ? (diff > 0 ? "m_more" : "m_less") : "m_same";
    return `${diff > 0 ? "📈" : diff ? "📉" : "➖"} ${app.t(`${last.about ? "m_will" : "m_was"}`, { month: long(last.month), diff: app.t(key, { n: Math.abs(diff) }), other: long(r.month) })}`;
  });
  return `<div class="months">${rows.map((r) => `<div class="${r.about ? "about" : ""}"><span>${esc(name(r.month))}</span><i><b style="width:${Math.max(0, (size(r) / top) * 100).toFixed(1)}%"></b></i><span><b>${r.about ? "≈ " : ""}${cost(app, r)}</b><small>${used(r.kwh)}</small></span></div>`).join("")}</div>
    <p>${lines.join("<br>")}</p><small>${app.t(money ? hints[0] : hints[1])}${about ? ` ${app.t("m_about")}` : ""}</small>`;
};
const monthsView = (app, data) => {
  const rows = monthRows(app, data, (n) => kwh(app, n), ["m_hint", "m_nomoney"]);
  return rows && `<h2>${app.t("m_title")}</h2><div class="eat">${rows}</div>`;
};

/** Hvad tilbuddet ville have kostet, måned for måned. Den billigste står med fed. */
export const bidView = (app, { mine, offer, days, kwh: used, months, guess }) => {
  const gap = offer - mine;
  const two = (a, b) => `<td>${a <= b ? `<b>${esc(app.money(a))}</b>` : esc(app.money(a))}</td><td>${b < a ? `<b>${esc(app.money(b))}</b>` : esc(app.money(b))}</td>`;
  const name = (m) => new Date(`${m}-15T12:00:00`).toLocaleDateString(app._hass.language || "en", { month: "short", year: "2-digit" });
  return `<div class="best"><b>${Math.abs(gap) < 1 ? app.t("bid_same") : app.t(gap < 0 ? "bid_less" : "bid_more", { cost: app.money(Math.abs(gap)) })}</b><br>${app.t("bid_over", { days, kwh: app.num(used, 0) })}</div>
    <div class="eat"><table><tr><th></th><th>${app.t("bid_mine")}</th><th>${app.t("bid_theirs")}</th></tr>${months.map((m) => `<tr><td>${esc(name(m.month))}</td>${two(m.mine, m.offer)}</tr>`).join("")}</table></div>
    <p class="sub">${app.t("bid_past")}${guess ? ` ${app.t("bid_guess")}` : ""}</p>`;
};

/** Ens elaftale mod de billigste. Der kan ikke skiftes herfra, for det sker hos elselskabet. */
export const compareForm = async (app) => {
  app.open(`${app.head(`⚖️ ${app.t("c_title")}`)}<p>${app.t("loading")}</p><p class="err" role="status"></p>`);
  const box = app.dialog.querySelector(".box");
  const found = await app.do("compare");
  if (!box.isConnected || !app.dialog.open) return;
  if (!found) {
    box.querySelector("p").textContent = "";
    return;
  }
  const { mine, near, best, kwh: used } = found;
  const terms = (r) => app.t("c_terms", { ore: app.num(r.surcharge * 100, 1), cost: app.money(r.monthly) });
  const diff = (r) => {
    if (!mine) return `<b>${esc(app.money(r.cost))}</b>`;
    const n = r.cost - mine.cost;
    return Math.abs(n) < 0.5 ? app.t("c_same") : `<b>${app.t(n < 0 ? "c_less" : "c_more", { cost: app.money(Math.abs(n)) })}</b>`;
  };
  const line = (r) => `<tr><td><b>${esc(r.firm)}</b><br>${esc(r.name)}<br><small>${terms(r)}</small></td><td>${diff(r)}</td></tr>`;
  const table = (rows) => `<div class="eat"><table>${rows.map(line).join("")}</table></div>`;
  app.open(`${app.head(`⚖️ ${app.t("c_title")}`)}
    ${mine ? `<div class="best"><b>${app.t("c_mine")}</b><br>${terms(mine)}<br>${app.t("c_cost", { cost: app.money(mine.cost) })}</div>` : `<div class="best">${app.t(found.fixed ? "c_fixed" : "dealGone")}</div>`}
    <p class="sub">${app.t(found.guess ? "c_guess" : "c_used", { kwh: app.num(used, 0) })} ${app.t("c_how")}</p>
    ${near.length ? `<h3>${app.t("c_near")}</h3>${table(near)}` : ""}
    <h3>${app.t("c_best")}</h3>${best.length ? table(best) : `<div class="empty">${app.t("c_none")}</div>`}
    <p class="sub">${app.t("c_hint")}</p>
    <h3>📨 ${app.t("bid")}</h3><form><p class="sub">${app.t("bid_how")}</p>
      <label>${app.t("bid_kind")}<select name="kind"><option value="fixed">${app.t("bid_fix")}</option><option value="hour">${app.t("bid_hour")}</option></select></label>
      <label>${app.t("bid_price")}<input name="price" inputmode="decimal" required></label>
      <label>${app.t("bid_monthly")}<input name="monthly" inputmode="decimal"></label>
      <p class="err" role="alert"></p><div class="acts"><button class="btn go">${app.t("bid_do")}</button></div></form><div id="bid" role="status"></div>
    <div class="acts"><button class="btn" data-act="deal">${app.t("changeDeal")}</button><button class="btn" data-act="close">${app.t("close")}</button></div>
    <p>${app.t("credit")} <a href="https://stromligning.dk" target="_blank" rel="noopener">Strømligning</a></p>`);
  app.onSave = async (data) => {
    // På tilbuddet står der øre
    const price = Number(String(data.get("price")).trim().replace(",", ".") || NaN) / 100;
    const answer = await app.do("bid", { bid: { kind: data.get("kind"), monthly: data.get("monthly"), price: Number.isFinite(price) ? price : "x" } });
    const place = app.dialog.querySelector("#bid");
    if (!place || !answer) return;
    app.dialog.querySelector(".err").textContent = "";
    place.innerHTML = bidView(app, answer);
    place.scrollIntoView({ block: "nearest" });
  };
};

const meter = (app, one, keys) => `<div class="eat"><b>🔌 ${esc(one.name)}</b>${one.from ? `<table>${keys.map((key) => {
  const row = one.periods[key];
  const from = since(app, one, row);
  return `<tr><td>${app.t(NAMES[key])}${from ? `<br><small>${from}</small>` : ""}</td><td>${kwh(app, row.kwh)}</td><td><b>${cost(app, row)}</b></td></tr>`;
}).join("")}</table>` : `<br><small>${app.t("u_nodata")}</small>`}</div>`;

/** Vand under en kubikmeter er lettere at forstå i liter. */
const amount = (app, one, n) => (one.kind === "water" && one.unit === "m³" && n < 1 ? app.t("f_litres", { n: app.num(n * 1000, 0) }) : `${esc(app.num(n, n < 10 ? 2 : n < 100 ? 1 : 0))} ${esc(one.unit)}`);
/** Regningen for vand eller varme: måneden indtil nu, et skøn for hele måneden og sidste måned. */
const flowBill = (app, one) => {
  const row = one.bill;
  if (!row || !row.month) return "";
  const month = new Date(`${row.month}-15T12:00:00`).toLocaleDateString(app._hass.language || "en", { month: "long" });
  const line = (name, used, money) => `<tr><td>${name}</td><td>${amount(app, one, used)}</td><td><b>${esc(app.money(money))}</b></td></tr>`;
  const { now, about, last, fees } = row;
  const diff = about && last && last.kwh > 0 ? Math.round((about.kwh / last.kwh - 1) * 100) : 0;
  return `<table class="bill">${now.cost === null ? "" : line(app.t("f_now", { month }), now.kwh, now.cost)}${about ? line(app.t("f_about", { month }), about.kwh, about.sum) : ""}${last ? line(app.t("b_last"), last.kwh, last.sum) : ""}</table>
    <small>${[diff ? `${diff > 0 ? "📈" : "📉"} ${app.t(diff > 0 ? "f_more" : "f_less", { n: Math.abs(diff) })}.` : "", fees ? app.t("f_fees", { cost: app.money(fees) }) : ""].filter(Boolean).join(" ")}</small>${limit(app, one.budget, row)}`;
};
/** De seneste måneder for vand eller varme, når man vil se dem. */
const flowMonths = (app, one) => {
  const rows = monthRows(app, one, (n) => amount(app, one, n), ["m_flowHint", "m_flowNoPrice"]);
  const open = (app.openFlows || new Set()).has(one.id);
  return rows && `<div class="acts"><button class="btn" data-act="flow-months" data-id="${esc(one.id)}" aria-expanded="${open}">📅 ${app.t("m_title")}</button></div>${open ? rows : ""}`;
};
/** Varmen mod vejret: ville I have brugt det samme, hvis det havde været lige så koldt? */
const flowWeather = (app, one) => {
  if (one.kind !== "heat" || !one.from) return "";
  const w = one.weather;
  if (!app.usage.outdoor) return app.admin && app.data.settings.outdoor !== "-" ? `<small>🌡️ ${app.t("v_none")}</small>` : "";
  if (!w) return `<small>🌡️ ${app.t("v_wait")}</small>`;
  if (w.warm) return `<small>🌡️ ${app.t("v_warm")}</small>`;
  const n = Math.abs(w.percent);
  const colder = w.temp_before - w.temp;
  const year = w.since === "year";
  const air = Math.abs(colder) < 0.3 ? app.t(year ? "v_same" : "v_same0") : app.t(`v_${colder > 0 ? "colder" : "milder"}${year ? "" : "0"}`, { n: app.num(Math.abs(colder), 1) });
  const word = n < 5 ? "v_ok" : w.percent > 0 ? "v_more" : "v_less";
  return `<div class="state ${word === "v_more" ? "no" : "yes"}">🌡️ ${app.t(word, { n })}</div><table class="bill"><tr><td>${app.t("v_used", { n: w.days })}</td><td><b>${amount(app, one, w.used)}</b></td></tr><tr><td>${app.t("v_expect")}</td><td>${amount(app, one, w.expect)}</td></tr>${year ? `<tr><td>${app.t("v_before")}</td><td>${amount(app, one, w.before)}</td></tr>` : ""}</table><small>${air} ${app.t("v_how")}</small>`;
};
const FLOW = { water: "💧", heat: "🔥" };

const flow = (app, one, keys, leak) => `<div class="eat"><b>${FLOW[one.kind]} ${esc(one.name)}</b>${leak ? `<div class="state no">${app.t("leakText", { n: app.num(leak.litres, 0) })}</div>` : ""}${one.from ? `<table>${keys.map((key) => {
  const row = one.periods[key];
  const from = since(app, one, row);
  return `<tr><td>${app.t(NAMES[key])}${from ? `<br><small>${from}</small>` : ""}</td><td>${amount(app, one, row.kwh)}</td><td><b>${cost(app, row)}</b></td></tr>`;
}).join("")}</table>${flowBill(app, one)}${flowWeather(app, one)}${flowMonths(app, one)}${one.price === null && one.known === null && app.admin ? `<small>${app.t(one.kind === "water" ? "w_noprice" : "f_noprice")}</small>` : ""}${one.source ? waterFrom(app, one.source.id, one.source.name) : ""}` : `<br><small>${app.t("u_nodata")}</small>`}</div>`;

const flowsView = (app, { flows, other_flows: other, periods }) => {
  if (!flows.length && !(app.admin && other.length)) return "";
  const rows = flows.filter((f) => f.show).map((f) => flow(app, f, periods.each, (app.data.leaks || {})[f.id]));
  return `<h2>${app.t("f_title")}</h2>${rows.join("") || `<div class="empty">${app.t("f_none")}</div>`}${app.admin ? `<div class="acts"><button class="btn" data-act="flows">✏️ ${app.t("f_edit")}</button></div>` : ""}`;
};

/** Hvor prisen er fra. Vandrapport.dk skal stå som kilde med et link. */
const waterFrom = (app, id, name) => `<small>${app.t("w_from", { name })} <a href="https://vandrapport.dk/adresse/${esc(id)}" target="_blank" rel="noopener">Vandrapport.dk</a></small>`;

const waterPart = (app, f, i) => `<label>${app.t("w_drain")}<input name="f_drain_${i}" inputmode="decimal" value="${f.drain ? esc(app.plain(f.drain, 4)) : ""}"></label><small>${app.t("w_drainHint")}</small>
    <div class="acts"><button class="btn" type="button" data-act="water-price" data-row="${i}">🔎 ${app.t("w_find")}</button></div>
    <details><summary>${app.t("byAddress")}</summary><label>${app.t("address")}<input id="w_address_${i}" data-row="${i}" type="search" maxlength="120" autocomplete="street-address"></label>
      <div class="acts"><button class="btn" type="button" data-act="water-address" data-row="${i}">${app.t("searchIt")}</button></div><div id="w_hits_${i}"></div><small>${app.t("w_hint")}</small></details>
    <div id="w_out_${i}" role="status">${f.source ? waterFrom(app, f.source.id, f.source.name) : ""}</div>`;

const wide = 'class="btn" type="button" style="display:block;width:100%;margin-top:6px;text-align:left"';

/** Søg efter en adresse til vandprisen. */
export const waterAddress = async (app, i, el) => {
  const place = app.dialog.querySelector(`#w_hits_${i}`);
  el.disabled = true;
  app.note();
  const found = await app.do("address", { text: app.dialog.querySelector(`#w_address_${i}`).value });
  el.disabled = false;
  if (!found || !place.isConnected) return;
  place.innerHTML = found.addresses.map((a) => (a.id ? `<button ${wide} data-act="water-price" data-row="${i}" data-id="${esc(a.id)}">${esc(a.name)}</button>` : `<p class="sub">${esc(a.name)}: ${app.t("needNumber")}</p>`)).join("") || `<p class="sub">${app.t("noAddress")}</p>`;
};

/** Slå prisen op. Er der én, bliver den skrevet ind. Er der flere, vælger man selv. */
export const waterPrice = async (app, i, id, el) => {
  const place = app.dialog.querySelector(`#w_out_${i}`);
  el.disabled = true;
  app.note();
  const found = await app.do("water_price", { address: id || "" });
  el.disabled = false;
  if (!found || !place.isConnected) return;
  app.dialog.querySelector(`#w_hits_${i}`).innerHTML = "";
  const name = (p) => [p.name, p.area].filter(Boolean).join(", ");
  // Hver måler har sit eget svar, så to søgninger i det samme vindue ikke bytter pris
  app.waterFound[i] = found;
  app.useWater = (at, n) => {
    const found = app.waterFound[at];
    const p = found.prices[n];
    const box = app.dialog.querySelector(`#w_out_${at}`);
    const f = box.closest("form").elements;
    f[`f_price_${at}`].value = app.plain(p.price, 4);
    f[`f_fee_${at}`].value = p.fee ? app.plain(p.fee, 2) : "";
    app.waterSource[at] = { id: found.id, name: p.name, area: p.area, price: p.price, fee: p.fee };
    box.innerHTML = `<p>✓ ${esc(found.address)}: <b>${app.t("w_price", { price: app.money(p.price), fee: app.money(p.fee) })}</b></p>${p.stale ? `<p class="sub">⚠️ ${app.t("w_stale")}</p>` : ""}${waterFrom(app, found.id, name(p))}`;
  };
  if (found.prices.length === 1) app.useWater(i, 0);
  else place.innerHTML = `<p>${esc(found.address)}: ${app.t("w_pick")}</p>${found.prices.map((p, n) => `<button ${wide} data-act="water-use" data-row="${i}" data-n="${n}">${esc(name(p))}<br><small>${app.t("w_price", { price: app.money(p.price), fee: app.money(p.fee) })}</small></button>`).join("")}`;
};

/** Målerne af vand og varme: navn, pris, og om der skal holdes øje om natten. */
export const flowsForm = (app) => {
  const { flows, other_flows: other, thermometers, outdoor } = app.usage;
  const line = (f, i, on) => `<div class="flow"><label class="check"><input type="checkbox" name="f_show" value="${i}" ${on ? "checked" : ""}><span>${FLOW[f.kind]} ${esc(f.name)}<small>${esc(f.id)}</small></span></label>${on || f.price !== undefined ? `<div class="two"><label>${app.t("name")}<input name="f_name_${i}" value="${esc(f.name)}" maxlength="80"></label>
    <label>${app.t("f_price", { unit: f.unit })}<input name="f_price_${i}" inputmode="decimal" value="${f.price === null ? "" : esc(app.plain(f.price, 4))}" placeholder="${f.known === null ? "" : esc(app.plain(f.known, 4))}"></label>
    <label>${app.t("f_fee")}<input name="f_fee_${i}" inputmode="decimal" value="${f.fee ? esc(app.plain(f.fee, 2)) : ""}"></label>
    <label>${app.t("f_budget")}<input name="f_budget_${i}" inputmode="decimal" value="${f.budget ? esc(app.plain(f.budget, 2)) : ""}"></label></div><small>${app.t("f_budgetHint")}</small>
    ${f.kind === "water" ? waterPart(app, f, i) : ""}<label class="check"><input type="checkbox" name="f_watch" value="${i}" ${f.watch === false ? "" : "checked"}>${app.t("f_watch")}</label>${f.kind === "water" ? `<label class="check"><input type="checkbox" name="f_night" value="${i}" ${f.night ? "checked" : ""}>${app.t("f_night")}</label>` : ""}` : ""}</div>`;
  app.open(`${app.head(app.t("f_edit"))}<form>${flows.map((f, i) => line(f, i, f.show)).join("")}
    ${flows.length ? `<small>${app.t("f_hint")}</small>` : ""}
    ${other.length ? `<h3>${app.t("f_found")}</h3>${other.map((f, i) => line(f, flows.length + i, false)).join("")}` : `<p class="sub">${app.t("f_nomore")}</p>`}
    ${flows.some((f) => f.kind === "heat") ? `<label>🌡️ ${app.t("v_sensor")}<select name="outdoor"><option value="-">${app.t("v_off")}</option>${thermometers.map((x) => `<option value="${esc(x.id)}" ${x.id === outdoor ? "selected" : ""}>${esc(x.name)}</option>`).join("")}${outdoor && !thermometers.some((x) => x.id === outdoor) ? `<option value="${esc(outdoor)}" selected>${esc(outdoor)}</option>` : ""}</select></label><small>${app.t("v_hint")}</small>` : ""}
    <p class="err" role="alert"></p><div class="acts"><button class="btn go">${app.t("save")}</button><button class="btn" type="button" data-act="close">${app.t("cancel")}</button></div></form>`);
  app.waterSource = flows.map((f) => f.source);
  app.waterFound = {};
  app.dialog.querySelector("form").addEventListener("keydown", (e) => {
    if (e.key !== "Enter" || e.target.type !== "search") return;
    e.preventDefault(); // søg i stedet for at gemme
    app.dialog.querySelector(`[data-act=water-address][data-row="${e.target.dataset.row}"]`).click();
  });
  app.onSave = (data) => {
    const [show, night, watch] = [data.getAll("f_show"), data.getAll("f_night"), data.getAll("f_watch")];
    const old = flows.map((f, i) => ({ id: f.id, kind: f.kind, name: data.get(`f_name_${i}`), price: data.get(`f_price_${i}`), fee: data.get(`f_fee_${i}`), budget: data.get(`f_budget_${i}`), drain: data.get(`f_drain_${i}`), source: app.waterSource[i], watch: watch.includes(String(i)), show: show.includes(String(i)), night: night.includes(String(i)) }));
    const added = other.filter((_, i) => show.includes(String(flows.length + i))).map((f) => ({ id: f.id, kind: f.kind, name: f.name, price: "", fee: "", watch: true, show: true, night: true }));
    // Er der ikke fundet en, skal den stadig kunne blive det, så det bliver ikke til "ingen"
    const place = data.get("outdoor");
    const outside = place === null || (place || "-") === (outdoor || "-") ? {} : { outdoor: place };
    return save(app, { flows: [...old, ...added], ...outside });
  };
};

/** Det, der trækker strøm hele døgnet, og hvad det koster om året. */
const hiddenView = (app, found) => {
  if (!found) return "";
  const change = (n) => (n === null || Math.abs(n) < 5 ? "" : `<br><small>${app.t(n > 0 ? "h_more" : "h_less", { w: app.num(Math.abs(n), 0) })}</small>`);
  const line = (icon, name, r) => (r ? `<tr><td>${icon} ${name}${change(r.more)}</td><td>${esc(app.num(r.watts, r.watts < 10 ? 1 : 0))} W</td><td><b>${r.cost === null ? `${kwh(app, r.kwh)}` : app.t("h_year", { cost: app.money(r.cost) })}</b></td></tr>` : "");
  return `<h2>👻 ${app.t("h_title")}</h2><div class="eat"><table>${line("🏠", app.t("h_house"), found.house)}${found.rows.map((r) => line("🔌", esc(r.name), r)).join("")}${line("❔", app.t("h_rest"), found.rest)}</table><small>${app.t("h_hint")}</small></div>`;
};

/** Det, den seneste nat blev brugt på. */
const nightView = (app, found) => {
  if (!found) return "";
  const line = (icon, name, r) => (r ? `<tr><td>${icon} ${name}</td><td>${kwh(app, r.kwh)}</td><td><b>${r.cost === null ? "" : app.money(r.cost)}</b></td></tr>` : "");
  return `<h2>🌙 ${app.t("n_title")}</h2><div class="eat"><table>${line("🏠", app.t("h_house"), found.house)}${found.rows.map((r) => line("🔌", esc(r.name), r)).join("")}${line("❔", app.t("h_rest"), found.rest)}</table><small>${app.t("n_hint")}</small></div>`;
};

/** Det seneste år mod året før, måned for måned. */
const yearsView = (app, found) => {
  if (!found) return "";
  const more = Math.round(found.now - found.before);
  const name = (m) => new Date(`${m}-15T12:00:00`).toLocaleDateString(app._hass.language || "en", { month: "short", year: "2-digit" });
  const said = [app.t(more ? (more > 0 ? "y_more" : "y_less") : "y_same", { kwh: `${app.num(Math.abs(more), 0)} kWh` })];
  if (more && found.cost !== null) said.push(app.t(found.cost > 0 ? "y_extra" : "y_save", { cost: app.money(Math.abs(found.cost)) }));
  const sum = (n) => `${app.num(n, 0)} kWh`;
  return `<h2>📆 ${app.t("y_title")}</h2><div class="eat"><p>${more > 0 ? "📈" : more ? "📉" : "➖"} ${said.join(" ")}</p>
    <table><tr><th></th><th>${app.t("y_before")}</th><th>${app.t("y_now")}</th></tr>${found.months.map((m) => `<tr><td>${esc(name(m.month))}</td><td>${sum(m.before)}</td><td><b>${sum(m.now)}</b></td></tr>`).join("")}</table>
    <small>${app.t("y_days", { n: found.days })}</small></div>`;
};

export const usageView = (app) => {
  const data = app.usage;
  if (!data) return `<div class="empty">${app.t(app.usageFailed ? "e_failed" : "loading")}</div>`;
  const rows = data.meters.filter((m) => m.show);
  const button = (key, icon, act, go = "") => (app.admin ? `<button class="btn ${go}" data-act="${act}">${icon} ${app.t(key)}</button>` : "");
  return `${bill(app, data.bill)}${monthsView(app, data)}${yearsView(app, data.years)}${data.periods.house.length ? `<h2>${app.t("u_house")}</h2>${house(app, data)}` : ""}
    ${data.periods.each.length ? `<h2>${app.t("u_each")}</h2>${rows.map((m) => meter(app, m, data.periods.each)).join("") || `<div class="empty">${app.t("u_none")}</div>`}` : ""}
    <div class="acts">${button("u_add", "＋", "usage-add", "go")}${button("u_choose", "⚙️", "usage-choose")}</div>${nightView(app, data.night)}${hiddenView(app, data.hidden)}${flowsView(app, data)}`;
};

/** Vælg, hvad der bliver vist. Alt bliver talt med, uanset om det er slået til. */
export const usageForm = (app) => {
  const { all, periods, meters } = app.usage;
  const checks = (name, keys, on) => keys.map((key) => `<label class="check"><input type="checkbox" name="${name}" value="${key}" ${on.includes(key) ? "checked" : ""}>${app.t(NAMES[key])}</label>`).join("");
  app.open(`${app.head(app.t("u_choose"))}<form><p class="sub">${app.t("u_chooseHint")}</p>
    <div class="two"><div><h3>${app.t("u_house")}</h3>${checks("house", all.house, periods.house)}</div><div><h3>${app.t("u_each")}</h3>${checks("each", all.each, periods.each)}</div></div>
    ${meters.length ? `<h3>${app.t("u_shown")}</h3>${meters.map((m, i) => `<div class="meter"><input type="checkbox" name="show" value="${i}" aria-label="${esc(m.name)}" ${m.show ? "checked" : ""}><label><input name="name" value="${esc(m.name)}" maxlength="80" aria-label="${app.t("name")}"><small>${esc(m.id)}</small></label></div>`).join("")}` : ""}
    <p class="err" role="alert"></p><div class="acts"><button class="btn go">${app.t("save")}</button><button class="btn" type="button" data-act="close">${app.t("cancel")}</button></div></form>`);
  app.onSave = (data) => {
    const [show, names] = [data.getAll("show"), data.getAll("name")];
    return save(app, { periods_house: data.getAll("house"), periods_each: data.getAll("each"), meters: meters.map((m, i) => ({ id: m.id, name: names[i], show: show.includes(String(i)) })) });
  };
};

/** Tilføj enheder. Den bedste måler på hver enhed står øverst, og resten kan findes med søgning. */
export const usageAdd = (app) => {
  const { other, meters } = app.usage;
  const line = (m) => `<label class="check" data-find="${esc(`${m.device} ${m.name} ${m.id}`.toLowerCase())}"><input type="checkbox" name="add" value="${esc(m.id)}"><span>${esc(m.device || m.name)}<small>${esc(m.device ? m.name : m.id)}</small></span></label>`;
  const best = other.filter((m) => m.best);
  const rest = other.filter((m) => !m.best);
  app.open(`${app.head(app.t("u_add"))}<form><p class="sub">${app.t("u_addHint")}</p>
    ${other.length ? `<label>${app.t("searchIt")}<input type="search" id="find" autocomplete="off"></label>` : `<div class="empty">${app.t("u_nomore")}</div>`}
    ${best.length ? `<div class="pick">${best.map(line).join("")}</div>` : ""}
    ${rest.length ? `<details ${best.length ? "" : "open"}><summary>${app.t("u_rest")}</summary><div class="pick">${rest.map(line).join("")}</div></details>` : ""}
    <p class="err" role="alert"></p><div class="acts"><button class="btn go" ${other.length ? "" : "disabled"}>${app.t("u_addChosen")}</button><button class="btn" type="button" data-act="close">${app.t("cancel")}</button></div></form>`);
  const find = app.dialog.querySelector("#find");
  if (find) find.addEventListener("input", () => {
    const words = find.value.toLowerCase().split(/\s+/).filter(Boolean);
    for (const el of app.dialog.querySelectorAll("[data-find]")) el.hidden = !words.every((w) => el.dataset.find.includes(w));
    const more = app.dialog.querySelector("details");
    if (more && words.length) more.open = true;
  });
  app.onSave = (data) => {
    const chosen = data.getAll("add");
    if (!chosen.length) return app.dialog.close();
    // Navnet er enhedens, når den har sådan et, så man slipper for "Køleskab Energi"
    const added = other.filter((m) => chosen.includes(m.id)).map((m) => ({ id: m.id, name: m.device || m.name, show: true }));
    return save(app, { meters: [...meters.map(({ id, name, show }) => ({ id, name, show })), ...added] });
  };
};

const save = async (app, settings) => {
  if (!(await app.do("settings", { settings }))) return;
  app.dialog.close();
  app.loadUsage();
};
