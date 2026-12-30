// Elbilens ladeplan: hvornår den lader, hvad det koster, og hvornår den skal køre.
const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);

export const DRIVE_CSS = `
.week { display: grid; grid-template-columns: repeat(auto-fill, minmax(120px, 1fr)); gap: 0 10px; }
.line { position: relative; height: 16px; margin: 10px 0 4px; border-radius: 8px; background: var(--line); overflow: hidden; }
.line i { position: absolute; top: 0; bottom: 0; min-width: 3px; background: var(--wm); }
`;

/** Ugedagenes navne fra mandag. Den 5. januar 2026 var en mandag. */
export const weekdays = (app) => Array.from({ length: 7 }, (_, i) => new Date(2026, 0, 5 + i, 12).toLocaleDateString(app._hass.language || "en", { weekday: "long" }));

export const driveView = (app, m) => {
  const c = m.charge;
  const id = esc(m.id);
  const [from, to] = [new Date(app.data.now).getTime(), new Date(c.until).getTime()];
  const at = (iso) => Math.min(100, Math.max(0, ((new Date(iso).getTime() - from) / (to - from)) * 100));
  const bars = c.parts.map((p) => `<i style="left:${at(p.start).toFixed(1)}%;width:${(at(p.end) - at(p.start)).toFixed(1)}%"></i>`).join("");
  const rows = c.parts.map((p) => `<br>⚡ ${app.t("dr_part", { from: app.time(p.start), to: app.clock(p.end), kwh: app.num(p.kwh, 1) })}`).join("");
  const save = c.cost !== null && c.direct !== null ? c.direct - c.cost : 0;
  const level = m.level === null ? "" : `<br>🔋 ${app.t("levelTo", { now: Math.round(m.level), to: app.num(c.goal, 0) })}`;
  const short = c.short > 0.5 ? `<div class="state no">⚠️ ${c.reach === null ? app.t("dr_short", { kwh: app.num(c.short, 0) }) : app.t("dr_reach", { n: c.reach })}</div>` : "";
  const money = c.cost === null ? "" : `<br>${esc(app.money(c.cost))}${save >= 0.05 && !c.rush ? ` · ${app.t("cheaper", { cost: app.money(save) })}` : ""}`;
  const full = !c.parts.length;
  return `<div class="best">🚗 <b>${app.t("dr_leaves", { time: app.time(c.until) })}</b>${level}${full ? `<br>✅ ${app.t("dr_full")}` : `${rows}${money}`}${c.on ? `<br>🔄 <b>${app.t("dr_on")}</b>` : ""}</div>
    ${full ? "" : `<div class="line" aria-hidden="true">${bars}</div><div class="axis"><small>${app.t("now")}</small><small>${esc(app.clock(c.until))}</small></div>`}
    ${c.guess && !full ? `<p class="sub">${app.t("dr_guess")}</p>` : ""}${short}
    <div class="acts"><button class="btn go" data-act="tour" data-id="${id}">🗓️ ${app.t("dr_tour")}</button>${full ? "" : `<button class="btn" data-act="rush" data-id="${id}" data-on="${c.rush ? 0 : 1}">${app.t(c.rush ? "dr_calm" : "dr_rush")}</button>`}</div>`;
};

/** Næste tur, når den er anderledes end ugeplanen. */
export const tourForm = (app, id) => {
  const m = app.machine(id);
  if (!m) return;
  const old = m.tour;
  // Midt på dagen, så et skift af uret aldrig flytter datoen
  const noon = new Date(`${new Date(app.data.now).toLocaleDateString("sv", app.zone())}T12:00:00Z`).getTime();
  const days = Array.from({ length: 7 }, (_, i) => {
    const day = new Date(noon + i * 864e5);
    const text = i === 0 ? app.t("dr_today") : i === 1 ? app.t("tomorrow") : esc(day.toLocaleDateString(app._hass.language || "en", { weekday: "long", day: "numeric", month: "short", timeZone: "UTC" }));
    return [day.toISOString().slice(0, 10), text];
  });
  const chosen = old ? old.day : days[1][0];
  app.open(`${app.head(`🚗 ${esc(m.name)}`)}<form><p class="sub">${app.t("dr_tourHint")}</p>
    <label>${app.t("dr_day")}<select name="day">${days.map(([v, text]) => `<option value="${v}" ${v === chosen ? "selected" : ""}>${text}</option>`).join("")}</select></label>
    <label class="check"><input type="checkbox" name="home" ${old && old.at === null ? "checked" : ""}>${app.t("dr_home")}</label>
    <div class="two" id="going"><label>${app.t("dr_at")}<input name="at" type="time" value="${old ? app.input(old.at) : "07:00"}"></label><label>${app.t("target")}<input name="target" type="number" min="10" max="100" value="${old && old.target ? old.target : ""}" placeholder="${esc(m.target)}"></label></div>
    <p class="err" role="alert"></p><div class="acts"><button class="btn go">${app.t("save")}</button>${old ? `<button class="btn" type="button" data-act="tour-off" data-id="${esc(id)}">${app.t("dr_usual")}</button>` : ""}<button class="btn" type="button" data-act="close">${app.t("cancel")}</button></div></form>`);
  const f = app.dialog.querySelector("form").elements;
  const show = () => {
    app.dialog.querySelector("#going").hidden = f.home.checked;
    f.at.required = !f.home.checked;
  };
  f.home.addEventListener("change", show);
  show();
  app.onSave = async (data) => {
    const home = data.has("home");
    if (await app.do("tour", { id, day: data.get("day"), at: home ? "" : data.get("at"), target: home ? "" : data.get("target") })) app.dialog.close();
  };
};

/** Ugeplanen i maskinens egen formular. */
export const weekForm = (app, m) => `<h3>${app.t("dr_week")}</h3><small>${app.t("dr_weekHint")}</small>
  <div class="week">${weekdays(app).map((name, i) => `<label>${esc(name)}<input type="time" name="day_${i}" value="${app.input((m.days || [])[i])}"></label>`).join("")}</div>
  <div id="smart"><label class="check"><input type="checkbox" name="smart" ${m.smart ? "checked" : ""}>🪄 ${app.t("dr_smart")}</label><small>${app.t("dr_smartHint")}</small>
    <label class="check"><input type="checkbox" name="split" ${m.split === false ? "" : "checked"}>${app.t("dr_split")}</label></div><small id="smartno">${app.t("dr_needSwitch")}</small>`;
