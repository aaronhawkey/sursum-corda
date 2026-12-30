#!/usr/bin/env python3
"""One-off importer for the guided Rosary and the daily devotionals (see import_prayers.py)."""
import argparse, os, re, sys
import import_lib as L
from import_lib import *
from import_prayers import ORD, do_find, title_case
from prayer_format import dump, parse
ROOT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "content")
A = None
def put(rel, meta, blocks):
    t = dump(meta, blocks); parse(t, rel); f = f"{ROOT}/{rel}"
    if os.path.exists(f) and not A.force: return
    os.makedirs(os.path.dirname(f), exist_ok=True); open(f, "w", encoding="utf-8").write(t)

# ---- Rosary: verse references are ours, the words come from the Vulgate (Divinum Officium), the Douay-Rheims and Gahan
SETS = {
 "joyful": ("The Joyful Mysteries", "The Five Joyful Mysteries,", [("The Annunciation", "Luke", 1, 28), ("The Visitation", "Luke", 1, 42), ("The Nativity", "Luke", 2, 7), ("The Presentation", "Luke", 2, 22), ("The Finding in the Temple", "Luke", 2, 46)]),
 "sorrowful": ("The Sorrowful Mysteries", "The Five Dolorous Or Sorrowful Mysteries.", [("The Agony in the Garden", "Luke", 22, 44), ("The Scourging at the Pillar", "John", 19, 1), ("The Crowning with Thorns", "Matt", 27, 29), ("The Carrying of the Cross", "John", 19, 17), ("The Crucifixion", "Luke", 23, 46)]),
 "glorious": ("The Glorious Mysteries", "The Five Glorious Mysteries.", [("The Resurrection", "Matt", 28, 6), ("The Ascension", "Acts", 1, 9), ("The Descent of the Holy Ghost", "Acts", 2, 4), ("The Assumption", "Cant", 2, 10), ("The Coronation of Our Lady", "Apoc", 12, 1)]),
 "luminous": ("The Luminous Mysteries", None, [("The Baptism in the Jordan", "Matt", 3, 17), ("The Wedding at Cana", "John", 2, 5), ("The Proclamation of the Kingdom", "Mark", 1, 15), ("The Transfiguration", "Luke", 9, 29), ("The Institution of the Eucharist", "Luke", 22, 19)]),
}
NAMES = {"Luke": "Luke", "John": "John", "Matt": "Matthew", "Acts": "Acts", "Cant": "Canticle of Canticles", "Apoc": "Apocalypse", "Mark": "Mark"}
def gahan_mysteries():
    ls = lines("gahan"); i = find("gahan", "The Rosary Of The Blessed Virgin.", 19700); t = "\n".join(l for l in ls[i:20110] if l is not None)
    out = []
    for m in re.finditer(r"(Let us contemplate in this mystery.*?)(?=\n\n|\s*\[As it|\s*Our Father, &c).*?Let Us Pray\.\s*\n+(.*?Amen\.)", t, re.S):
        out.append([re.sub(r"\s+", " ", x).strip() for x in m.groups()])
    if len(out) != 15: raise LookupError(f"{len(out)} mysteries")
    return out
def rosary():
    g = gahan_mysteries()
    for n, (k, (title, _, ms)) in enumerate(SETS.items()):
        bl = []
        for i, (name, bk, c, v) in enumerate(ms):
            bl += [("h", name), ("pair", vulg(bk, c, v), dr(bk, c, v)), ("rub", f"{NAMES[bk]} {c}:{v}")]
            if n < 3: med, pr = g[n * 5 + i]; bl += [("p", med), ("sub", "Prayer"), ("p", pr)]
        src = "Verses: Clementine Vulgate as in " + DOCITE + "; " + BOOKS["bible"][1] + ("; meditations and prayers: " + BOOKS["gahan"][1] if n < 3 else "; names and references of the mysteries only, no other text")
        put(f"prayers/_rosary/{k}.txt", dict(id="rosary-" + k, title=title, source=src, licence="Public domain (books); MIT (Divinum Officium)"), bl)
    en = [b for b in book("hammer", "On awaking, sign yourself with the sign of the cross, saying:") if b[1].startswith("In the name")][0][1]
    la = cut(do_find(ORD, "In nómine Patris", "Latin"), "In nómine Patris")
    en2 = " ".join(b[1] for b in book("gahan", "Let Us Pray.", after=19860, end="Part The Second.") if b[0] == "p")
    x = [("pair", do_la("horas/Sancti/10-07", "Oratio")[0] + " " + do_la("horas/Psalterium/Common/Prayers", "Per eumdem Christum")[0] + " Amen.", en2)]
    put("prayers/_rosary/opening-and-closing.txt", dict(id="rosary-common", title="Rosary: opening and closing", source=DOCITE + "; sign of the cross in English: " + BOOKS["hammer"][1] + "; closing prayer in English: " + BOOKS["gahan"][1], licence="MIT (Divinum Officium); public domain (book)"),
        [("h", "Sign of the Cross"), ("pair", re.sub(r"\s*[+✠]\s*", " ", la).strip(), en), ("h", "Closing prayer"), do("horas/Psalterium/Mariaant", "Postpentecost")[1], ("rub", "Let us pray.")] + x)

# ---- The Imitation of Christ
def imitation():
    ls = lines("imitation"); books = ["THE FIRST BOOK", "THE SECOND BOOK", "THE THIRD BOOK", "THE FOURTH BOOK"]
    at = [find("imitation", b, 300) for b in books] + [len(ls)]; n = 0; res = []
    subt = []
    for bi in range(4):
        i = at[bi]; heads = [k for k in range(i, at[bi + 1]) if re.fullmatch(r"\s*CHAPTER [IVXLC]+\s*", ls[k] or "")] + [at[bi + 1]]
        for ci, (a, b) in enumerate(zip(heads, heads[1:])):
            paras = [p for p in re.split(r"\n\s*\n", "\n".join(x for x in ls[a + 1:b] if x is not None)) if p.strip()]
            title = re.sub(r"\s+", " ", paras[0]).strip(); body, notes = [], []
            for p in paras[1:]:
                f = re.sub(r"\s+", " ", p).strip()
                if re.match(r"\(\d+\) ", f): notes += re.split(r"(?<=\S) (?=\(\d+\) )", f)
                elif re.match(r"THE [A-Z]+ BOOK|Project Gutenberg", f): break
                elif f.isupper(): body.append(("sub", re.sub(r"\bgod", "God", f.capitalize()).replace("god", "God")))
                else: body.append(("p", f))
            n += 1; res.append((bi + 1, ci + 1))
            if notes: body.append(("rub", "\n".join(notes)))
            put(f"devotionals/imitation/{n:03d}.txt", dict(id=f"imitation-{n:03d}", title=f"Book {bi+1}, Chapter {ci+1}", note=title.rstrip(".")), body)
    c = [sum(b == k for b, _ in res) for k in (1, 2, 3, 4)]
    print("imitation", c)
    if c != [25, 12, 59, 18]: raise LookupError("chapter count")

MONTHS = "January February March April May June July August September October November December".split()
DAYS = [31, 29, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
def counsels():
    ls = lines("counsels"); i = find("counsels", "January"); day = mon = 0; buf = {}
    for l in ls[i:]:
        t = (l or "").strip()
        if t in MONTHS: mon = MONTHS.index(t) + 1; day = 0
        elif re.fullmatch(r"\d+", t) and int(t) == day + 1: day += 1; buf[mon, day] = []
        elif day and l is not None: buf[mon, day].append(l)
    miss = [(m + 1, d) for m in range(12) for d in range(1, DAYS[m] + 1) if (m + 1, d) not in buf]
    print("counsels", len(buf), "missing", miss)
    for (m, d), b in buf.items():
        bl = []
        for p in re.split(r"\n\s*\n", "\n".join(b)):
            p = re.sub(r"\s+", " ", p).strip()
            if not p or re.fullmatch(r"-+|\*.*|\[Illustration.*", p): continue
            if d == DAYS[m - 1] and m == 12 and (p.isupper() or "Benziger" in p): break
            who = re.search(r"--([A-Z][A-Z., ]+[A-Z.])$", p)
            t = p[:who.start()] if who else p
            bl.append(("p", uncap(t)))
            if who: bl.append(("rub", re.sub(r"\b(St|Bl|Ven)\.", r"\1.", " ".join(w.lower() if w.lower() in ("of", "the", "de", "a") else w.capitalize() for w in who.group(1).split()))))
        put(f"devotionals/counsels/{m:02d}-{d:02d}.txt", dict(id=f"counsels-{m:02d}-{d:02d}", title=f"{MONTHS[m-1]} {d}"), bl)

ORDS = "First Second Third Fourth Fifth Sixth Seventh Eighth Ninth Tenth Eleventh Twelfth Thirteenth Fourteenth Fifteenth Sixteenth Seventeenth Eighteenth Nineteenth Twentieth".split()
ORDS += ["Twenty-" + x.lower() for x in ORDS[:9]] + ["Thirtieth", "Thirty-first"]
def monthly():
    ls = lines("monthly"); st = [k for k in range(590, len(ls)) if re.match(r"(" + "|".join(m.upper() for m in MONTHS) + r")\. ", ls[k] or "")] + [len(ls)]
    if len(st) != 13: raise LookupError(f"months {len(st)}")
    miss = []
    for m in range(12):
        sec = ls[st[m]:st[m + 1]]; theme = title_case(sec[0].split(". ", 1)[1].rstrip(".")).replace("St. joseph", "St. Joseph").split(":")[0]; pos = {}; heads = {}
        cur = 0
        for k, l in enumerate(sec):
            q = (l or "").strip()
            mm = re.match(r"([A-Z][a-z]+(?:[- ][A-Za-z]+)?) [Dd]ay\.(?: ([A-Z].*))?$", q)
            if mm:
                w = mm.group(1).replace(" ", "-").capitalize()
                if w in ORDS and ORDS.index(w) == cur: pos[cur] = k; heads[cur] = mm.group(2); cur += 1
        keys = sorted(pos); full = {}
        for z, d in enumerate(keys):
            a = pos[d] + 1; chunk = sec[a:pos[keys[z + 1]]] if z + 1 < len(keys) else sec[a:]
            t = "\n".join(x for x in chunk if x is not None)
            if z + 1 == len(keys): t = re.split(r"\n\n\n\n", t.lstrip("\n"))[0]  # further devotions of the month follow
            bl = []; h1 = heads[d]
            if h1 and not h1.endswith("."): x, t = t.split("\n", 1); h1 += " " + x  # heading set on two lines
            if h1: bl.append(("sub", h1.rstrip(".")))
            for p in re.split(r"\n\s*\n", t):
                raw = p.split("\n"); f = re.sub(r"\s+", " ", p).strip()
                if not f or re.match(r"(?i)_?(indulgence|\d+ days)", f): continue
                if re.fullmatch(r"_?(Prayer|Aspiration|Ejaculation|Practice)s?\._?", f): bl.append(("sub", f.strip("_."))); continue
                if re.fullmatch(r"(?i)_?let us pray\._?", f): bl.append(("rub", "Let us pray.")); continue
                if re.match(r"_(V|R)\._ ", f): v = vr(f); prev = bl[-1] if bl else None; bl[-1:] = [("p", prev[1] + "\n" + v)] if prev and v.startswith("R.") and prev[1].startswith("V. ") else [prev, ("p", v)]; continue
                f = re.sub(r"\(\d+\)", "", f)
                bl.append(("p", "\n".join(x.strip() for x in raw) if len(raw) >= 3 and max(map(len, raw)) < 56 else f))
            # abbreviated prayers: "O most loving Jesus, etc., etc." -> the text given in full on an earlier day
            i = next((k for k, b in enumerate(bl) if b == ("sub", "Prayer")), None); out = []
            for k, b in enumerate(bl):
                h = re.match(r"(.+?),? etc\.,? etc\.$", b[1].replace(". etc", ", etc")) if b[0] == "p" else None
                if h:
                    key = fold2(h.group(1)); key = {"holy joseph spouse of mary": "holy st joseph spouse of mary"}.get(key, key)
                    hit = [v for q, v in full.items() if q.startswith(key[:28])]
                    if not hit: miss.append((m + 1, d + 1, h.group(1))); out.append(b)
                    else: out += hit[-1]
                else: out.append(b)
            if i is not None:
                tail = [b for b in bl[i + 1:]]
                if tail and "etc., etc" not in tail[0][1]: full.setdefault(fold2(tail[0][1])[:60], tail)
            if d + 1 <= DAYS[m]: put(f"devotionals/monthly/{m+1:02d}-{d+1:02d}.txt", dict(id=f"monthly-{m+1:02d}-{d+1:02d}", title=f"{MONTHS[m]} {d+1}", note=theme), out)
        gone = [d + 1 for d in range(DAYS[m]) if d not in pos]
        print("monthly", MONTHS[m], theme, len(pos), "missing", gone)
    print("unexpanded", miss)
def fold2(s): from_ = __import__("prayer_format").fold; return from_(s)

if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--force", action="store_true"); A = ap.parse_args()
    rosary(); imitation(); counsels(); monthly()
