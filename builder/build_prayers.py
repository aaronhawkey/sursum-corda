#!/usr/bin/env python3
"""content/prayers and content/devotionals -> EPUBs, index/prayers.json and index/devotionals.json. See content/README.md."""
import argparse, glob, json, os, re, shutil
from common import esc, pair, section, write_epub
from prayer_format import fold, para, parse, plain, render

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DAYS = ["sunday", "monday", "tuesday", "wednesday", "thursday", "friday", "saturday"]
SETS = ["joyful", "sorrowful", "glorious", "luminous"]
CSS = "h1.page, h2.page, div.bead { page-break-before: always; }\np.bead { text-align: center; margin: 0.2em 0 0.7em; }\np.pageno { text-align: center; font-size: 0.9em; margin: 0; }\n"
ORDINAL = ["First", "Second", "Third", "Fourth", "Fifth"]

def read(f):
    with open(f, encoding="utf-8") as h: return parse(h.read(), os.path.relpath(f, HERE))
def ascii_id(i, f):
    if not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", i or ""): raise ValueError(f"{f}: id must be lower-case letters, digits and hyphens: {i!r}")
    return i
def head(title, sub=""):
    return f'<h1 class="title">{esc(title)}</h1>\n' + (f'<p class="subtitle">{esc(sub)}</p>\n' if sub else "")
def lang(blocks): return "la" if any(b[0] == "pair" for b in blocks) else "en"

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--out", default=os.path.join(HERE, "out", "missal")); ap.add_argument("--content", default=os.path.join(HERE, "content"))
    for x in ("from", "to", "do", "version"): ap.add_argument("--" + x, dest="_" + x, help="accepted for uniformity, not used")
    a = ap.parse_args(); out, src = a.out, os.path.join(a.content, "prayers")
    for d in ("prayers", "devotionals"): shutil.rmtree(os.path.join(out, d), ignore_errors=True)
    cats = [tuple(x.strip() for x in l.split(":", 1)) for l in open(os.path.join(src, "categories.txt"), encoding="utf-8") if ":" in l]
    items = {}
    for f in sorted(glob.glob(os.path.join(src, "*", "*.txt"))):
        cat = os.path.basename(os.path.dirname(f))
        if cat.startswith("_"): continue
        m, bl = read(f); i = ascii_id(m.get("id"), f)
        if i in items: raise ValueError(f"id {i} is used twice: {f}")
        if not bl or not m.get("title"): raise ValueError(f"{f}: a prayer needs a title and some text")
        m["category"] = m.get("category") or cat
        if m["category"] not in dict(cats): raise ValueError(f"{f}: category {m['category']!r} is not in categories.txt")
        items[i] = (m, bl)
    index = []
    def emit(m, bl, body, extra="", text=None):
        file = f"prayers/{m['id']}.epub"; la = [x.strip() for x in m.get("title_la", "").split(";") if x.strip()]
        write_epub(os.path.join(out, file), m["title"], body, "missal-prayer-" + m["id"], lang=lang(bl), extra_css=extra)
        e = {"id": m["id"], "title": m["title"]}
        if la: e["title_la"] = la[0]
        e["category"] = m["category"]
        if m["tags"]: e["tags"] = m["tags"]
        e["file"] = file; e["text"] = fold(" ".join([m["title"], *la, *m["also"], text if text is not None else plain(bl)])); index.append(e)
    rosary(src, items, emit)
    order = {c: k for k, (c, _) in enumerate(cats)}
    key = lambda x: (order[x[1][0]["category"]], 0 if "basic" in x[1][0]["tags"] else 1, [int(t) if t.isdigit() else t for t in re.split(r"(\d+)", fold(x[1][0]["title"]))])
    for i, (m, bl) in sorted(items.items(), key=key):
        body = head(m["title"], m.get("title_la", "").split(";")[0].strip()) + render(bl)
        if m.get("note"): body += f'<p class="note">{esc(m["note"])}</p>\n'
        emit(m, bl, body)
    index.sort(key=lambda e: order[e["category"]])
    ids = {e["id"] for e in index}
    daily = json.load(open(os.path.join(src, "daily.json"), encoding="utf-8"))
    for k, v in daily.items():
        for lst in (v.values() if isinstance(v, dict) else [v]):
            for i in lst:
                if i not in ids: raise ValueError(f"daily.json: {k}: no prayer with id {i!r}")
    if sorted(daily["weekday"]) != sorted(DAYS): raise ValueError("daily.json: weekday needs the seven days")
    used = {e["category"] for e in index}
    save(out, "prayers", {"schema": 1, "categories": [{"id": c, "label": l} for c, l in cats if c in used], "prayers": index, "daily": daily})
    n = devotionals(os.path.join(a.content, "devotionals"), out)
    print(f"{len(index)} prayers in {len(used)} categories, {n} devotional readings")

def save(out, name, obj):
    os.makedirs(os.path.join(out, "index"), exist_ok=True); f = os.path.join(out, "index", name + ".json")
    with open(f + ".tmp", "w", encoding="utf-8") as h: json.dump(obj, h, ensure_ascii=False, separators=(",", ":"))
    os.replace(f + ".tmp", f)

# ---- the Rosary ------------------------------------------------------------------------------------------------
def split_h(blocks):
    """[(section title, blocks)]"""
    out = []
    for b in blocks:
        if b[0] == "h": out.append((b[1], []))
        else: out[-1][1].append(b)
    return out
def rosary(src, items, emit):
    m0, bl0 = read(os.path.join(src, "_rosary", "opening-and-closing.txt")); common = dict(split_h(bl0))
    P = lambda i: items[i][1]
    pater, ave, gloria, creed, salve = (render(P(i)) for i in ("our-father", "hail-mary", "glory-be", "apostles-creed", "salve-regina"))
    fatima = render(P("fatima-prayer")) if "fatima-prayer" in items else ""  # used if someone adds that file
    salve1 = render(P("salve-regina")[:1]); closing = render(common["Closing prayer"])
    sets = {k: read(os.path.join(src, "_rosary", k + ".txt")) for k in SETS}
    def page(h, title, body): return f'<div class="bead"><p class="pageno"><b>{esc(title)}</b></p>\n<p class="bead">{h}</p>\n{body}</div>\n'
    def bead(n, of): return f"Hail Mary {n} of {of}<br/>" + " ".join("●" if k < n else "○" for k in range(of))
    alt = "Holy Rosary; beads; five decades; Our Lady; "
    for s in SETS:
        m, bl = sets[s]; ms = split_h(bl)
        if len(ms) != 5: raise ValueError(f"_rosary/{s}.txt needs five mysteries")
        body = head(m["title"], "The Holy Rosary") + section("Opening prayers") + render(common["Sign of the Cross"]) + creed
        body += page("Our Father", "Opening prayers", pater) + "".join(page(bead(n, 3), "Opening prayers", ave) for n in (1, 2, 3)) + page("Glory Be", "Opening prayers", gloria)
        for n, (name, bs) in enumerate(ms):
            k = next((j for j, b in enumerate(bs) if b[0] == "sub"), len(bs)); med, prayer = bs[:k], bs[k + 1:]
            title = f"{ORDINAL[n]} Mystery: {name}"
            body += f'<h2 class="sec page">{esc(title)}</h2>\n' + render(med)
            body += page("Our Father", name, pater) + "".join(page(bead(j, 10), name, ave) for j in range(1, 11))
            body += page("Glory Be", name, gloria + fatima + (render([("rub", "Let us pray.")] + prayer) if prayer else ""))
        body += '<h2 class="sec page">Salve Regina</h2>\n' + salve1 + '<h2 class="sec page">Closing prayer</h2>\n' + closing + render(common["Sign of the Cross"])
        emit(dict(m, category="rosary", tags=["rosary"], also=[x for x in (alt + ("Mysteries of Light" if s == "luminous" else "Fifteen decades")).split(";")]), bl, body, CSS)
    body = head("The Rosary on a Few Pages", "Rosarium"); blocks = []
    for s in SETS:
        m, bl = sets[s]; body += section(m["title"]); blocks += bl
        for n, (name, bs) in enumerate(split_h(bl), 1):
            cite = next(b[1] for b in bs if b[0] == "rub"); body += f'<p><b>{n}. {esc(name)}</b> <span class="r">{esc(cite)}</span></p>\n' + render([b for b in bs if b[0] == "pair"][:1])
    body += section("The prayers") + "".join(f'<h3 class="sub">{t}</h3>\n{x}' for t, x in [("Sign of the Cross", render(common["Sign of the Cross"])), ("Apostles’ Creed", creed), ("Our Father", pater), ("Hail Mary", ave), ("Glory Be", gloria + fatima), ("Salve Regina", salve1), ("Closing prayer", closing)])
    emit(dict(id="rosary-compact", title="The Rosary on a Few Pages", title_la="Rosarium", category="rosary", tags=["rosary"], also=["Compact rosary", "Short rosary", "List of mysteries", "All mysteries"]), blocks, body)

# ---- devotionals -----------------------------------------------------------------------------------------------
def devotionals(src, out):
    res, total = [], 0
    for d in json.load(open(os.path.join(src, "devotionals.json"), encoding="utf-8")):
        entries = [] if d["mode"] == "cycle" else {}
        for f in sorted(glob.glob(os.path.join(src, d["id"], "*.txt"))):
            m, bl = read(f); stem = os.path.basename(f)[:-4]
            if not bl: raise ValueError(f"{f}: no text")
            file = f"devotionals/{d['id']}/{stem}.epub"; sub = m.get("note", "")
            write_epub(os.path.join(out, file), f"{d['title']}: {m['title']}", f'<p class="cite">{esc(d["title"])}</p>\n' + head(sub or m["title"], m["title"] if sub else "") + render(bl), f"missal-{d['id']}-{stem}", lang=lang(bl), author=d["author"])
            t = m["title"].replace("Chapter", "Ch.") + (f": {sub}" if sub else ""); e = {"title": t, "file": file}
            if d["mode"] == "cycle": entries.append(e)
            else:
                if not re.fullmatch(r"\d\d-\d\d", stem): raise ValueError(f"{f}: calendar files are named MM-DD.txt")
                entries[stem] = e
            total += 1
        res.append({**{k: d[k] for k in ("id", "title", "author", "mode")}, "entries": entries})
    save(out, "devotionals", {"schema": 1, "devotionals": res}); return total

if __name__ == "__main__": main()
