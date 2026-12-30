# Missal: shared contract

A KOReader plugin plus pre-built texts, to follow Mass and pray offline on an e-ink reader (first made for a 1072x1448, 300 ppi Kindle).
Everything except the new-Mass readings is generated ahead on a computer and downloaded or copied to the device.

## Data folder on the device
Plugin looks at setting `missal_dir`, then `/mnt/us/missal`, then `missal` in KOReader's own folder.
All paths inside JSON are relative to it. ASCII file names only (FAT filesystem). UTF-8 NFC text.
Dates are `YYYY-MM-DD` local. Range built: 2026-12-23 .. 2027-12-31.

## index/mass.json
{ "schema":1, "version":"Rubrics 1960 - 1960", "from":"..", "to":"..", "generated":"..",
  "days": { "2026-12-25": { "title":"In Nativitate Domini", "title_en":"Christmas Day", "rank":"I class",
      "color":"white", "season":"Christmastide", "commemorations":["..."],
      "masses":[ {"id":"1","label":"Midnight Mass","file":"mass/2026-12/2026-12-25-1.epub"}, ... ] } },
  "extras":[ {"id":"requiem","label":"Requiem Mass","file":"mass/extra/requiem.epub"} ] }
`masses` has >=1 entry except Good Friday-like days, where the entry is the day's liturgy. rank/color/season/commemorations may be absent, never null.

## index/hours.json
{ "schema":1, "version":"..", "from","to","generated",
  "hours":[ {"id":"matins","label":"Matins","label_la":"Matutinum","start":"00:00"}, lauds, prime, terce, sext, none, vespers, compline ],
  "days": { "2026-12-25": { "title":"..", "title_en":"..", "files": {"matins":"hours/2026-12/2026-12-25-matins.epub", ...} } } }
`start` = local time from which this hour is the suggested one; sorted ascending; before the first start, use the last hour.

## index/prayers.json
{ "schema":1,
  "categories":[ {"id":"marian","label":"Marian prayers"} ],
  "prayers":[ {"id":"hail-mary","title":"Hail Mary","title_la":"Ave Maria","category":"marian","tags":["rosary"],
               "file":"prayers/hail-mary.epub","text":"plain lower-ascii-folded searchable text"} ],
  "daily": { "always":[id..], "morning":[..],"noon":[..],"evening":[..],"night":[..],
             "weekday": {"sunday":[..],...}, "season": {"Advent":[..],...} } }
## index/devotionals.json
{ "schema":1, "devotionals":[ {"id":"imitation","title":"The Imitation of Christ","author":"..","mode":"cycle"|"calendar",
   "entries":[ {"title":"Book 1, Ch. 1","file":"devotionals/imitation/001.epub"} ] | {"01-01":{...}} } ] }
cycle: entry index = days since 2026-01-01 mod #entries. calendar: key MM-DD.
The user can also drop any EPUB/PDF/etc into `missal/my-devotionals/`; the plugin lists them (e.g. a Universalis ebook).

## Text markup (all EPUBs; use builder/common.py)
Bilingual text is a sequence of pairs, SHORT (a paragraph / versicle / few verses each) so the eye can move between languages:
  <div class="pair"><div class="la" lang="la"><p>..</p></div><div class="en" lang="en"><p>..</p></div></div>
Classes: h1.title, h2.sec (TOC entries), h3.sub, p.rub (rubric: say/do instructions), span.r (inline rubric e.g. V. R. cross), p.cite, div.proper wraps
the day's proper parts (gets a side rule so they stand out from the Ordinary), p.note, hr.
No colour reliance: rubrics are italic + grey, never only red. No drop caps, no scripts, no remote resources, no images unless tiny.
The plugin switches layout by appending CSS: stacked (default), side by side (.pair display:table-row), Latin only (.en hidden), English only (.la hidden).
So a pair must make sense with either half hidden; when only one language exists put the text in a plain <p>, outside a pair.
Characters must render in Noto Serif / FreeSerif: ℣ ℟ ✠ ✝ are OK.

## Rules
- Texts must come from the source, never from memory, unless they are checked against a source that you name. Never publish guesses as liturgical text.
- Copyright: only public-domain or freely licensed text goes in out/ and content/. Record source + licence per item in content/SOURCES.md (C) / `about` strings.
- Builders are rerunnable: `python3 build_X.py --from D --to D --out DIR --do PATH_TO_DIVINUM_OFFICIUM [--version V]`, deterministic output, quick (parallel).
- Write real tests, and also LOOK at rendered pages (see DEV.md).

## Chant layer (builder/build_chant.py -> out/missal/chant/, index/chant.json)
Chant stays OUT of the base Mass EPUBs. build_mass.py writes slot markers as bare XHTML comments on their own line, right after that part's heading:
  <!--chant:SLOT-->   SLOT in: asperges introit kyrie gloria gradual alleluia tract sequence credo offertory sanctus agnus communion ite
(marker present exactly when that part is said/sung in that Mass; alleluia+tract etc. as applicable; no marker inside a pair.)
On opening a Mass with chant on, the plugin calls chantmix to write a copy of the EPUB into a cache with the chosen fragments in those slots:
  chantmix.compose(base_epub_abs, out_epub_abs, {introit="id",kyrie="k08",credo="c3",...}, chant_index, missal_dir) -> true | nil, err
A fragment = one 1-bit/4-grey PNG per staff line (so pages break between lines), shown at 100% width, readable at 6" 1072px.
index/chant.json:
{ "schema":1,
  "fragments": { "k08": {"title":"Kyrie VIII","images":["chant/k08/1.png",...],"source":"..."} },
  "settings": [ {"id":"08","label":"Mass VIII, De Angelis","for":"feasts of II class", "parts":{"kyrie":"k08","gloria":"g08","sanctus":"s08","agnus":"a08","ite":"i08"}} ],
  "credos": [ {"id":"1","label":"Credo I","fragment":"c1"} ],
  "days": { "2026-12-25": { "1": {"setting":"09","credo":"4","asperges":null-or-id, "propers":{"introit":"..","gradual":"..",...}} } } }
`days` gives the books' SUGGESTED setting/credo; the choir may differ, so the user can switch any setting and credo at Mass in the plugin, and the choice is remembered for that day.
If a day/slot/fragment is missing, the text still shows; never fail to open Mass because of chant.

## Prayers
pin/unpin, pinned shown first; one search box over titles and text; a guided Rosary (today's mysteries first).

## Releases
See the head of plugin/sursumcorda.koplugin/missalget.lua for manifest.json, and tools/make_release.py, which writes it.
