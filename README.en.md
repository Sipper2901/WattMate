# WattMate

🇩🇰 [Læs på dansk](README.md)

[![Release](https://img.shields.io/github/v/release/Sipper2901/WattMate)](https://github.com/Sipper2901/WattMate/releases)

**Run the big machines when power is cheapest.** WattMate finds the best time for each machine, tells you when to start it and shows what you have saved.

<img src="docs/nu.png" width="260" alt="The price now and your machines"> <img src="docs/planlaeg.png" width="260" alt="Plan the dishwasher"> <img src="docs/historik.png" width="260" alt="History and savings">

## Features

- ⚡ **The cheapest time for each machine.** Such as washing machine, dishwasher, electric car and 3D printer.
- 📟 **You choose what has a meter.** WattMate then sees when the machine runs and learns its real use.
- ✏️ **Without a meter an estimate is used**, and you can change it. Tap *Started now* when you start the machine.
- 🔔 **A message on your phone** when it's time, and when a machine with a meter is done.
- ▶️ **Start it automatically** if Home Assistant can turn the machine on, and only when you have planned it.
- 🌙 **Your rules.** Choose when it must be done and when it mustn't make noise.
- 💰 **Cost and savings** for every run. Measured and estimated are kept apart.
- 📊 **The price hour by hour**, and a morning message with the day's cheapest hours if you like.
- 💾 **Export and import.** Download everything as one file under the cog, and import it again here or in another Home Assistant.

## Installation

1. Open Marketplace (formerly HACS) in Home Assistant, tap the three dots and choose **Custom repositories**.
2. Add `https://github.com/Sipper2901/WattMate` as an **Integration**, download WattMate and restart. Requires Home Assistant 2026.2 or later.
3. Go to **Settings → Devices & services → Add integration** and choose **WattMate**.
4. Open **WattMate** in the menu, and choose your electricity price and phones under the cog.
5. Add your machines, and choose the meter on those that have one.

## The electricity price

WattMate uses the prices Home Assistant already has. The list under the cog shows every sensor with hourly or quarter-hourly prices in its attributes, and Home Assistant's own **Nord Pool**.

If your sensor only has the raw price, enter VAT, fee and grid tariff under *VAT, supplier fee and grid tariff*. The tariff can differ over the day and between summer and winter. If the sensor includes everything, leave the fields empty.

## Meters

- A sensor with **watts right now** is best. A counter in **kWh** also works if it updates often.
- A machine counts as running above 10 watts, and as done when it has used nothing for some minutes. Both can be changed.
- After the first measured run WattMate uses the machine's own consumption, including when in the run it uses the most.

## Actions

| Action | What it does |
|---|---|
| `wattmate.get_best_time` | Answers with the cheapest start for a `machine`, or for a number of `hours` and `kwh`, optionally done by `ready` |
| `wattmate.plan` | Plans a `machine` for the cheapest time. With `start_it` it is turned on |

The event `wattmate_run_done` is sent when a machine with a meter is done. There are also sensors for the price now, price level, next planned start and this month's savings.

## Good to know

- **Don't run machines unattended if the manual says not to.** WattMate only turns on what you have chosen and planned.
- Many machines don't start when a plug is turned on. Try it before you rely on it.
- **Saved** is the difference between what the run cost and what it would have cost at the day's average price.
- Tomorrow's prices normally arrive around 1 pm CET. A better time may appear once they are in. A plan you have made stays as it is.
- If Home Assistant is off at the planned time, the machine isn't started late. You get a message instead.
- Only administrators can change machines and settings. Everyone can plan.
- Everything stays in your home. WattMate uses no cloud and no account.
