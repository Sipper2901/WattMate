// Fanen Live: hvad hver enhed bruger lige nu. Tallene kommer fra Home Assistant, når de skifter.
const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
const FACTOR = { W: 1, kW: 1000, MW: 1e6 };
const IDLE = 0.5; // W. Under det er enheden slukket

export const LIVE_CSS = `
.live { display: flex; flex-direction: column; }
.live > * { display: grid; grid-template-columns: 1fr auto; gap: 2px 12px; width: 100%; min-height: 56px; padding: 9px 0; border: 0; border-bottom: 1px solid var(--line); background: none; color: inherit; font: inherit; text-align: left; align-items: center; }
.live > [hidden] { display: none; }
.live .n { overflow-wrap: anywhere; } .live small { display: block; } .live .w { text-align: right; font-variant-numeric: tabular-nums; }
.live i { grid-column: 1 / -1; height: 8px; border-radius: 4px; background: var(--wm-soft); overflow: hidden; } .live i b { display: block; height: 100%; border-radius: 4px; background: var(--wm); transition: width 0.4s; }
.live .rest { order: 9000; } @media (prefers-reduced-motion: reduce) { .live i b { transition: none; } }
`;

/** Watt lige nu. null = den svarer ikke. En enhed bruger ikke mindre end nul. */
export const wattsOf = (state) => {
  const factor = state && FACTOR[state.attributes.unit_of_measurement];
  const n = factor ? Number(state.state || NaN) * factor : NaN;
  return Number.isFinite(n) ? Math.max(0, n) : null;
};

/** Rækkefølge, sum og det, huset bruger ud over enhederne. */
export const measure = (rows, states, house) => {
  const all = rows.map((r) => ({ id: r.id, watts: wattsOf(states[r.id]) })).sort((a, b) => (b.watts ?? -1) - (a.watts ?? -1));
  const sum = all.reduce((n, r) => n + (r.watts || 0), 0);
  return { all, sum, on: all.filter((r) => r.watts >= IDLE).length, rest: house === null ? null : Math.max(0, house - sum), top: Math.max(...all.map((r) => r.watts || 0), 1) };
};

const text = (app, n) => (n === null ? "–" : `${app.num(n, n > 0 && n < 10 ? 1 : 0)} W`);
const price = (app, n) => (n === null || n < IDLE || app.data.price === null ? "" : app.t("perHour", { cost: app.money((n / 1000) * app.data.price) }));
const shown = (app) => app.liveData.rows.filter((r) => r.show);

export const liveView = (app) => {
  if (!app.liveData) return `<div class="empty">${app.t(app.liveFailed ? "e_failed" : "loading")}</div>`;
  const rows = shown(app);
  const line = (r) => `<button data-act="live-info" data-id="${esc(r.id)}"><span class="n"><b>${esc(r.name)}</b><small>${esc(r.room)}</small></span><span class="w"><b></b><small></small></span><i><b></b></i></button>`;
  const choose = app.admin && app.liveData.rows.length ? `<button class="btn" data-act="live-choose">⚙️ ${app.t("u_choose")}</button>` : "";
  if (!rows.length) return `<div class="empty"><div class="ico">🔌</div><p>${app.t("l_none")}</p></div><div class="acts">${choose}</div>`;
  return `<div class="used"><div class="stat" data-live="house"></div><div class="stat" data-live="sum"></div></div>
    <h2>${app.t("l_each")}</h2><div class="live">${rows.map(line).join("")}<div class="rest" hidden><span class="n"><b>${app.t("l_rest")}</b><small>${app.t("l_restHint")}</small></span><span class="w"><b></b><small></small></span></div></div>
    <div class="acts"><button class="btn" data-act="live-off" aria-expanded="${!!app.liveOff}" hidden></button>${choose}</div><p class="sub">${app.t("l_hint")}</p>`;
};

/** Skift kun tallene, så intet mister fokus. Rækkefølgen er CSS, så knapperne bliver, hvor de er. */
export const liveNumbers = (app) => {
  const box = app.shadowRoot.querySelector(".live");
  if (!box || !app.liveData) return;
  const house = app.watts();
  const { all, sum, on, rest, top } = measure(shown(app), app._hass.states, house);
  const put = (el, n) => {
    el.querySelector(".w b").textContent = text(app, n);
    el.querySelector(".w small").textContent = price(app, n);
  };
  const els = new Map([...box.querySelectorAll("[data-id]")].map((el) => [el.dataset.id, el]));
  all.forEach(({ id, watts }, i) => {
    const el = els.get(id);
    if (!el) return;
    put(el, watts);
    el.style.order = i;
    el.hidden = !app.liveOff && !(watts >= IDLE);
    el.querySelector("i b").style.width = `${(((watts || 0) / top) * 100).toFixed(1)}%`;
  });
  const left = box.querySelector(".rest");
  left.hidden = rest === null || rest < IDLE;
  if (rest !== null) put(left, rest);
  const tile = (key, name, n, more) => {
    const el = app.shadowRoot.querySelector(`[data-live=${key}]`);
    el.hidden = n === null;
    el.innerHTML = `<small>${name}</small><b>${esc(text(app, n))}</b><span>${esc(price(app, n))}</span><small>${more}</small>`;
  };
  tile("house", app.t("u_house"), house, "");
  tile("sum", app.t("l_sum"), sum, app.t(on === 1 ? "l_on1" : "l_on", { n: on }));
  const button = app.shadowRoot.querySelector("[data-act=live-off]");
  button.hidden = on === all.length;
  button.textContent = app.t(app.liveOff ? "l_hide" : "l_show", { n: all.length - on });
};

/** Vælg selv. Det, man slår til eller fra, bliver husket, og nye enheder kommer med af sig selv. */
export const liveForm = (app) => {
  const { rows } = app.liveData;
  app.open(`${app.head(app.t("l_choose"))}<form><p class="sub">${app.t("l_chooseHint")}</p>
    ${rows.map((r) => `<label class="check"><input type="checkbox" name="show" value="${esc(r.id)}" ${r.show ? "checked" : ""}><span>${esc(r.name)}<small>${esc([r.room, r.id].filter(Boolean).join(" · "))}</small></span></label>`).join("")}
    <p class="err" role="alert"></p><div class="acts"><button class="btn go">${app.t("save")}</button><button class="btn" type="button" data-act="close">${app.t("cancel")}</button></div></form>`);
  app.onSave = async (data) => {
    const on = data.getAll("show");
    // Kun det, der er ændret, skal låses. Resten følger stadig WattMates eget valg
    const changed = rows.filter((r) => r.show !== on.includes(r.id)).map((r) => ({ id: r.id, show: !r.show }));
    const kept = app.data.settings.live.filter((r) => !changed.some((c) => c.id === r.id)).map(({ id, show }) => ({ id, show }));
    if (!(await app.do("settings", { settings: { live: [...kept, ...changed].slice(-300) } }))) return;
    app.dialog.close();
    app.loadLive();
  };
};
