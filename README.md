# WattMate

🇬🇧 [Read this in English](README.en.md)

[![Release](https://img.shields.io/github/v/release/Sipper2901/WattMate)](https://github.com/Sipper2901/WattMate/releases)

**Kør de store maskiner, når strømmen er billigst.** WattMate finder det bedste tidspunkt til hver maskine, siger til, når den skal startes, og viser, hvad du har sparet.

<img src="docs/nu.png" width="260" alt="Elprisen nu og dine maskiner"> <img src="docs/planlaeg.png" width="260" alt="Planlæg opvaskemaskinen"> <img src="docs/historik.png" width="260" alt="Historik og besparelse">

## Hvad den kan

- 🇩🇰 **Finder din elpris selv.** Vælg din elaftale, og få prisen med nettarif, afgifter og moms.
- ⚡ **Billigste tid til hver maskine.** Fx vaskemaskine, opvaskemaskine, elbil og 3D-printer.
- 📟 **Du vælger selv, hvad der har en måler.** Så ser WattMate, når maskinen kører, og lærer dens rigtige forbrug.
- ✏️ **Uden måler bruges et skøn**, som du kan rette. Tryk *Startet nu*, når du starter maskinen.
- 🔔 **Besked på telefonen**, når det er tid, og når en maskine med måler er færdig.
- ▶️ **Start den selv**, hvis Home Assistant kan tænde maskinen, og kun når du har planlagt det.
- 🍽️ **Opvaskemaskinen på ét tryk.** Vælg program, og start den nu, når det er billigst, eller på et bestemt tidspunkt, og sæt, hvornår den senest skal være færdig. Du ser prisen for det billigste tidspunkt nat, morgen, eftermiddag og aften, og for hver halve time det næste døgn. Bosch, Siemens og andre med Home Connect findes af sig selv.
- 🔌 **Andre mærker** virker også: vælg den kontakt, knap eller det script, der starter maskinen, og evt. listen med programmer.
- 🪄 **Helt af sig selv.** Slå automatik til, så bliver den planlagt til den billigste tid, når den er fyldt og klar.
- 🧺 **Vaskemaskinen**, du selv starter: se, hvornår det er billigst, hvor lang udskudt start du skal vælge, og få besked, når det er nu.
- 🎨 **Priskort i flere udgaver** med dine egne farver.
- 🌙 **Dine regler.** Vælg, hvornår den skal være færdig, og hvornår den ikke må larme.
- 💰 **Pris og besparelse** for hver kørsel. Målt og skønnet står hver for sig.
- 📊 **Elprisen time for time**, og en morgenbesked med dagens billigste timer, hvis du vil.
- 💾 **Eksport og import.** Hent alt som én fil under tandhjulet, og hent det ind igen her eller i et andet Home Assistant.
- 🎨 **Dit eget udseende.** Tryk på paletten øverst, og vælg farve, stil og lys eller mørk. Det følger dig på alle skærme.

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

**I Danmark:** Tryk på **Find min elaftale**. WattMate finder dit netselskab ud fra hjemmets placering i Home Assistant. Passer det ikke, så skriv din adresse. Vælg derefter elselskab og aftale. Prisen er med tillæg, nettarif, Energinets tariffer, elafgift og moms, og du kan se, hvad hver time består af. Abonnementer er ikke med i prisen pr. kWh.

Priser og aftaler kommer fra [Strømligning](https://stromligning.dk) (CC BY-NC 4.0). Sammenlign med din regning, for en aftale kan have særlige vilkår.

**Med en sensor:** WattMate kan også bruge de priser, Home Assistant allerede har. Listen under tandhjulet viser alle sensorer med priser time for time eller kvarter for kvarter i attributterne, og Home Assistants egen **Nord Pool**.

Har din sensor kun den rå pris, så skriv moms, tillæg og nettarif under *Moms, tillæg og nettarif*. Nettariffen kan være forskellig over dagen og mellem sommer og vinter. Har sensoren alt med, så lad felterne være tomme.

## Målere

- En sensor med **watt lige nu** er bedst. En tæller i **kWh** kan også bruges, hvis den opdaterer tit.
- En maskine tæller som i gang over 10 watt og som færdig, når den ikke har brugt noget i nogle minutter. Begge dele kan ændres.
- Efter første målte kørsel bruger WattMate maskinens eget forbrug, også hvornår i kørslen den bruger mest.

## Handlinger

| Handling | Hvad den gør |
|---|---|
| `wattmate.get_best_time` | Svarer med den billigste start for en `machine`, eller for et antal `hours` og `kwh`, evt. færdig senest `ready` |
| `wattmate.plan` | Planlægger en `machine` til den billigste tid. Med `start_it` bliver den tændt |
| `wattmate.start` | Starter en `machine` nu, evt. med et `program` |

Hændelsen `wattmate_run_done` sendes, når en maskine med måler er færdig. Der er også sensorer for prisen nu, prisniveau, næste planlagte start og månedens besparelse.

## Godt at vide

- **Lad ikke maskiner køre uden opsyn, hvis manualen siger nej.** WattMate tænder kun det, du selv har valgt og planlagt.
- Mange maskiner starter ikke af, at en stikkontakt tændes. Prøv det, før du regner med det.
- **Sparet** er forskellen mellem det, kørslen kostede, og det, den ville have kostet til dagens gennemsnitspris.
- Morgendagens priser kommer normalt først ved 13-tiden. Et bedre tidspunkt kan dukke op, når de er kommet. En plan, du har lavet, bliver stående.
- Er Home Assistant slukket på det planlagte tidspunkt, starter maskinen ikke for sent. Du får en besked i stedet.
- Kun administratorer kan ændre maskiner og indstillinger. Alle kan planlægge.
- Maskiner, forbrug og historik bliver i dit hjem, og du skal ikke have en konto. Vælger du en dansk elaftale, sendes hjemmets placering (rundet til ca. 100 meter) én gang til Strømligning for at finde netselskabet, og derefter kun netselskab og aftale, når priserne hentes. En adresse sendes til Klimadatastyrelsens adressesøgning og bliver ikke gemt.
