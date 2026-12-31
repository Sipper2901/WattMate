# WattMate

🇬🇧 [Read this in English](README.en.md)

[![Release](https://img.shields.io/github/v/release/Sipper2901/WattMate)](https://github.com/Sipper2901/WattMate/releases)

**Kør de store maskiner, når strømmen er billigst.** WattMate finder det bedste tidspunkt til hver maskine, siger til, når den skal startes, og viser, hvad du har sparet.

<img src="docs/nu.png" width="260" alt="Elprisen nu og dine maskiner"> <img src="docs/planlaeg.png" width="260" alt="Planlæg opvaskemaskinen"> <img src="docs/historik.png" width="260" alt="Historik og besparelse">

## Hvad den kan

- 🇩🇰 **Finder din elpris selv.** Vælg din elaftale, og få prisen med nettarif, afgifter og moms.
- ⚡ **Billigste tid til hver maskine.** Fx vaskemaskine, opvaskemaskine, elbil og 3D-printer.
- 🎉 **Næsten gratis strøm.** Få besked, når strømmen koster under 10 øre med det hele, eller når den koster under 0 kr. Grænsen kan du selv ændre.
- 🌙 **Sidste nat.** Under *Forbrug* ser du, hvad natten blev brugt på fra kl. 23 til kl. 6, enhed for enhed.
- 🔥 **Glemt tændt?** Kører noget meget længere, end det plejer, får du besked. WattMate lærer selv, hvad der er normalt for hver enhed.
- 📆 **Året mod året før.** Se måned for måned, om du bruger mere eller mindre end sidste år, og hvad forskellen svarer til i kroner.
- 👻 **Skjult strømforbrug.** Under *Forbrug* ser du, hvad der trækker strøm hele døgnet, og hvad det koster om året. Begynder noget at bruge klart mere end for fire uger siden, får du besked.
- 🔋 **Husbatteri.** Skriv batteriets størrelse under tandhjulet, så viser WattMate, hvornår det betaler sig at lade op og at bruge af det. Den styrer ikke selv batteriet, men sender hændelsen `wattmate_battery` med `do` (`charge`, `use` eller `rest`), som en automation kan bruge.
- 🌿 **Eller den grønneste tid.** Vælg under tandhjulet, om den bedste tid er den billigste, den, der udleder mindst CO₂, eller lidt af begge dele. Tallene er Energinets prognose for resten af i dag og i morgen, og de bliver først hentet, når du har valgt det. Kun i Danmark.
- 📟 **Du vælger selv, hvad der har en måler.** Så ser WattMate, når maskinen kører, og lærer dens rigtige forbrug.
- ☀️ **Din egen sol først.** Har du solceller i Home Assistants energi-overblik, regnes solstrømmen med, så maskinerne kører, når den er der.
- 🚗 **Elbilen.** Vælg føleren med bilens batteri, så lades der kun det, der mangler, på de billigste timer. Styrer Home Assistant laderen, stopper den ved dit mål.
- 🗓️ **Ladeplan til elbilen.** Skriv, hvornår bilen skal køre hver ugedag, så tænder og slukker WattMate selv laderen i de billigste timer inden da. Du ser planen, prisen og hvor fuld bilen når at blive. Skal du et andet sted hen i morgen, så tryk **Næste tur**, og har du travlt, så tryk **Lad nu**. Du får besked, hvis bilen ikke kan nå målet, eller hvis den ikke er sat til om aftenen.
- 💰 **Hvad koster det?** Se prisen lige nu på et bad, en vask, en time med ovnen og meget mere, med strøm, vand og varmt vand, og hvornår det er billigst det næste døgn. Tilføj selv spabadet eller havepumpen.
- 🔌 **Ikke alt på én gang.** Sæt en grænse i kW, så venter de store maskiner på hinanden.
- 🎙️ **Spørg Assist:** *Hvornår skal jeg vaske?*, *Hvad koster strømmen?* eller *Start opvaskemaskinen, når strømmen er billigst*.
- ✏️ **Uden måler bruges et skøn**, som du kan rette. Tryk *Startet nu*, når du starter maskinen.
- 🔔 **Besked på telefonen**, når det er tid, og når en maskine med måler er færdig.
- ▶️ **Start den selv**, hvis Home Assistant kan tænde maskinen, og kun når du har planlagt det.
- 🍽️ **Opvaskemaskinen på ét tryk.** Tryk *Tilføj den*, så er den sat op. Bagefter er der knapper som *Start kl. 01.00* med prisen på, og den billigste står øverst. Under *Andet tidspunkt* vælger du selv, og sætter, hvornår den senest skal være færdig. Du ser prisen for det billigste tidspunkt nat, morgen, eftermiddag og aften, og for hver halve time det næste døgn. Bosch, Siemens og andre med Home Connect findes af sig selv.
- ⭐ **Dit favoritprogram** bliver altid brugt. *Se alle programmer* viser tid, strøm og pris for hvert program.
- 🔎 **Skøn efter din egen model.** Home Connect melder modelnummeret, og WattMate finder selv producentens EU-datablad (Bosch, Siemens, Neff og Gaggenau). Eco er databladets tal, og de andre programmer er skøn ud fra det. For andre mærker kan du skrive tallet fra energimærket.
- 📡 **Live.** Se, hvad hver enhed bruger lige nu, i watt og kroner i timen. Den, der bruger mest, står øverst, og tallene skifter af sig selv. Kender WattMate husets måler, ser du også, hvor meget resten af huset bruger. Enheder, der måler watt, kommer selv med, og du kan slå dem fra, du ikke vil se.
- 🧾 **Brugt strøm i kWh og kroner** for hele huset og hver enhed med en måler: i dag, 24 timer, 7 og 30 dage, 3, 6 og 12 måneder. Vælg selv, hvad der vises. Det, du slår fra, bliver stadig talt med.
- 📅 **Måned for måned.** Se, hvad hver måned har kostet det seneste år, og hvor meget dyrere eller billigere denne måned bliver.
- 🚨 **Besked, når regningen bliver for høj.** Skriv under tandhjulet, hvad strømmen højst må koste om måneden. Så får du besked, når måneden ser ud til at ende over det.
- 💧 **Vand og varme** i de samme perioder. Vælg jeres måler af vand, fjernvarme eller gas under *Forbrug*, og skriv prisen pr. m³ eller kWh og det faste beløb om året. Så ser du måneden indtil nu, et skøn for hele måneden og sidste måned. Tryk *Måned for måned* for at se det seneste år, og sæt en grænse, så får du besked, når regningen ser ud til at blive højere. Måler Home Assistants energi-overblik det allerede, kommer det med af sig selv.
- 🔎 **Vandprisen fundet for dig.** Tryk *Find vandprisen hjemme*, eller skriv en adresse i Danmark. WattMate finder jeres vandværk, prisen og det faste beløb, tjekker den hver uge og siger til, når den ændrer sig. Spildevand er ikke med, så skriv det beløb fra regningen.
- 🌡️ **Varmen mod vejret.** Bruger I mere varme, eller er det bare koldere? Vælg en måler af temperaturen ude, så regner WattMate vejret fra og viser, om de sidste fire uger er bedre eller dårligere end samme tid sidste år. Er der ikke målt et år endnu, bliver der sammenlignet med tiden før.
- 📈 **Usædvanligt stort forbrug.** Bruger I pludselig langt mere vand eller varme end normalt, får du besked næste morgen.
- 🚰 **Løber vandet hele natten?** Er der brugt vand i hver eneste time mellem kl. 0 og 5, får du besked om morgenen. Det er tit et toilet, der løber.
- 🔌 **Andre mærker** virker også: vælg den kontakt, knap eller det script, der starter maskinen, og evt. listen med programmer.
- 🪄 **Helt af sig selv.** Slå automatik til, så bliver den planlagt til den billigste tid, når den er fyldt og klar.
- 🧺 **Vaskemaskinen**, du selv starter: se, hvornår det er billigst, hvor lang udskudt start du skal vælge, og få besked, når det er nu.
- 🚦 **Dine egne farver og grænser for elprisen.** Vælg en farve til billig, normal og dyr, og hvad strømmen må koste, før den er det. Tryk på *Farver og grænser* under priserne.
- 🎨 **Priskort i flere udgaver** med dine egne farver.
- 🌙 **Dine regler.** Vælg, hvornår den skal være færdig, og hvornår den ikke må larme.
- 💰 **Pris og besparelse** for hver kørsel. Målt og skønnet står hver for sig.
- 📊 **Elprisen time for time** for i dag og i morgen med billigste og dyreste time. Morgendagens priser hentes af sig selv, så snart de er der. Du kan også få en morgenbesked med dagens billigste timer, hvis du vil.
- 💾 **Eksport og import.** Hent alt som én fil under tandhjulet, og hent det ind igen her eller i et andet Home Assistant.
- 🎨 **Dit eget udseende.** Tryk på paletten øverst, og vælg farve, stil og lys eller mørk. Det følger dig på alle skærme.

Under **Hvad koster det?** kan du sammenligne to apparaters årlige strømforbrug. Indtast gennemsnitspris pr. kWh og pris for udskiftning. Beregningen ser kun på el ved uændrede priser.

## ✨ Alle Mate-apps under ét

Åbn **✨ → Tilpas forsiden**. Vælg favoritter, stor tekst, enkel visning, dagens plan og månedens besparelse. Valgene gælder alle opdaterede Mate-apps for din bruger i denne browser. Enkel visning gemmer de øvrige genveje under **Alle funktioner**. Brug **Nulstil visning** for at vende tilbage.

Tryk på ✨ øverst. Menuen er den samme i alle syv apps og viser kun det, dine apps kan bruge.

- ☀️ **I dag.** Det vigtigste fra alle apps ét sted. Om aftenen viser den også, hvad der er åbent eller tændt, før I går i seng.
- 📷 **Scan hvad som helst.** Tag et billede af en kvittering, en flaske, en rulle filament, en pakkebesked eller et typeskilt, så åbner den rigtige app med felterne udfyldt. Det kræver en AI, der kan se billeder. Billedet sendes kun til den, du har valgt i Home Assistant.
- 🎉 **Gæster** og 🧳 **Vi rejser.** Ét tryk gør alle apps klar til gæsterne eller sætter hjemmet på pause, til I er hjemme igen.
- 💰 **Sparet.** Hvad apps'ene har sparet dig for denne måned og i år. Skøn er markeret.
- 🔔 **Beskeder.** Ro om natten, vent til jeg er hjemme, og flere beskeder samlet til én. Røg, vand, ure og andet, der haster, kommer altid igennem.
- 🔎 **Søg i det hele.** Skriv fx *boremaskine*, så leder den i alle dine Mate-apps på én gang.
- 📅 **Ugens overblik.** Affald, aftaler, opgaver, aftensmad, fødselsdage og garanti de næste syv dage. Vælg en telefon, så kommer det også som én besked om ugen.
- ↩️ **Fortryd.** Når du sletter noget, er der en knap til at lægge det tilbage lige bagefter.
- 🚀 **Kom i gang.** Se, hvad appen selv har fundet i dit Home Assistant, og sæt det op med ét tryk.
- 🌙 **Godnat.** Det sidste, før I går i seng: hvad der er åbent eller tændt, hvad der sker i morgen, og hvad der skal op af fryseren.
- 🩺 **Sundhedstjek.** Ét tryk viser, om alle apps har det godt, og hvad du kan gøre, hvis noget driller. Kan en app ikke gemme eller hente data i et døgn, får du besked på den telefon, du vælger.
- 💾 **Backup af alle apps.** Ét tryk giver én fil med det hele fra alle dine Mate-apps, også fotos, kvitteringer og 3D-modeller. Når du henter den ind igen, ser du først, hvad der er i den, og vælger, hvilke apps den skal bruges til. Adgangskoder og nøgler er ikke med. Gem filen et sted, hvor kun du kan komme til den.
- 🗓️ **Backup af sig selv.** Slå det til, så bliver der gemt en backup hver uge i mappen `mates_backup` ved siden af din opsætning, og de fire nyeste bliver gemt. Tryk *Prøv*, så ser du, om den kan bruges, uden at noget bliver ændret. Tag en kopi ned på din computer en gang imellem, for mappen ligger på den samme disk.

Går noget galt i længere tid, fx fordi en valgt telefon ikke findes mere, elprisen ikke kommer, eller din elaftale er væk fra listen, står det under **Indstillinger → Reparationer** i Home Assistant. Det forsvinder af sig selv, når det er i orden igen.

### Spørg Mate og privatliv

Åbn ✨ → Spørg Mate. Prøv fx *Hvad sker der i morgen?* eller *Hvad haster?* Du kan også vælge en af de seks knapper. Svarene bruger det overblik, som allerede er hentet. Spørgsmålet bliver i browseren. Sammenfald betyder samme starttid i ugeoversigten. Assistenten ændrer ingen indstillinger.

Under ✨ → Privatliv kan du se den valgte billedtjeneste. Tjek den før du scanner. Den kan sende billeder uden for hjemmet. Mate holder op til fire midlertidige scanninger i hukommelsen. Hver scanning kan kun bruges af samme bruger og i højst fem minutter. En bon, der er sendt videre til en app, følger den apps opbevaring.

Til en fælles skærm kan du skjule detaljer i kortet. Det er en visningsindstilling. Brug en konto med passende rettigheder på delte enheder.

```yaml
type: custom:mates-card
private: true
```

Opdatér alle installerede Mate-apps sammen, genstart Home Assistant og genindlæs browseren. Gendannelse kræver, at du bekræfter dit valg. Hvis en anden fil er blevet åbnet, eller der er gået en time, skal du vælge filen igen. Opbevar backupfiler privat. Brug kun opdigtede oplysninger i fejlrapporter.

### Planlæg på tværs af apps

Åbn **✨ → Fælles planer**, vælg Gæster, Inden ferien eller Vedligeholdelse, og vælg en dato inden for de næste syv dage. Listen tilpasser sig de tilsluttede apps og viser dagens punkter fra ugeoversigten. Pilen åbner en app, hvis den har sit eget panel.

Et flueben ændrer kun listen. Som standard gemmes flueben for din bruger i denne browser. Uden lokal lagring gælder de kun i det åbne vindue.

**På flere enheder** kan du vælge **Synkronisering på denne enhed → Slå synkronisering til** i Fælles planer på hver enhed med samme Home Assistant-konto. Lokale flueben føjes til kontoens eksisterende trin. Home Assistant gemmer kun de afkrydsede trin med dato og liste pr. konto, uden aftaletekster. Vinduet viser i dag og de næste seks dage.

Når synkronisering er slået til, vises nye flueben og fjernede markeringer automatisk i åbne lister på samme konto. Vælg **Vis kun det, der mangler** for at skjule de færdige trin. Slå filteret fra for at rette et flueben.

Du kan også vælge **Hent seneste flueben**. Ved forbindelsesfejl skal du hente de seneste flueben og tjekke ændringen. **Brug kun denne browser** starter en tom lokal liste og bevarer kontoens trin. Opdatér alle installerede Mate-apps og genstart Home Assistant, hvis valget mangler.

I **✨ → Ugen** kan du filtrere efter app og se samtidige starttider. Markeringen kræver samme dato og klokkeslæt i mindst to apps. Den tager ikke højde for varighed.

### Adgang til fællesmenuen

Som Home Assistant-administrator kan du åbne ✨ → Privatliv → Adgang til fællesmenuen. Vælg en konto og gem ét af disse valg.

- **Almindelig adgang** er standard for eksisterende og nye konti.
- **Kun antal** viser hvor mange punkter der er vigtige i dag. Serveren udelader detaljer og afviser handlinger, søgning og scanning i fællesmenuen.
- **Kun antal i 1, 8 eller 24 timer** lukker automatisk adgangen bagefter.
- **Ingen adgang** lukker også for antallet.

Valget gælder ✨ og mates-card på tværs af de opdaterede apps. Administratorer har altid adgang. Indstillingerne begrænser ikke adgangen direkte til hver app, til notifikationer eller til resten af Home Assistant. Luk åbne visninger efter en ændring, da allerede hentede oplysninger kan være synlige indtil næste indlæsning. Opdatér alle installerede Mate-apps sammen før brug.

Vælg ✨ → Prøv med eksempler for at finde sammenfald i en fiktiv kalender uden at ændre noget i hjemmet.

I **Sundhedstjek** kan du kopiere en rapport med faste kategorier og antal. Den udelader navne, enheds-id’er og logtekst. Læs den før deling.

## Sammen med de andre Mate-apps

- ⚠️ **[FixMate](https://github.com/Sipper2901/FixMate):** Bruger en maskine mindst 30 % mere strøm end normalt, kommer der en opgave.
- 🔁 **[FixMate](https://github.com/Sipper2901/FixMate)** kan også tælle kørsler, så du får besked om service efter fx 50 vaske.
- 🖨️ **[PrintMate](https://github.com/Sipper2901/PrintMate)** og **[MenuMate](https://github.com/Sipper2901/MenuMate)** spørger WattMate om det billigste tidspunkt til lange prints og langtidsretter.
- 🏠 **[RoomMate](https://github.com/Sipper2901/RoomMate)** får en bjælke nederst med forbrug og pris lige nu. Tryk på opvaskemaskinen i huset for at starte eller planlægge den.
- 🧊 **[RoomMate](https://github.com/Sipper2901/RoomMate)** og **[PostMate](https://github.com/Sipper2901/PostMate)** viser, hvilke maskiner der kører.

Du behøver ikke de andre apps. Er en af dem ikke installeret, vises det, der hører til den, slet ikke.

## Installation

1. Åbn Marketplace (tidligere HACS) i Home Assistant, tryk på de tre prikker, og vælg **Brugerdefinerede repositories**.
2. Tilføj `https://github.com/Sipper2901/WattMate` som **Integration**, hent WattMate, og genstart. Kræver Home Assistant 2026.2 eller nyere.
3. Gå til **Indstillinger → Enheder og tjenester → Tilføj integration**, og vælg **WattMate**.
4. Åbn **WattMate** i menuen, og vælg din elpris og dine telefoner under tandhjulet.
5. Tilføj dine maskiner, og vælg måleren på dem, der har en.

## Elprisen

**I Danmark:** Tryk på **Find min elaftale**. WattMate finder dit netselskab ud fra hjemmets placering i Home Assistant. Passer det ikke, så skriv din adresse. Vælg derefter elselskab og aftale. Prisen er med tillæg, nettarif, Energinets tariffer, elafgift og moms, og du kan se, hvad hver time består af. Abonnementer er ikke med i prisen pr. kWh. Priserne hentes hver dag, så nye nettariffer, afgifter og tillæg kommer med af sig selv, og WattMate skriver, når de ændrer sig, eller hvis din aftale ikke findes mere. Har du en fast pris eller skrevet tallene selv, skal du selv rette dem.

Priser og aftaler kommer fra [Strømligning](https://stromligning.dk) (CC BY-NC 4.0). Sammenlign med din regning, for en aftale kan have særlige vilkår. Vandprisen kommer fra [Vandrapport.dk](https://vandrapport.dk), som læser den i vandværkernes egne takstblade. CO₂-prognosen kommer fra [Energi Data Service](https://www.energidataservice.dk) (Energinet).

**Med en sensor:** WattMate kan også bruge de priser, Home Assistant allerede har. Listen under tandhjulet viser alle sensorer med priser time for time eller kvarter for kvarter i attributterne, og Home Assistants egen **Nord Pool**.

Har din sensor kun den rå pris, så skriv moms, tillæg og nettarif under *Moms, tillæg og nettarif*. Nettariffen kan være forskellig over dagen og mellem sommer og vinter. Har sensoren alt med, så lad felterne være tomme.

## Målere

- En sensor med **watt lige nu** er bedst. En tæller i **kWh** kan også bruges, hvis den opdaterer tit.
- En maskine tæller som i gang over 10 watt og som færdig, når den ikke har brugt noget i nogle minutter. Begge dele kan ændres.
- Efter første målte kørsel bruger WattMate maskinens eget forbrug, også hvornår i kørslen den bruger mest.

- Øverst på siden *Forbrug* står **regningen**: strømmen indtil nu, et skøn for hele måneden og sidste måned. Elaftalens abonnement er med, og netselskabets kan skrives under tandhjulet. Med *Sammenlign elaftaler* ser du, hvad de billigste aftaler med timepris ville koste med jeres forbrug. Har I fået et tilbud, så skriv den faste pris eller tillægget ind, og se måned for måned, hvad jeres eget forbrug ville have kostet med den aftale.
- Siden *Forbrug* bruger Home Assistants egen statistik. Enhederne fra energi-overblikket er med fra start, og resten føjes til med *Tilføj enhed*. Tallene går kun så langt tilbage, som Home Assistant har målt.

## Handlinger

| Handling | Hvad den gør |
|---|---|
| `wattmate.set_departure` | Fortæller, at elbilen (`machine`) næste gang skal køre `at` og evt. lades til `target` procent, eller at den bliver hjemme en `day`. Uden dem gælder ugeplanen igen |
| `wattmate.get_best_time` | Svarer med den billigste start for en `machine`, eller for et antal `hours` og `kwh`, evt. færdig senest `ready` |
| `wattmate.plan` | Planlægger en `machine` til den billigste tid. Med `start_it` bliver den tændt |
| `wattmate.start` | Starter en `machine` nu, evt. med et `program` |

Hændelsen `wattmate_run_done` sendes, når en maskine med måler er færdig. Der er også sensorer for prisen nu, prisniveau, næste planlagte start og månedens besparelse.

## Godt at vide

- **Fejlrapport:** driller noget, så åbn *Indstillinger → Enheder & tjenester → WattMate → ⋮ → Download diagnostik*. Filen viser, hvordan appen er sat op, men ingen navne, adresser, noter eller koder.
- **Lad ikke maskiner køre uden opsyn, hvis manualen siger nej.** WattMate tænder kun det, du selv har valgt og planlagt.
- Mange maskiner starter ikke af, at en stikkontakt tændes. Prøv det, før du regner med det.
- **Sparet** er forskellen mellem det, kørslen kostede, og det, den ville have kostet til dagens gennemsnitspris.
- Morgendagens priser kommer normalt først ved 13-tiden. Et bedre tidspunkt kan dukke op, når de er kommet. En plan, du har lavet, bliver stående.
- Er Home Assistant slukket på det planlagte tidspunkt, starter maskinen ikke for sent. Du får en besked i stedet.
- Kun administratorer kan ændre maskiner og indstillinger. Alle kan planlægge.
- Maskiner, forbrug og historik bliver i dit hjem, og du skal ikke have en konto. Modelnummeret på en maskine fra Home Connect sendes til producentens side (BSH) for at hente databladet. Vælger du en dansk elaftale, sendes hjemmets placering (rundet til ca. 100 meter) én gang til Strømligning for at finde netselskabet, og derefter kun netselskab og aftale, når priserne hentes. En adresse sendes til Klimadatastyrelsens adressesøgning og bliver ikke gemt. Trykker du *Find vandprisen hjemme*, sendes hjemmets placering (rundet til ca. 100 meter) til [OpenStreetMap](https://www.openstreetmap.org/copyright) for at finde den nærmeste adresse. Vandrapport.dk får adressen og bliver spurgt om prisen en gang om ugen. Den adresse bliver gemt i dit Home Assistant, til du retter prisen selv.

## Kom i gang med ✨

Vælg **Kom i gang** for at prøve en fiktiv dag og vælge begynder- eller ekspertvisning i fællesmenuen. Brug **Tilpas** for at ændre valget.

**Samspil** samler dagens aftaler, vigtige beskeder og dine forfaldne PostMate-opgaver. Tilknyt din bruger til en person for at få egne opgaver med. Se drikke til madplanen, eller vælg gæstemenuen. Indtast varighed, kWh og frist for at få et prisforslag fra WattMate til madlavning eller print. Intet starter automatisk. Navnematch mellem reservedele og printmodeller skal kontrolleres manuelt. FixMate-opgaver kan ses i RoomMate, når rummet har det tilknyttede område. Opdatér de tilsluttede apps for at få alle forslag.

**Mine data** kan kopiere visning, portionsmålinger, modeller, arbejdsliste, lager og projekter mellem enheder. Sammenlign kopierne, gem den valgte liste på din konto, og hent den på en anden enhed i samme installation. Åbn listen igen. Overførslen er manuel og erstatter hele den valgte kopi.

## Sikrere ændringer

I de fem lister kan du slå automatisk synkronisering til pr. enhed og liste. Det gælder hele listen på din konto, mens den er åben. Der tjekkes ved ændringer, ved genforbindelse og hvert 30. sekund i en synlig fane. Ved konflikt bevares begge kopier. Vælg den rigtige via **✨ → Mine data** og genåbn listen. Visningsvalg overføres manuelt.

**Fortryd** henter den seneste lokale kopi. Reparation af en ulæselig liste beholder den beskadigede kopi lokalt og bruger den forrige liste eller en tom liste. Synkronisering slås fra ved reparation.

Før gendannelse via fællesmenuen gemmes en særskilt, kontrolleret sikkerhedskopi af de aktuelle appdata i installationen. Den erstattes ved næste gendannelse og påvirker ikke de ugentlige kopier. Lokale browserlister er ikke med i appbackuppen.

## Forslag til dig

Energibudget sammenligner seneste kørsel med medianen af mindst tre tidligere kørsler på 28 dage og viser mulig besparelse ved aktuel pris. Skøn kan indgå.

Vælg **Vis først** eller **Skjul typen** i planlæggeren. Valg huskes lokalt pr. bruger og kan nulstilles. Forslag beregnes uden ekstern AI og sender ingen notifikationer.

## Tilpas planlæggeren

Åbn **Kom i gang → Prøv demo** for at øve dig med fiktive data. Luk demoen for at vende tilbage. **Begynder** samler de fleste afsnit, og **Ekspert** åbner alle. Tryk på ☆ ved et afsnit for at få en genvej. Stor tekst, høj kontrast og genveje huskes for din bruger i denne browser.

### Flyt din visning

Under **Kom i gang → Flyt eller nulstil visning** kan du hente genveje, tilstand, tekststørrelse og kontrast til en JSON-fil. Indlæs den i samme app på en anden enhed. Filen indeholder ingen lister eller bruger-id'er. Et skift eller en nulstilling kan fortrydes, mens planlæggeren er åben.

## Planlægger og personlige data

Du kan vælge at synkronisere visning og familieprofiler på tværs af enheder på din egen konto. Listen med kaldenavne, interesser og smag er fælles for Mate-appene for samme bruger. Kladder til listefelter gemmes i browseren. Under **Lokal sikkerhedskopi** kan du eksportere og gendanne en enkelt liste. Filen indeholder privat tekst. Gendannelse slår listesynkronisering fra.

Angiv periode og engangsudgift under **Hvad kan jeg spare?**. Se skøn for kWh, nettobesparelse og tilbagebetalingstid ved uændret elpris.
