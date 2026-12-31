import { panel } from "./planner-ui.js";
export function trend(runs,now) {
  const change = new Map();
  for(const r of runs) {
    const age = (now-Date.parse(r.start))/86400000;
    if(!(age>=0 && age<14 && Number.isFinite(r.kwh))) continue;
    change.set(r.name,(change.get(r.name)||0)+(age<7 ? r.kwh : -r.kwh));
  }
  return [...change].filter(([,n])=>n>0.005).sort((a,b)=>b[1]-a[1]);
}

export function openPlanner(app) {
  const h=app._hass, {month,runs,price,now}=app.data;
  const {section,t,input,live,node}=panel(h,app.lang?"Energy budget":"Energibudget",!app.lang);
  const date=new Date(now).toLocaleDateString("sv-SE",{timeZone:h.config?.time_zone}).split("-").map(Number);
  const days=new Date(date[0],date[1],0).getDate();
  const box=section(t("Månedsprognose","Month forecast"));
  node(box,"p",t("Starter med registrerede kørsler. Indtast husets samlede tal for en hel regning. Samme daglige gennemsnit resten af måneden.","Starts with recorded runs. Enter household totals for a full bill. Assumes the same daily average."));
  const energy=input(box,t("kWh indtil nu","kWh so far"),month.kwh,"number");
  const cost=input(box,t("Forbrug i penge indtil nu","Energy cost so far"),month.cost,"number");
  cost.min="-10000000";
  const fixed=input(box,t("Faste månedlige gebyrer","Monthly fees"),0,"number");
  live(box,()=> (+energy.value*days/date[2]).toFixed(1)+" kWh · "+app.money(+cost.value*days/date[2]+ +fixed.value));
  const history=section(t("Stigninger de sidste 7 døgn mod ugen før","Increases over the preceding week"));
  const rows=trend(runs,Date.parse(now));
  node(history,"p",t("Kun viste kørsler, inkl. skøn. Manglende kørsler tæller som nul.","Listed runs only, including estimates. Missing runs count as zero."));
  for(const [name,n] of rows) node(history,"p",name+" +"+n.toFixed(2)+" kWh");
  if(!rows.length) node(history,"p",t("Ingen registreret stigning.","No recorded increase."));
  const sim=section(t("Hvad kan jeg spare?","How much can I save?"));
  const top=runs.find(r=>r.name===rows[0]?.[0]);
  if(top) node(sim,"p",t("Prøv én kørsel mindre med ","Try one less run of ")+top.name);
  const use=input(sim,t("kWh pr. gang","kWh per run"),top?.kwh??1,"number");
  const count=input(sim,t("Færre kørsler pr. uge","Runs avoided per week"),1,"number");
  const rate=input(sim,t("Pris pr. kWh","Price per kWh"),price??"","number");
  rate.min="-10000";
  live(sim,()=>app.money(+use.value*count.value*rate.value*52/12)+t(" pr. måned"," per month"));
}
