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

export function unusual(runs,now) {
  const groups=new Map();
  for(const r of runs) {
    const age=now-Date.parse(r.start);
    if(!(age>=0 && age<28*86400000 && Number.isFinite(r.kwh) && r.kwh>0)) continue;
    const key=r.machine||r.name;
    if(!groups.has(key)) groups.set(key,[]);
    groups.get(key).push(r);
  }
  const out=[];
  for(const list of groups.values()) {
    if(list.length<4) continue;
    const [last,...prior]=list.sort((a,b)=>Date.parse(b.start)-Date.parse(a.start));
    const values=prior.map(x=>x.kwh).sort((a,b)=>a-b);
    const mid=Math.floor(values.length/2);
    const usual=(values[mid]+values[values.length-1-mid])/2;
    const extra=last.kwh-usual;
    if(extra>=0.1 && last.kwh>=usual*1.25) out.push({last,usual,extra,n:prior.length});
  }
  return out.sort((a,b)=>b.extra-a.extra)[0];
}

export function example(da) {
  const t=(dk,en)=>da?dk:en;
  const h={states:{},user:{id:"example"},config:{time_zone:"UTC"}};
  const today="2028-04-03";

  return {sample:true,_hass:h,lang:!da,money:n=>n.toFixed(2)+" kr.",data:{month:{kwh:15,cost:30},price:2,now:today+"T12:00:00Z",
    runs:[1.6,1,1,1].map((kwh,i)=>({name:t("Vask","Laundry"),start:new Date(Date.parse(today)-i*86400000).toISOString(),kwh}))}};
}

export function openPlanner(app) {
  const h=app._hass, {month,runs,price,now}=app.data;
  const {section,t,input,live,node,advice}=panel(h,app.lang?"Energy budget":"Energibudget",!app.lang, {app:"WattMate",sample:!!app.sample,start:["Registrér kørsler og tilføj en elpris for at se sparemuligheder.","Record runs and add a power price to see saving opportunities."],help:["Prøv én kørsel mindre pr. uge. Prognosen forudsætter uændret pris og forbrugsmønster.","Try one less run per week. Forecasts assume a constant rate and usage pattern."],demo:danish=>openPlanner(example(danish))});
  const date=new Date(now).toLocaleDateString("sv-SE",{timeZone:h.config?.time_zone}).split("-").map(Number);
  const days=new Date(date[0],date[1],0).getDate();
  const box=section(t("Månedsprognose","Month forecast"),"box");
  node(box,"p",t("Starter med registrerede kørsler. Indtast husets samlede tal for en hel regning. Samme daglige gennemsnit resten af måneden.","Starts with recorded runs. Enter household totals for a full bill. Assumes the same daily average."));
  const energy=input(box,t("kWh indtil nu","kWh so far"),month.kwh,"number");
  const cost=input(box,t("Forbrug i penge indtil nu","Energy cost so far"),month.cost,"number");
  cost.min="-10000000";
  const fixed=input(box,t("Faste månedlige gebyrer","Monthly fees"),0,"number");
  live(box,()=> (+energy.value*days/date[2]).toFixed(1)+" kWh · "+app.money(+cost.value*days/date[2]+ +fixed.value));
  const history=section(t("Stigninger de sidste 7 døgn mod ugen før","Increases over the preceding week"),"history");
  const rows=trend(runs,Date.parse(now));
  const odd=unusual(runs,Date.parse(now));
  advice("watt",[
    odd && ["spike",odd.last.name+" · +"+odd.extra.toFixed(2)+" kWh",t("Seneste kørsel mindst 25 % over medianen for ","Latest run at least 25% above median of ")+odd.n+t(" tidligere kørsler på 28 dage. Tjek program og fyldning."," previous runs in 28 days. Check program and load.")],
    rows.length && ["week",rows[0][0]+" · +"+rows[0][1].toFixed(2)+" kWh",t("Største stigning mod sidste uge. ","Largest weekly increase. ")+(price>0?t("Tilbage til forrige niveau ved aktuel pris ≈ ","Returning to prior usage at current price ≈ ")+app.money(rows[0][1]*price):t("Tjek antal kørsler.","Check the number of runs."))],
  ],t("Ingen registrerede stigninger. En afvigelse kræver mindst fire kørsler.","No recorded increases. Detecting an anomaly requires at least four runs."));
  node(history,"p",t("Kun viste kørsler, inkl. skøn. Manglende kørsler tæller som nul.","Listed runs only, including estimates. Missing runs count as zero."));
  for(const [name,n] of rows) node(history,"p",name+" +"+n.toFixed(2)+" kWh");
  if(!rows.length) node(history,"p",t("Ingen registreret stigning.","No recorded increase."));
  const sim=section(t("Hvad kan jeg spare?","How much can I save?"),"sim");
  const top=runs.find(r=>r.name===rows[0]?.[0]);
  if(top) node(sim,"p",t("Prøv én kørsel mindre med ","Try one less run of ")+top.name);
  const use=input(sim,t("kWh pr. gang","kWh per run"),top?.kwh??1,"number");
  const count=input(sim,t("Færre kørsler pr. uge","Runs avoided per week"),1,"number");
  const rate=input(sim,t("Pris pr. kWh","Price per kWh"),price??"","number");
  rate.min="-10000";
  const months=input(sim,t("Antal måneder","Months"),12,"number");
  months.min="1";months.max="360";months.step="1";
  const investment=input(sim,t("Engangsudgift","Upfront expense"),0,"number");
  live(sim,()=>{
    const monthly=use.value*count.value*52/12,saving=monthly*rate.value;
    return [app.money(saving)+t(" pr. måned"," per month"),(months.value*monthly).toFixed(1)+" kWh",t("Netto ","Net ")+app.money(months.value*saving-investment.value),
      +investment.value>0?(saving>0?t("Tilbagebetalt efter måneder · ","Payback in months · ")+Math.ceil(investment.value/saving):t("Ingen tilbagebetaling","No payback")):""].filter(Boolean).join(" · ");
  });
}
