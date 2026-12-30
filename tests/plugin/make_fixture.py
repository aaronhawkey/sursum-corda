#!/usr/bin/env python3
"""Small made-up missal folder for testing the plugin's screens. NOT liturgical text: filler only.
usage: make_fixture.py OUT_DIR [--from YYYY-MM-DD]"""
import datetime as dt, json, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "builder"))
from common import esc, pair, section, write_epub

out = sys.argv[1]
start = dt.date.fromisoformat(sys.argv[3]) if len(sys.argv) > 3 else dt.date.today()
days = [start + dt.timedelta(i) for i in range(-1, 9)]

LA = "Lorem ípsum dolor sit amet, consectétur adipíscing elit, sed do eiúsmod tempor incidídunt ut labóre."
EN = "This is filler text for a test page, about as long as one short part of a real prayer would be."

def body(title, sections, chant=()):
    b = f'<h1 class="title">{esc(title)}</h1><p class="subtitle">Test fixture</p>'
    for n, s in enumerate(sections):
        b += section(s)
        if s.lower() in chant: b += f"<!--chant:{s.lower()}-->\n"
        b += '<p class="rub">Rubric: what to do now.</p>'
        for k in range(6):
            b += pair(f'<p><span class="r">℣.</span> {s} {k+1}. {LA}</p>', f'<p><span class="r">℣.</span> {s} {k+1}. {EN}</p>')
    return b

def text(rel, title, sections, **kw):
    write_epub(os.path.join(out, rel), title, body(title, sections, **kw), rel)
    return rel

ORDINARY = ["Introit", "Kyrie", "Gloria", "Collect", "Epistle", "Gradual", "Gospel", "Credo", "Offertory", "Sanctus", "Canon", "Agnus", "Communion", "Ite"]
CH = [s.lower() for s in ORDINARY]
mass = {"schema": 1, "version": "TEST FIXTURE", "from": str(days[0]), "to": str(days[-1]), "days": {},
        "extras": [{"id": "requiem", "label": "Requiem Mass", "file": text("mass/extra/requiem.epub", "Requiem Mass", ORDINARY[:4])}]}
HOURS = [("matins", "Matins", "Matutinum", "00:00"), ("lauds", "Lauds", "Laudes", "05:00"), ("prime", "Prime", "Prima", "07:00"),
         ("terce", "Terce", "Tertia", "08:30"), ("sext", "Sext", "Sexta", "11:30"), ("none", "None", "Nona", "14:30"),
         ("vespers", "Vespers", "Vesperae", "16:30"), ("compline", "Compline", "Completorium", "20:00")]
hours = {"schema": 1, "hours": [dict(id=i, label=l, label_la=a, start=s) for i, l, a, s in HOURS], "days": {}}
for n, d in enumerate(days):
    D, M = str(d), str(d)[:7]
    day = {"title": "Feria sexta infra Hebdomadam IV Adventus", "title_en": "Friday of the Fourth Week of Advent",
           "rank": "II class", "color": "violet", "season": "Advent", "masses": [{"id": "1", "label": "Mass of the day"}]}
    if n % 4 == 2:  # a deliberately long one, with several Masses
        day.update(title="Dominica infra Octavam Nativitatis Domini Nostri Iesu Christi, in Commemoratione Sancti Ioannis Apostoli et Evangelistae",
                   title_en="Sunday within the Octave of the Nativity of Our Lord Jesus Christ, with a Commemoration of Saint John the Apostle and Evangelist",
                   color="white", season="Christmastide", commemorations=["S. Ioannis Apostoli et Evangelistae", "Octavae Nativitatis"],
                   masses=[{"id": "1", "label": "Midnight Mass"}, {"id": "2", "label": "Mass at Dawn"}, {"id": "3", "label": "Mass of the Day"}])
    if n % 4 == 3:  # absent optional fields
        for k in ("rank", "color", "season"): day.pop(k)
    for m in day["masses"]:
        m["file"] = text(f"mass/{M}/{D}-{m['id']}.epub", m["label"], ORDINARY, chant=CH)
    mass["days"][D] = day
    hours["days"][D] = {"title": day["title"], "title_en": day["title_en"],
        "files": {i: text(f"hours/{M}/{D}-{i}.epub", l, ["Opening", "Psalms", "Hymn", "Prayer"]) for i, l, _, _ in HOURS}}

cats = [("daily", "Every day"), ("rosary", "Rosary"), ("marian", "Marian prayers"), ("saints", "Prayers to the saints"), ("litanies", "Litanies")]
prayers = []
def prayer(i, title, la, cat, words, tags=()):
    prayers.append({"id": i, "title": title, "title_la": la, "category": cat, "tags": list(tags),
                    "file": text(f"prayers/{i}.epub", title, ["Prayer"]), "text": words})
prayer("hail-mary", "Hail Mary", "Ave Maria", "marian", "hail mary full of grace filler", ["rosary"])
prayer("salve", "Hail, Holy Queen", "Salve Regina", "marian", "hail holy queen mother of mercy")
prayer("memorare", "Memorare", "Memorare", "marian", "remember o most gracious virgin mary")
prayer("st-michael", "Saint Michael the Archangel, Defend Us in Battle: a Prayer with a Rather Long Title", "Sancte Michael Archangele", "saints", "defend us in battle")
for m in ("Joyful", "Sorrowful", "Glorious", "Luminous"):
    prayer(f"rosary-{m.lower()}", f"Rosary: the {m} Mysteries", f"Mysteria {m}", "rosary", f"{m.lower()} mysteries", ["rosary"])
for k in range(60):
    prayer(f"filler-{k}", f"Filler prayer {k+1}", f"Oratio {k+1}", cats[k % 5][0], f"filler number {k}")
os.makedirs(f"{out}/index", exist_ok=True); os.makedirs(f"{out}/my-devotionals", exist_ok=True)
devs = [{"id": "imitation", "title": "The Imitation of Christ", "author": "x", "mode": "cycle",
         "entries": [{"title": f"Book 1, Chapter {k+1}: Of Filler and of Its Many Uses", "file": text(f"devotionals/imitation/{k+1:03}.epub", f"Chapter {k+1}", ["Reading"])} for k in range(5)]},
        {"id": "daily", "title": "A Thought for the Day", "mode": "calendar",
         "entries": {str(d)[5:]: {"title": f"For {d}", "file": text(f"devotionals/daily/{str(d)[5:]}.epub", f"For {d}", ["Reading"])} for d in days}}]
text("my-devotionals/My_own_book.epub", "My own book", [f"Chapter {k}" for k in range(8)])
def dump(name, obj): json.dump(obj, open(f"{out}/index/{name}.json", "w"), ensure_ascii=False)
dump("mass", mass); dump("hours", hours); dump("devotionals", {"schema": 1, "devotionals": devs})
dump("prayers", {"schema": 1, "categories": [{"id": a, "label": b} for a, b in cats], "prayers": prayers,
    "daily": {"always": ["hail-mary"], "morning": ["st-michael"], "night": ["salve"], "weekday": {}, "season": {"Advent": ["memorare"]}}})

# chant: two grey staves per part, made without any image library
import struct, zlib
def png(path, seed):
    w, h = 990, 120
    rows = b"".join(b"\0" + bytes((0 if y in (30, 50, 70, 90) or (x + seed * 37) % 90 < 12 and 30 + (x // 90 + seed) % 5 * 12 <= y < 42 + (x // 90 + seed) % 5 * 12 else 255) for x in range(w)) for y in range(h))
    ch = lambda t, d: struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    open(path, "wb").write(b"\x89PNG\r\n\x1a\n" + ch(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 0, 0, 0, 0)) + ch(b"IDAT", zlib.compress(rows)) + ch(b"IEND", b""))
frags = {}
def frag(i, title):
    for k in (1, 2): png(f"{out}/chant/{i}/{k}.png", len(frags) + k)
    frags[i] = {"title": title, "images": [f"chant/{i}/1.png", f"chant/{i}/2.png"], "source": "fixture"}
for s in ("08", "11"):
    for p in ("kyrie", "gloria", "sanctus", "agnus", "ite"): frag(p[0] + s, f"{p.title()} {s}")
frag("c1", "Credo I"); frag("c3", "Credo III"); frag("intr", "Introit")
parts = lambda s: {p: p[0] + s for p in ("kyrie", "gloria", "sanctus", "agnus", "ite")}
dump("chant", {"schema": 1, "fragments": frags,
    "settings": [{"id": "08", "label": "Mass VIII, De Angelis", "for": "feasts of II class", "parts": parts("08")},
                 {"id": "11", "label": "Mass XI, Orbis Factor", "for": "Sundays", "parts": parts("11")}],
    "credos": [{"id": "1", "label": "Credo I", "fragment": "c1"}, {"id": "3", "label": "Credo III", "fragment": "c3"}],
    "days": {str(d): {m["id"]: {"setting": "11", "credo": "1", "asperges": None, "propers": {"introit": "intr"}} for m in mass["days"][str(d)]["masses"]} for d in days}})
