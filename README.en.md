# WattMate

🇩🇰 [Læs på dansk](README.md)

[![Release](https://img.shields.io/github/v/release/Sipper2901/WattMate)](https://github.com/Sipper2901/WattMate/releases)

**Run the big machines when power is cheapest.** WattMate finds the best time for each machine, tells you when to start it and shows what you have saved.

<img src="docs/nu.png" width="260" alt="The price now and your machines"> <img src="docs/planlaeg.png" width="260" alt="Plan the dishwasher"> <img src="docs/historik.png" width="260" alt="History and savings">

## Features

- 🇩🇰 **Finds your price in Denmark.** Choose your deal and get the price with grid tariff, taxes and VAT.
- ⚡ **The cheapest time for each machine.** Such as washing machine, dishwasher, electric car and 3D printer.
- 🎉 **Almost free power.** Get told when power costs next to nothing with everything included, or when the price is below zero. You can change the limit.
- 🌙 **Last night.** Under *Usage* you see what the night was spent on from 23:00 to 06:00, device by device.
- 🔥 **Left on?** If something runs much longer than usual, you are told. WattMate learns by itself what is normal for each device.
- 📆 **This year against last year.** See month by month whether you use more or less than last year, and what the difference is in money.
- 👻 **Always-on power.** Under *Usage* you see what draws power around the clock and what it costs a year. If something starts using clearly more than four weeks ago, you are told.
- 🔋 **Home battery.** Enter the size of the battery under the cogwheel, and WattMate shows when it pays to charge it and when to use it. It doesn't control the battery itself, but fires the event `wattmate_battery` with `do` (`charge`, `use` or `rest`) for an automation to use.
- 🌿 **Or the greenest time.** Choose under the cogwheel whether the best time is the cheapest, the one with the least CO₂, or a bit of both. The figures are Energinet's forecast for the rest of today and tomorrow, and they are only fetched once you have chosen it. Denmark only.
- 📟 **You choose what has a meter.** WattMate then sees when the machine runs and learns its real use.
- ☀️ **Your own sun first.** If you have solar panels in Home Assistant's energy dashboard, their power is counted in, so machines run while it is there.
- 🚗 **The electric car.** Choose the sensor with the car's battery, and only what is missing is charged, in the cheapest hours. If Home Assistant controls the charger, it stops at your target.
- 🗓️ **A charging plan for the electric car.** Enter when the car leaves each weekday, and WattMate turns the charger on and off by itself in the cheapest hours before then. You see the plan, the price and how full the car will be. Going somewhere else tomorrow? Tap **Next trip**. In a hurry? Tap **Charge now**. You are told if the car can't reach its target, or if it isn't plugged in in the evening.
- 💰 **What does it cost?** See the price right now of a shower, a load of laundry, an hour with the oven and much more, with power, water and hot water, and when it is cheapest over the next 24 hours. Add the hot tub or the garden pump yourself.
- 🔌 **Not everything at once.** Set a limit in kW, and the big machines wait for each other.
- 🎙️ **Ask Assist:** *When should I do the laundry?*, *What's the electricity price?* or *Start the dishwasher when power is cheapest*.
- ✏️ **Without a meter an estimate is used**, and you can change it. Tap *Started now* when you start the machine.
- 🔔 **A message on your phone** when it's time, and when a machine with a meter is done.
- ▶️ **Start it automatically** if Home Assistant can turn the machine on, and only when you have planned it.
- 🍽️ **The dishwasher in one tap.** Tap *Add it* and it's set up. You then get buttons such as *Start at 01:00* with the price on them, the cheapest on top. Under *Another time* you choose yourself, and say when it must be done. You see the price of the cheapest time at night, in the morning, afternoon and evening, and for every half hour of the next day. Bosch, Siemens and others with Home Connect are found by themselves.
- ⭐ **Your favourite programme** is always used. *See all programmes* shows time, power and cost for each one.
- 🔎 **Estimates for your own model.** Home Connect reports the model number, and WattMate finds the maker's EU datasheet by itself (Bosch, Siemens, Neff and Gaggenau). Eco is the datasheet's figure, and the other programmes are estimates based on it. For other brands you can enter the number from the energy label.
- 📡 **Live.** See what each device uses right now, in watts and cost per hour. The one using the most is at the top, and the figures update by themselves. If WattMate knows the house meter, you also see how much the rest of the house uses. Devices that measure watts are added by themselves, and you can turn off those you don't want to see.
- 🧾 **Power used in kWh and money** for the whole house and every device with a meter: today, 24 hours, 7 and 30 days, 3, 6 and 12 months. Choose what to show. What you turn off is still counted.
- 📅 **Month by month.** See what each month has cost over the past year, and how much more or less this month will be.
- 🚨 **A message when the bill gets too high.** Enter the most your electricity may cost per month under the cogwheel. You're told when the month looks like ending above it.
- 💧 **Water and heating** over the same periods. Choose your meter for water, district heating or gas under *Usage*, and enter the price per m³ or kWh and the fixed fee per year. You then see the month so far, an estimate for the whole month, and last month. Tap *Month by month* to see the past year, and set a limit to be told when the bill looks like going above it. If Home Assistant's energy dashboard already measures it, it is included by itself.
- 🔎 **The water price found for you.** Tap *Find the water price at home*, or enter an address in Denmark. WattMate finds your waterworks, the price and the fixed fee, checks it every week and tells you when it changes. Wastewater isn't included, so enter that amount from your bill.
- 🌡️ **Heating against the weather.** Are you using more heating, or is it just colder? Choose an outdoor temperature sensor, and WattMate takes the weather out and shows whether the last four weeks are better or worse than the same time last year. If a year has not been measured yet, it compares with the time before.
- 📈 **Unusually high usage.** If you suddenly use far more water or heating than normal, you're told the next morning.
- 🚰 **Is water running all night?** If water was used in every single hour between midnight and 5 am, you're told in the morning. It is often a running toilet.
- 🔌 **Other brands** work too: choose the switch, button or script that starts the machine, and the list of programmes if there is one.
- 🪄 **All by itself.** Turn on automatic, and it is planned for the cheapest time when it is loaded and ready.
- 🧺 **The washing machine** you start yourself: see when it is cheapest, which delay to set, and get a message when it is time.
- 🚦 **Your own colours and limits for the price.** Choose a colour for cheap, normal and expensive, and what power may cost before it is. Tap *Colours and limits* below the prices.
- 🎨 **Several styles for the price card**, with your own colours.
- 🌙 **Your rules.** Choose when it must be done and when it mustn't make noise.
- 💰 **Cost and savings** for every run. Measured and estimated are kept apart.
- 📊 **The price hour by hour** for today and tomorrow, with the cheapest and most expensive hour. Tomorrow's prices are fetched by themselves as soon as they are out. You can also get a morning message with the day's cheapest hours if you like.
- 💾 **Export and import.** Download everything as one file under the cog, and import it again here or in another Home Assistant.
- 🎨 **Your own look.** Tap the palette at the top and choose colour, style and light or dark. It follows you on every screen.

Compare two appliances in the cost calculator using annual consumption, average price per kWh and replacement cost. The simple payback estimate assumes constant electricity prices and excludes other costs.

## ✨ All Mate apps in one

Open **✨ → Customize home** to choose favorites, large text, simple view, today’s schedule and monthly savings. These settings apply across updated Mate apps for your account in this browser. Simple view puts remaining shortcuts under **All tools**. Use **Reset layout** to return to defaults.

Tap ✨ at the top. The menu is the same in all seven apps and only shows what your apps can use.

- ☀️ **Today.** The most important things from every app in one place. In the evening it also shows what is open or on before you go to bed.
- 📷 **Scan anything.** Take a photo of a receipt, a bottle, a filament spool, a parcel message or a rating plate, and the right app opens with the fields filled in. It needs an AI that can read photos. The photo is only sent to the one you have chosen in Home Assistant.
- 🎉 **Guests** and 🧳 **We're going away.** One tap gets every app ready for your guests, or puts the home on pause until you are back.
- 💰 **Saved.** What the apps have saved you this month and this year. Estimates are marked.
- 🔔 **Notifications.** Quiet at night, wait until I'm home, and several messages gathered into one. Smoke, water, timers and other urgent things always get through.
- 🔎 **Search everything.** Type *drill*, for example, and it looks through all your Mate apps at once.
- 📅 **The week ahead.** Bins, appointments, tasks, dinners, birthdays and warranties for the next seven days. Choose a phone to get it as one weekly message too.
- ↩️ **Undo.** When you delete something, a button right afterwards puts it back.
- 🚀 **Get started.** See what the app has found in your Home Assistant and set it up with one tap.
- 🌙 **Good night.** The last things before bed: what is open or switched on, what happens tomorrow, and what needs to come out of the freezer.
- 🩺 **Health check.** One tap shows whether all your apps are well and what you can do if something isn't. If an app can't save or fetch data for a day, you're told on the phone you choose.
- 💾 **Backup of all apps.** One tap gives you one file with everything from all your Mate apps, including photos, receipts and 3D models. When you import it again, you first see what is in it and choose which apps to use it for. Passwords and keys are not included. Keep the file where only you can get to it.
- 🗓️ **Automatic backup.** Switch it on, and a backup is saved every week in the folder `mates_backup` next to your configuration. The four newest are kept. Tap *Try* to see whether one works without changing anything. Download a copy to your computer now and then, because the folder is on the same disk.

### Ask Mate and privacy

Open ✨ → Ask Mate. Try *What is happening tomorrow?* or *What is urgent?* You can also pick one of six buttons. Answers use the summary already loaded. Your question stays in the browser. Overlaps mean identical start times in the weekly summary. The assistant does not change settings.

Check the selected image provider under ✨ → Privacy before scanning. Images may leave your home. Mate keeps up to four temporary scans in memory. Each scan is available only to its user for up to five minutes. Receipts forwarded to an app follow that app’s retention rules.

On a shared screen you can hide details in the card. This is a display preference. Use an account with appropriate permissions on shared devices.

```yaml
type: custom:mates-card
private: true
```

Update all installed Mate apps together, restart Home Assistant and reload the browser. Restoring requires confirmation. Select the file again if another preview has replaced it or an hour has passed. Keep backups private. Use only fictional information in bug reports.

### Plan across apps

Open **✨ → Shared plans**, choose Guests, Before a trip or Maintenance, and pick a date in the next seven days. The checklist adapts to connected apps and shows that day's weekly entries. Arrows open apps with dedicated panels.

Checking a step only updates the list. Checks are local to your account in this browser by default. Without local storage, local checks last only while the window is open.

**For multiple devices**, choose **Sync on this device → Enable sync** in Shared plans on each device using the same Home Assistant account. Local checks are added to existing account checks. Home Assistant stores checked steps by date and list for your account, without appointment text. The window covers today and the next six days.

With sync enabled, open lists on the same account automatically show checks added or removed on other devices. Select **Show remaining steps only** to hide completed items. Turn the filter off to change a check.

You can also select **Refresh checks**. After a connection failure, refresh and verify your change. **Use this browser only** starts a blank local list and keeps account checks. If the option is missing, update all installed Mate apps and restart Home Assistant.

In **✨ → The week**, filter by app or show simultaneous starts. The marker requires the same date and time in at least two apps. It does not compare durations.

### Shared menu access

As a Home Assistant administrator, open ✨ → Privacy → Shared menu access. Select an account and save one of these options.

- **Standard access** is the default for existing and new accounts.
- **Count only** shows the number of important items today. The server omits details and blocks shared menu actions, searches and scans.
- **Count only for 1, 8 or 24 hours** blocks access automatically when time runs out.
- **No access** also hides the count.

These controls apply to ✨ and mates-card across updated apps. Administrators retain access. They do not restrict individual apps, notifications or other Home Assistant features. Close existing views after changing access because previously loaded data may remain visible until the next refresh. Update all installed Mate apps together before use.

Open ✨ → Try examples to find overlapping events in a fictional calendar without changing anything in your home.

In **Health check**, copy a report containing fixed categories and counts. It excludes names, entity IDs and log text. Review it before sharing.

## Together with the other Mate apps

- ⚠️ **[FixMate](https://github.com/Sipper2901/FixMate):** If a machine uses at least 30 % more power than usual, you get a task.
- 🔁 **[FixMate](https://github.com/Sipper2901/FixMate)** can also count runs, so you are told about service after e.g. 50 washes.
- 🖨️ **[PrintMate](https://github.com/Sipper2901/PrintMate)** and **[MenuMate](https://github.com/Sipper2901/MenuMate)** ask WattMate for the cheapest time for long prints and slow dishes.
- 🏠 **[RoomMate](https://github.com/Sipper2901/RoomMate)** gets a bar at the bottom with use and price right now. Tap the dishwasher in the home to start or plan it.
- 🧊 **[RoomMate](https://github.com/Sipper2901/RoomMate)** and **[PostMate](https://github.com/Sipper2901/PostMate)** show which machines are running.

You don't need the other apps. If one isn't installed, anything that belongs to it isn't shown at all.

## Installation

1. Open Marketplace (formerly HACS) in Home Assistant, tap the three dots and choose **Custom repositories**.
2. Add `https://github.com/Sipper2901/WattMate` as an **Integration**, download WattMate and restart. Requires Home Assistant 2026.2 or later.
3. Go to **Settings → Devices & services → Add integration** and choose **WattMate**.
4. Open **WattMate** in the menu, and choose your electricity price and phones under the cog.
5. Add your machines, and choose the meter on those that have one.

## The electricity price

**In Denmark:** Tap **Find my electricity deal**. WattMate finds your grid company from your home's location in Home Assistant. If it's wrong, enter your address. Then choose your electricity company and deal. The price includes the fee, grid tariff, Energinet's tariffs, electricity tax and VAT, and you can see what each hour is made of. Subscriptions are not part of the price per kWh.

Prices and deals come from [Strømligning](https://stromligning.dk) (CC BY-NC 4.0). Compare with your bill, as a deal can have special terms. The water price comes from [Vandrapport.dk](https://vandrapport.dk), which reads it in the waterworks' own price lists. The CO₂ forecast comes from [Energi Data Service](https://www.energidataservice.dk) (Energinet).

**With a sensor:** WattMate can also use the prices Home Assistant already has. The list under the cog shows every sensor with hourly or quarter-hourly prices in its attributes, and Home Assistant's own **Nord Pool**.

If your sensor only has the raw price, enter VAT, fee and grid tariff under *VAT, supplier fee and grid tariff*. The tariff can differ over the day and between summer and winter. If the sensor includes everything, leave the fields empty.

## Meters

- A sensor with **watts right now** is best. A counter in **kWh** also works if it updates often.
- A machine counts as running above 10 watts, and as done when it has used nothing for some minutes. Both can be changed.
- After the first measured run WattMate uses the machine's own consumption, including when in the run it uses the most.

- At the top of the *Usage* page is **the bill**: power so far, an estimate for the whole month, and last month. The deal's subscription is included, and the grid company's can be entered under the cogwheel. *Compare deals* shows what the cheapest hourly-priced deals would cost with your usage. Have you had an offer? Enter its fixed price or surcharge, and see month by month what your own use would have cost with that deal.
- The *Usage* page uses Home Assistant's own statistics. Devices from the energy dashboard are there from the start, and you add the rest with *Add device*. The figures only go back as far as Home Assistant has measured.

## Actions

| Action | What it does |
|---|---|
| `wattmate.set_departure` | Says the electric car (`machine`) leaves `at` next time and is charged to `target` percent, or that it stays home on a `day`. Without them the weekly plan applies again |
| `wattmate.get_best_time` | Answers with the cheapest start for a `machine`, or for a number of `hours` and `kwh`, optionally done by `ready` |
| `wattmate.plan` | Plans a `machine` for the cheapest time. With `start_it` it is turned on |
| `wattmate.start` | Starts a `machine` now, optionally with a `program` |

The event `wattmate_run_done` is sent when a machine with a meter is done. There are also sensors for the price now, price level, next planned start and this month's savings.

## Good to know

- **Diagnostics:** if something is wrong, open *Settings → Devices & services → WattMate → ⋮ → Download diagnostics*. The file shows how the app is set up, but no names, addresses, notes or codes.
- **Don't run machines unattended if the manual says not to.** WattMate only turns on what you have chosen and planned.
- Many machines don't start when a plug is turned on. Try it before you rely on it.
- **Saved** is the difference between what the run cost and what it would have cost at the day's average price.
- Tomorrow's prices normally arrive around 1 pm CET. A better time may appear once they are in. A plan you have made stays as it is.
- If Home Assistant is off at the planned time, the machine isn't started late. You get a message instead.
- Only administrators can change machines and settings. Everyone can plan.
- Machines, consumption and history stay in your home, and you need no account. The model number of a Home Connect machine is sent to the maker's site (BSH) to fetch the datasheet. If you choose a Danish deal, your home's location (rounded to about 100 metres) is sent once to Strømligning to find the grid company, and after that only the grid company and deal when prices are fetched. An address is sent to the Danish address service and isn't saved. If you tap *Find the water price at home*, your home's location (rounded to about 100 metres) is sent to [OpenStreetMap](https://www.openstreetmap.org/copyright) to find the nearest address. Vandrapport.dk gets the address and is asked for the price once a week. That address is saved in your Home Assistant until you change the price yourself.

## Get started with ✨

Select **Get started** to try a fictional day and choose beginner or expert view in the shared menu. Use **Personalize** to adjust it later.

**Together** combines today's agenda, urgent updates and your due PostMate tasks. Link your account to a person to see your tasks. See drinks for planned meals or choose a guest menu. Enter runtime, kWh and a deadline for a WattMate price estimate for cooking or printing. Nothing starts automatically. Check spare part and model name matches manually. FixMate tasks appear in RoomMate rooms linked to the relevant area. Update connected apps for all suggestions.

**My data** can copy your layout, portion samples, models, work list, stock and projects between devices. Compare copies, save a selected list to your account and download it on another device in the same installation. Reopen the list. Transfers are manual and replace the entire selected copy.

## Safer changes

Enable automatic sync separately on each device and for each of the five lists. This shares the entire list through your account while open. Checks run on changes, reconnection and every 30 seconds in a visible tab. Conflicts preserve both copies. Choose one in **✨ → My data** and reopen the list. Layout transfers remain manual.

**Undo** restores the last local copy. Repair keeps the damaged copy locally and restores the previous list or an empty list. Repair disables sync.

Before a shared restore, a separate verified copy of current app data is saved in the installation. It is replaced at the next restore and does not rotate weekly copies. Local browser lists are outside the app backup.

## Suggestions for you

Energy budget compares the latest run with the median of at least three prior runs in 28 days and estimates potential savings at the current price. Data may include estimates.

Choose **Show first** or **Hide category** in the planner. Preferences are stored locally per user and can be reset. Suggestions use no external AI and send no notifications.

## Customize the planner

Open **Get started → Try demo** to practice with fictional data. Close the demo to return. **Beginner** collapses most sections and **Expert** opens all of them. Use ☆ next to a section to add a shortcut. Large text, high contrast and shortcuts are remembered for your account in this browser.

### Transfer your view

Under **Get started → Transfer or reset view**, download shortcuts, mode, text size and contrast as JSON. Load the file in the same app on another device. No lists or user IDs are included. Undo a transfer or reset while the planner is open.

## Planner and personal data

Optionally sync your view and family profiles across devices on your account. Nicknames, interests and tastes are shared across Mate apps for the same user. List drafts stay in the browser. Under **Local backup**, export or restore an individual list. The file contains private text. Restoring turns off sync for that list.

Enter a time horizon and upfront expense under **How much can I save?** to estimate kWh, net savings and payback at a constant energy price.
