"""Extractors used by import_prayers.py: every function copies text out of a source checkout; nothing is typed here."""
import os, re, unicodedata

SRC = os.path.expanduser("~/missal-sources")
DO = SRC + "/divinum-officium/web/www/"
BOOKS = {  # key: (file, short citation)
    "gahan": ("g_62988/62988-0.txt", "W. Gahan OSA, The Complete Manual of Catholic Piety (Dublin, James Duffy, 1844); Project Gutenberg 62988"),
    "hammer": ("g_33676/33676.txt", "B. Hammer OFM, General Catholic Devotions (Benziger, 1909); Project Gutenberg 33676"),
    "helpers": ("g_33596/33596.txt", "B. Hammer OFM, Mary, Help of Christians, and the Fourteen Holy Helpers (Benziger, 1909); Project Gutenberg 33596"),
    "novenas": ("g_33671/33671.txt", "B. Hammer OFM, Mary, the Help of Christians: Novenas (Benziger, 1909); Project Gutenberg 33671"),
    "monthly": ("g_50739/50739-0.txt", "A. A. Lings, Our Monthly Devotions (Benziger, 1899); Project Gutenberg 50739"),
    "gregory": ("g_23673/23673.txt", "N. Montani, The St. Gregory Hymnal and Catholic Choir Book (1920); Project Gutenberg 23673"),
    "vianney": ("g_30879/30879.txt", "The Life of Blessed John B. Marie Vianney, with a Novena and Litany (J. Schaefer, 1911); Project Gutenberg 30879"),
    "bible": ("g_8300/8300.txt", "Douay-Rheims Bible, Challoner revision; Project Gutenberg 8300"),
    "counsels": ("g_33649/33649.txt", "B. Hammer OFM, Thoughts and Counsels of the Saints for Every Day of the Year; Project Gutenberg 33649"),
    "imitation": ("git1653/1653.txt", "Thomas a Kempis, The Imitation of Christ, tr. William Benham; Project Gutenberg 1653"),
}
DOCITE = "Divinum Officium (github.com/DivinumOfficium/divinum-officium)"
_cache = {}

def lines(book):
    if book not in _cache:
        raw = open(f"{SRC}/{BOOKS[book][0]}", "rb").read()
        try: t = raw.decode("utf-8-sig")
        except UnicodeDecodeError: t = raw.decode("latin-1")
        t = t.replace("\r\n", "\n").replace("\u2010", "-").replace("\u2011", "-").replace("\u00ad", "")
        L = t.split("\n")
        for i, l in enumerate(L):
            if re.match(r"\*\*\* ?END OF", l) or l.startswith("End of Project Gutenberg") or l.startswith("End of the Project"): L = L[:i]; break
        _cache[book] = [None if re.fullmatch(r"\s*\{\d+\}\s*", l) else l.rstrip() for l in L]
    return _cache[book]

def norm(s): return re.sub(r"\s+", " ", (s or "").replace("_", "")).strip()

def find(book, text, after=0):
    L = lines(book)
    if text == "EOF": return len(L)
    if book == "monthly": after = max(after, 590)  # past the table of contents
    for i in range(after, len(L)):
        if norm(L[i]) == norm(text): return i
    raise LookupError(f"{book}: {text!r} not found after line {after}")

CAPS_KEEP = {"GOD": "God", "LORD": "Lord", "JESUS": "Jesus", "CHRIST": "Christ", "MARY": "Mary", "FATHER": "Father", "THEE": "Thee", "THY": "Thy",
             "MOTHER": "Mother", "QUEEN": "Queen", "I": "I", "O": "O", "ST": "St", "HOLY": "Holy", "CHURCH": "Church", "HELPERS": "Helpers", "OUR": "our", "NAZARETH": "Nazareth", "JOSEPH": "Joseph", "DAMASCENE": "Damascene"}
def uncap(p):
    """Books set the first words of a prayer in capitals (O GOD, who ...): restore normal case."""
    if p[:1] == '"' and re.match(r"[A-Z]{2,}\b", p[1:]): return '"' + uncap(p[1:])
    m = re.match(r"(\d+\. )([A-Z]{2,}\b.*)", p, re.S)
    if m: return m.group(1) + uncap(m.group(2))
    if p.startswith("MARY'S "): return "Mary's " + p[7:]
    m = re.match(r"((?:[A-Z]{2,}|[AIO])\b[.,]?(?: |$))+", p)
    if not m or not re.search(r"[A-Z]{2,}", m.group(0)): return p
    ws, out = m.group(0).split(" "), []
    for k, w in enumerate(ws):
        core = w.rstrip(".,"); tail = w[len(core):]
        if k and ws[k - 1] == "ST.": out.append(core.capitalize() + tail); continue
        out.append((CAPS_KEEP.get(core) or core.lower()) + tail if k else (core if len(core) == 1 else core.capitalize()) + tail)
    if len(out) > 1 and p.startswith("HOLY "): out[1] = out[1]
    return " ".join(out) + p[m.end():]

SMALL = {"of", "the", "and", "to", "in", "for", "a", "an", "on", "at", "his", "from", "by", "with", "is"}
def title_case(s):
    w = s.lower().split()
    return " ".join(x if i and x in SMALL else x[:1].upper() + x[1:] for i, x in enumerate(w))

def vr(line):
    line = re.sub(r"^_?V_?\._? and _?R_?\._? ", "V. and R. ", line)
    line = re.sub(r"^_?(V|Vers|R|Resp)_?\._? +", lambda m: ("V. " if m.group(1)[0] == "V" else "R. "), line)
    return re.sub(r"^_(V|R)\._ ", r"\1. ", line)

def join_lines(ls, litany):
    """Prose to one line; litanies to one line per invocation."""
    if not litany: return " ".join(l.strip() for l in ls)
    out, buf = [], ""
    for l in ls:
        l = l.strip()
        buf = (buf + " " + l).strip()
        if re.search(r"([.!]_?|_[.!]?)$", buf) or re.search(r"(on us|hear us|for us),?$", buf): out.append(buf); buf = ""
    if buf: out.append(buf)
    k = 1
    while k < len(out):  # "Have mercy on us, / O Lord." is one invocation
        if out[k - 1].endswith(",") and re.match(r"O [A-Z]\w+[.!]$", out[k]): out[k - 1] += " " + out.pop(k)
        else: out[k - 1] = re.sub(r",$", ".", out[k - 1]); k += 1
    out = [x for l in out for x in re.split(r"\n", re.sub(r"^_?V_?\._? (.*?) _?R_?\._? ", r"V. \1\nR. ", l))]
    return "\n".join(out)

SUBWORDS = re.compile(r"^(_?(Prayer|Practice|Meditation|Ejaculation|Invocation|Petition|Offering)_?)$", re.I)
def is_head(p, book):
    q = norm(p)
    if re.match(r"(?i)(our father|hail mary|glory be|amen|v\. |r\. |o |jesus, |lord|christ,|holy, )", q) or "etc" in q or "&c" in q: return False
    if len(q) > 75: return False
    if SUBWORDS.match(p.strip()): return True
    if q.isupper() and len(q) > 3: return True
    if book == "monthly":
        return bool(re.fullmatch(r"([A-Z][\w’'.-]*:? ?|of |the |and |to |in )+\.", q)) and "," not in q and len(q.split()) > 1
    if book == "gahan": return False
    return not re.search(r"[.,;!?:]$", q) and q[:1].isupper() and len(q.split()) > 1

def book(name, start, end=None, after=0, mode="", skip_start=True, drop=(), gap=None, fix=()):
    """Copy the section headed `start` up to the line `end` (or the next big gap / centred heading)."""
    L = lines(name); i = find(name, start, after); a = i + 1 if skip_start else i
    if end is not None: b = find(name, end, a)
    else:
        b, blanks, seen = a, 0, False
        lim = gap or (3 if name in ("monthly", "gregory") else 2)
        while b < len(L):
            l = L[b]
            if l is None: b += 1; continue
            if l == "": blanks += 1
            else:
                centred = name == "gahan" and re.match(r"\s{5,}\S", l) and not mode == "verse"
                if seen and (blanks >= lim and name != "gahan" or centred): break
                if centred is None or not centred: seen = True
                blanks = 0
            b += 1
    text = "\n".join(l for l in L[a:b] if l is not None)
    text = re.sub(r"\[(Footnote|Illustration|Image|Transcriber)[^\]]*\]", "", text)
    out, litany = [], "litany" in mode
    text = re.sub(r"(?m)^(_(?:Ejaculation|Prayer|Practice|Meditation|Invocation)_)\n(?=\S)", r"\1\n\n", text)
    for para in re.split(r"\n\s*\n", text):
        ls = [l for l in para.split("\n") if l.strip()]
        if not ls: continue
        flat = " ".join(x.strip() for x in ls)
        if re.fullmatch(r"\s*[IVX]+\.?", flat): continue
        if re.match(r"(?i)_?(indulgence|an indulgence)", flat) or any(re.search(d, flat) for d in drop): continue
        if re.fullmatch(r"-+|\* ?\* ?\*.*|Page [\d-]+", flat): continue
        ind = min(len(l) - len(l.lstrip()) for l in ls)
        if re.fullmatch(r"(?i)_?let us pray\.?_?", flat): out.append(("rub", "Let us pray.")); continue
        if re.match(r"_?(V|Vers|R|Resp)_?\.", ls[0].strip()):
            cur = []
            for l in ls:
                l2 = vr(l.strip())
                if re.match(r"[VR]\. ", l2) or not cur: cur.append(l2)
                else: cur[-1] += " " + l2
            if out and out[-1][0] == "p" and re.match(r"V\. ", out[-1][1].split("\n")[-1]) and cur[0].startswith("R. "): out[-1] = ("p", out[-1][1] + "\n" + "\n".join(cur))
            else: out.append(("p", "\n".join(cur)))
            continue
        if len(ls) <= 2 and re.fullmatch(r"\(_[^()]*_\)", flat): out.append(("rub", norm(flat)[1:-1])); continue
        if re.match(r"\[.*\]$", flat): out.append(("rub", norm(flat)[1:-1])); continue
        if ind >= 5 and name == "gahan" and mode != "verse": out.append(("sub", norm(flat).rstrip("."))); continue
        if len(ls) <= 2 and is_head(flat, name) and mode != "verse":
            q = norm(flat).rstrip("."); out.append(("sub", title_case(q) if q.isupper() else q)); continue
        if litany: 
            t = join_lines(ls, True)
            if out and out[-1][0] == "p" and "\n" not in t and not re.match(r"[VR]\. ", t) and len(t) < 200 and len(out[-1][1].split("\n")) < 8 and len(out[-1][1].split("\n")[-1]) < 200: out[-1] = ("p", out[-1][1] + "\n" + uncap(t))
            else: out.append(("p", uncap(t)))
        elif mode == "verse" or (name == "monthly" and len(ls) >= 3 and max(map(len, ls)) < 56) or (ind >= 2 and name in ("hammer", "helpers", "novenas") and len(ls) > 1): out.append(("p", "\n".join([uncap(ls[0].strip())] + [l.strip() for l in ls[1:]])))
        elif ind >= 2 and name in ("gahan", "monthly") and "text" not in mode: out.append(("rub", norm(flat) if "keep" not in mode else flat))
        else: out.append(("p", uncap(re.sub(r"  +", " ", flat))))
    for old, new in fix:
        if not any(old in x for b_ in out for x in b_[1:]): raise LookupError(f"fix {old!r} not needed in {name}:{start}")
        out = [(b_[0],) + tuple(x.replace(old, new) for x in b_[1:]) for b_ in out]
    if not out: raise LookupError(f"empty section {name}:{start}")
    return out

# ---- Divinum Officium -----------------------------------------------------------------------------------------
def do_raw(path, sec, lang):
    f = f"{DO}{path.split('/',1)[0]}/{lang}/{path.split('/',1)[1]}.txt"
    t = unicodedata.normalize("NFC", open(f, encoding="utf-8-sig").read().replace("\r\n", "\n"))
    m = re.search(r"^\[" + re.escape(sec) + r"\][^\n]*\n(.*?)(?=^\[|\Z)", t, re.S | re.M)
    if not m: raise LookupError(f"{lang} {path} [{sec}]")
    return m.group(1).strip("\n")

def do_clean(t, lang):
    """Flatten the DO mark-up to lines; '_' separates stanzas."""
    out, skip = [], False
    t = re.sub(r"/:.*?:/", "", t); t = re.sub(r"~ *\n(?:r\. )?", " ", t); t = re.sub(r"\{:.*?:\}", "", t)
    for l in t.split("\n"):
        l = l.strip()
        if skip: skip = False; continue
        if re.match(r"\(sed ", l): skip = True; continue
        if not l or l.startswith(("!", "#")): continue
        if l.startswith("$"):
            k = l[1:].rstrip(". ").strip()
            if k == "Oremus": l = "Orémus." if lang == "Latin" else "Let us pray."
            else:
                r = do_raw("horas/Psalterium/Common/Prayers", {"Per eundem": "Per eumdem"}.get(k, k), lang)
                out += do_clean(r, lang); continue
        elif l.startswith("&Gloria"): out += do_clean(do_raw("horas/Psalterium/Common/Prayers", "Gloria", lang), lang); continue
        elif l.startswith(("@", "&")): raise LookupError("unresolved " + l)
        l = re.sub(r"^[vr]\. ?", "", l); l = re.sub(r"^\d\. (?=[A-Z])", "", l)
        l = re.sub(r"\s*\+{1,3}(?=\s)", "", l).replace("†", "").replace("‡", "")
        l = re.sub(r"\s+", " ", l).strip()
        if l: out.append(l)
    return out

def groups(ls):
    g = [[]]
    for l in ls:
        if l == "_": g.append([])
        else: g[-1].append(l)
    return [x for x in g if x]

def nostar(l): return re.sub(r"^\* ", "", l).replace(" * ", " ")
def pairs(la, en, chunk=None):
    """Line lists -> pair blocks, stanza by stanza when the two agree."""
    a, b = groups(map(nostar, la)), groups(map(nostar, en))
    if len(a) != len(b): a, b = [sum(a, [])], [sum(b, [])]
    out = []
    for x, y in zip(a, b):
        if chunk and len(x) == len(y):
            for i in range(0, len(x), chunk): out.append(("pair", "\n".join(x[i:i+chunk]), "\n".join(y[i:i+chunk])))
        else: out.append(("pair", "\n".join(x), "\n".join(y)))
    return out

def do(path, sec, chunk=None, en_sec=None):
    return pairs(do_clean(do_raw(path, sec, "Latin"), "Latin"), do_clean(do_raw(path, en_sec or sec, "English"), "English"), chunk)

def do_en(path, sec): return do_clean(do_raw(path, sec, "English"), "English")
def do_la(path, sec): return do_clean(do_raw(path, sec, "Latin"), "Latin")

def psalm(n, gloria=True, chunk=2):
    r = {}
    for lang in ("Latin", "English"):
        v = []
        for l in open(f"{DO}horas/{lang}/Psalterium/Psalmorum/Psalm{n}.txt", encoding="utf-8-sig"):
            l = unicodedata.normalize("NFC", l.strip())
            m = re.match(r"(\d+:\d+[a-z]?) (.*)", l)
            if not m:
                if n != 234 or not l or l.startswith("("): continue
                m = re.match(r"()(.*)", l)
            s = re.sub(r"\(\d+[a-z]?\) ?", "", m.group(2)); s = re.sub(r"[†‡+]", "", s); v.append((m.group(1), re.sub(r"\s+", " ", s).strip()))
        r[lang] = v
    a, b = r["Latin"], r["English"]
    if [x for x, _ in a] != [x for x, _ in b]:
        if len(a) != len(b): raise LookupError(f"psalm {n}: verse divisions differ {len(a)} {len(b)}")
    out = [("pair", "\n".join(x for _, x in a[i:i+chunk]), "\n".join(x for _, x in b[i:i+chunk])) for i in range(0, len(a), chunk)]
    if gloria: out += do("horas/Psalterium/Common/Prayers", "Gloria")
    return out

BK = {"Matt": ("Mt", "THE HOLY GOSPEL OF JESUS CHRIST ACCORDING TO SAINT MATTHEW"), "Mark": ("Mc", "ACCORDING TO ST. MARK"), "Luke": ("Lc", "ACCORDING TO ST. LUKE"),
      "John": ("Jo", "ACCORDING TO ST. JOHN"), "Acts": ("Ac", "THE ACTS OF THE APOSTLES"), "Cant": ("Ct", "SOLOMON'S CANTICLE OF CANTICLES"), "Apoc": ("Ap", "THE APOCALYPSE OF ST. JOHN THE APOSTLE")}
def dr(bk, ch, v):
    L = lines("bible"); start = None
    for i, l in enumerate(L):
        if l and BK[bk][1] in l and l == l.upper() : start = i
    if start is None: raise LookupError(bk)
    for i in range(start, len(L)):
        if L[i] and L[i].startswith(f"{ch}:{v}. "):
            j = i; buf = []
            while L[j]: buf.append(L[j].strip()); j += 1
            return " ".join(buf).split(". ", 1)[1]
    raise LookupError(f"{bk} {ch}:{v}")
def vulg(bk, ch, v):
    if "vulg" not in _cache: _cache["vulg"] = [l.rstrip("\n") for l in open(DO + "horas/Help/vulgate.txt", encoding="utf-8-sig")]
    for l in _cache["vulg"]:
        if l.startswith(f"{BK[bk][0]} {ch} {v} "): return unicodedata.normalize("NFC", l.split(" ", 3)[3].strip())
    raise LookupError(f"vulgate {bk} {ch}:{v}")
def cut(text, a, b=None):
    """The part of `text` from phrase a through phrase b; both must be there."""
    i = text.index(a); j = text.index(b, i) + len(b) if b else len(text)
    return text[i:j]
