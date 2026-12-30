# Sursum Corda

A missal and prayer book for e-readers that run [KOReader](https://koreader.rocks) (Kindle, Kobo, PocketBook, Android). After one download it works without Wi-Fi.

![Mass with Latin and English side by side, and chant](docs/img/side-by-side.png)

- **Latin Mass** for every day (1960 rubrics), with the day's parts in place: Latin and English side by side, one under the other, or one language alone. Gregorian chant for the propers and ordinary, if you want it.
- **Divine Office**, all eight hours, in Latin and English.
- **Prayers:** 229 of them, with search and pinned favourites, a guided Rosary, litanies, novenas and the Stations.
- **Devotionals:** The Imitation of Christ, Thoughts and Counsels of the Saints, Our Monthly Devotions, and any book of your own.
- **New Mass readings** (US, English): your device saves its own copy from the US bishops' site when you ask, up to 14 days ahead. None are included here.

## Install

1. Install [KOReader](https://github.com/koreader/koreader/wiki) if you don't have it. It was tested with v2026.07.1.
2. Download `sursumcorda.koplugin.zip` from the [latest release](https://github.com/aaronhawkey/sursumcorda.koplugin/releases/latest) and unzip it.
3. Connect the device by USB and copy the folder `sursumcorda.koplugin` into KOReader's `plugins` folder: `koreader/plugins` on a Kindle, `.adds/koreader/plugins` on a Kobo.
4. Restart KOReader. Open the top menu; **Sursum Corda** is first in the last tab. Tap **Download the missal** (about 70 MB, or 46 MB without chant). Allow about 300 MB of free space.

No Wi-Fi on the device? Use `missal-full.zip` from the same page; `INSTALL.txt` inside says where things go.

## A new year

The calendar runs to 31 December 2027. The app reminds you when it is about to end: open the menu at its top left, then **Download and update**. It only goes online when you ask, except that the new Mass readings are topped up while the Today page is open and Wi-Fi is already on.

## Please know

- This is a volunteer project, not an official liturgical book, and has no Church approval. The texts and chant have **not** been proofread against a printed missal. If something is wrong, please [open an issue](https://github.com/aaronhawkey/sursumcorda.koplugin/issues) with the date and the part of the Mass.
- It has been used on one Kindle so far. Reports from other devices are welcome.
- The bishops' site sometimes refuses the app. It then stops and says so; everything else keeps working.

## Sources and licences

The app is [AGPL-3.0](LICENSE), like KOReader. The Mass and Office come from [Divinum Officium](https://github.com/DivinumOfficium/divinum-officium) (MIT), the chant from [GregoBase](https://gregobase.selapa.net) (CC0), and other prayers from public-domain books through Project Gutenberg. Details: [licences/texts.txt](licences/texts.txt) and, prayer by prayer, [content/SOURCES.md](content/SOURCES.md).

Only want the breviary, in Latin, worked out on the device itself? See [breviarium.koplugin](https://github.com/jperon/breviarium.koplugin).

To build it yourself or add prayers: [DEV.md](DEV.md) and [content/README.md](content/README.md).
