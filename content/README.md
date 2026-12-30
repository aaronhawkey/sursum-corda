# Prayers and devotionals: how to edit

Each prayer is one plain text file in `content/prayers/<category>/`. After any change run

    python3 builder/build_prayers.py

## Adding a prayer

Make a new `.txt` file, for example `content/prayers/marian/my-prayer.txt`:

    id: my-prayer
    title: My Prayer
    title_la: Oratio mea
    tags: basic
    also: another name; a phrase to find it by
    source: where the text came from

    LA: Latin text, first line
    second line
    EN: English text, first line
    second line

    A paragraph in one language only.

- Header lines come first, then a blank line. Only `id` and `title` are required. `id` must be unique: lower-case letters, digits, hyphens. Do not change the id of a prayer you have pinned.
- `also` holds other names for the search, separated by `;`. The whole text is searchable anyway. `note` is printed small at the end.
- `tags: basic` puts a prayer at the top of its category. `tags: rosary` also lists it with the Rosary.
- Blocks are separated by a blank line. Every line in the file is a line on the page.
  `LA:` followed by `EN:` (no blank line between) is a bilingual pair; keep pairs short. `# ` is a section heading, `## ` a small heading, `> ` an instruction, `_word_` italics, `V. ` and `R. ` versicle and response.

## Other files

- `prayers/categories.txt`: categories and their order (the part before `:` is the folder name).
- `prayers/daily.json`: what is offered at each time of day, weekday and season, by id.
- `prayers/_rosary/`: verses, meditations and prayers of the mysteries. The common prayers come from the ordinary files (`our-father`, `hail-mary` ...).
  If you add a prayer with the id `fatima-prayer`, it is placed after every Glory Be of the Rosary.
- `devotionals/devotionals.json`: the books. `cycle` books read their files in order, one a day; `calendar` books have a file per date, `MM-DD.txt`.

`builder/import_prayers.py` and `import_devotionals.py` made these files from the sources. They leave existing files alone unless run with `--force`, which would overwrite your changes.
Sources and licences: `SOURCES.md`.
