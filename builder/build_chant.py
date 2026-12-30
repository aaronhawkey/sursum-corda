#!/usr/bin/env python3
"""Chant layer: one PNG per staff line, plus index/chant.json (format: SPEC.md, "Chant layer").

    python3 build_chant.py --out DIR [--jgabc PATH] [--cache DIR] [--from D] [--to D] [--report FILE]

DIR/missal must already hold the output of build_mass.py: the days, their masses and their texts are read from there.

Scores: the gabc/ folder of https://github.com/bbloomf/jgabc (repository: Unlicense). They are GregoBase
transcriptions with GregoBase's numbers (https://gregobase.selapa.net, CC0) of the Graduale Romanum and the
Liber Usualis, both 1961. Each fragment's `source` names its number and book page.
Engraving: gregorio + lualatex (Ubuntu: texlive-music texlive-luatex texlive-latex-extra texlive-plain-generic texlive-metapost
fonts-sil-charis poppler-utils). Renders are cached by score text and settings, so a second run is quick.
"""
import argparse, collections, concurrent.futures as cf, datetime as dt, hashlib, html, json, os, re, shutil
import subprocess, sys, tempfile, unicodedata, zipfile
from difflib import SequenceMatcher
from PIL import Image, ImageOps

HOME = os.path.expanduser("~")
# 990px: the text column of a 1072px Kindle at KOReader's default margins, less the side rule of div.proper.
WIDTH, DPI = 990, 300

# ---------------------------------------------------------------- engraving
TEX = r"""\documentclass{article}
\usepackage[paperwidth=%(w).4fin,paperheight=60mm,hmargin=0.3mm,top=18mm]{geometry}
\usepackage{fontspec}\setmainfont{Charis SIL}
\usepackage[autocompile]{gregoriotex}
\pagestyle{empty}\parindent=0pt
%% One staff line per page: the page is too low for two, and every line may end a page.
\setlength\textheight{1mm}
\grechangestaffsize{15}\grechangestafflinethickness{22}
\grechangedim{spacelinestext}{0.52cm}{scalable}
\gresetlyriccentering{vowel}
\begin{document}\fontsize{11}{12}\selectfont
%(body)s
\end{document}
"""

def gabc_split(text):
    head, _, body = text.replace("\r", "").partition("%%\n")
    h = {}
    for m in re.finditer(r"^([\w-]+):\s*(.*?);*\s*$", head, re.M): h.setdefault(m.group(1), m.group(2).strip())
    return h, body

# The Missal's text of Ember Wednesday of Pentecost turns the two halves of this chant round; day table Pent0w.
TURNED = {("communion", "pacemrelinquovobispacemmeamdovobis"): "91"}

# St Thomas falls in Advent, but Divinum Officium prints Low Sunday's communion there with its Eastertide alleluias.
# The Graduale (1961, p. 407; day table Dec21) has the chant without them.
FIXED = {("12-21", "communion"): "589"}

def cache_key(text): return hashlib.sha256((TEX + f"{WIDTH} {DPI} v2" + text).encode()).hexdigest()[:20]

def engrave(batch, cache):
    """batch: [(key, gabc text)]. Writes cache/KEY/1.png.. for each. Returns {key: error} for failures."""
    with tempfile.TemporaryDirectory(prefix="chant") as d:
        body = []
        for i, (key, text) in enumerate(batch):
            h, notes = gabc_split(text)
            mode = re.sub(r"[^0-9a-zA-Z]", "", h.get("mode", ""))
            with open(f"{d}/s{i}.gabc", "w") as f: f.write(f"name: s{i};\n%%\n{notes.strip()}\n")
            ann = r"\greannotation{%s.}" % mode if mode else ""
            body.append(r"\clearpage\typeout{@@S%d:\thepage}%s\gregorioscore{s%d}\par" % (i, ann, i))
        body.append(r"\clearpage\typeout{@@S%d:\thepage}" % len(batch))
        with open(f"{d}/b.tex", "w") as f: f.write(TEX % {"w": WIDTH / DPI, "body": "\n".join(body)})
        r = subprocess.run(["lualatex", "--shell-escape", "-interaction=nonstopmode", "-halt-on-error", "b.tex"],
                           cwd=d, capture_output=True, text=True, errors="replace", timeout=900)
        start = {int(a): int(b) for a, b in re.findall(r"@@S(\d+):(\d+)", r.stdout)}
        warn = re.findall(r"error:.*", r.stdout + r.stderr)
        if r.returncode or warn or len(start) != len(batch) + 1:
            if len(batch) == 1:
                return {batch[0][0]: (warn or re.findall(r"^!.*", r.stdout, re.M) or ["lualatex failed"])[0]}
            errs = {}
            half = len(batch) // 2
            for part in (batch[:half], batch[half:]): errs.update(engrave(part, cache))
            return errs
        # 4x, then a box filter down to four greys: even staff lines and smooth text.
        subprocess.run(["pdftoppm", "-r", str(DPI * 4), "-gray", "b.pdf", "p"], cwd=d, check=True)
        pages = {int(re.search(r"(\d+)\.pgm", p).group(1)): p for p in os.listdir(d) if p.endswith(".pgm")}
        errs = {}
        for i, (key, _) in enumerate(batch):
            dest, tmp = f"{cache}/{key}", f"{cache}/{key}.{os.getpid()}"
            os.makedirs(tmp, exist_ok=True)
            n = 0
            for p in range(start[i], start[i + 1]):
                if p not in pages: continue
                im = Image.open(f"{d}/{pages[p]}")
                im = im.resize((WIDTH, im.height // 4), Image.BOX)
                box = ImageOps.invert(im).getbbox()
                if not box: continue
                im = im.crop((0, box[1], WIDTH, box[3])).point(lambda v: (v * 3 + 127) // 255)
                im.putpalette([0] * 3 + [85] * 3 + [170] * 3 + [255] * 3)
                n += 1
                im.save(f"{tmp}/{n}.png", bits=2, optimize=True)
            if not n: errs[key] = "no staff lines"; shutil.rmtree(tmp); continue
            shutil.rmtree(dest, ignore_errors=True); os.rename(tmp, dest)
        return errs

# ---------------------------------------------------------------- text comparison
def letters(s):
    """Latin words, spelling differences between editions removed (accents, j/i, ae ligatures, a few doublets)."""
    s = s.lower().replace("æ", "ae").replace("œ", "oe").replace("ǽ", "ae")
    s = "".join(c for c in unicodedata.normalize("NFD", s) if not unicodedata.combining(c))
    s = s.replace("æ", "ae").replace("œ", "oe").replace("j", "i").replace("-", "")
    return re.findall(r"[a-z]+", s)

ALLELUIA = "alleluia"

def once(words):
    """A phrase of three words or more sung twice running is printed once in the missal."""
    out = []
    for w in words:
        out.append(w)
        for k in range(3, min(12, len(out) // 2) + 1):
            if out[-k:] == out[-2 * k:-k] and len("".join(out[-k:])) > 14 and "agnus" not in out[-k:]: del out[-k:]; break
    return out

def core(words):
    """(text without its alleluias as one letter string, number of alleluias). Words are joined because
    gabc and missal divide some of them differently (et enim / etenim)."""
    j = "".join(once(words))
    n = j.count(ALLELUIA)
    j = j.replace(ALLELUIA, "")
    for a, b in (("quotidie", "cotidie"), ("coel", "cael"), ("exs", "ex"), ("michi", "mihi"), ("nunquam", "numquam"),
                 ("quidquid", "quicquid"), ("ierusalem", "hierusalem"), ("adsum", "assum"), ("tanquam", "tamquam")): j = j.replace(a, b)
    return j, n

def gabc_words(body, slot):
    """The sung words of a score, without rubrics; for an introit without the doxology and its ending."""
    b = re.sub(r"%[^\n]*", "", body)
    b = re.sub(r"<eu>.*?</eu>", "", b, flags=re.S)
    b = re.sub(r"<alt>.*?</alt>|<v>.*?</v>", "", b, flags=re.S)
    b = re.sub(r"\([^)]*\)", "", b)                       # notes; what is left are the syllables
    b = re.sub(r"<i>.*?</i>|<c>.*?</c>", " ", b, flags=re.S)  # Ps., ij., T. P.
    b = re.sub(r"<sp>'?(ae|æ)</sp>", "ae", b); b = re.sub(r"<sp>'?(oe|œ)</sp>", "oe", b)
    b = re.sub(r"<sp>.*?</sp>", " ", b); b = re.sub(r"<[^>]*>", "", b)
    b = re.sub(r"\{([^}]*)\}", r"\1", b).replace("~", " ")
    b = re.sub(r"\b[Ee]\s*u\s*o\s*u\s*a\s*e\b.*", "", b, flags=re.S)
    w = letters(b)
    return cut_gloria(w, 2) if slot == "introit" else w

def cut_gloria(w, least=4):
    """Introit: antiphon and verse only, without the doxology and the antiphon's repeat."""
    for i in range(1, len(w) - 1):
        if w[i] == "gloria" and w[i + 1] == "patri": return w[:i]
    for k in range(len(w) // 2, least - 1, -1):   # Passiontide: repeat (in scores a cue) without a doxology
        if w[-k:] == w[:k] and len(w) > 2 * k: return w[:-k]
    return w

# ---------------------------------------------------------------- scores
PART = {"introitus": "introit", "graduale": "gradual", "alleluia": "alleluia", "tractus": "tract",
        "sequentia": "sequence", "offertorium": "offertory", "communio": "communion"}
LABEL = {"introit": "Introit", "gradual": "Gradual", "alleluia": "Alleluia", "tract": "Tract",
         "sequence": "Sequence", "offertory": "Offertory", "communion": "Communion"}

ROMAN = "I II III IV V VI VII VIII IX X XI XII XIII XIV XV XVI XVII XVIII".split()
# The Kyriale's Mass ordinaries: jgabc's ordinarydata.js, whose numbers are GregoBase's, with the headings of the
# Graduale Romanum 1961. (kyrie, gloria, sanctus, agnus, ite); None = the Kyriale gives none there.
KYRIALE = [
    ("Lux et origo", "Eastertide", 1143, 2980, 300, 2977, 2987),
    ("Kyrie fons bonitatis", "feasts of the I class", 309, 862, 1279, 555, 804),
    ("Kyrie Deus sempiterne", "feasts of the I class", 825, 71, 566, 578, 1280),
    ("Cunctipotens Genitor Deus", "feasts of the II class", 1061, 2978, 2518, 264, 353),
    ("Kyrie magnae Deus potentiae", "feasts of the II class", 474, 337, 2984, 1241, 1006),
    ("Kyrie Rex Genitor", "feasts of the II class", 2903, 321, 431, 387, 1160),
    ("Kyrie Rex splendens", "feasts of the II class", 1262, 721, 1089, 2985, 31),
    ("De Angelis", "feasts of the II class", 1184, 961, 1384, 2760, 832),
    ("Cum jubilo", "feasts of Our Lady", 2976, 2771, 587, 707, 2989),
    ("Alme Pater", "feasts of Our Lady", 795, 1204, 2770, 2981, 2989),
    ("Orbis factor", "Sundays of the year", 2982, 303, 1106, 1243, 856),
    ("Pater cuncta", "feasts of the III class", 2068, 2114, 1062, 759, 37),
    ("Stelliferi Conditor orbis", "feasts of the III class", 137, 2107, 1067, 2886, 878),
    ("Jesu Redemptor", "feasts of the III class", 441, 908, 2979, 2076, 2986),
    ("Dominator Deus", "weekdays of Christmastide", 393, 2975, 386, 959, 620),
    ("", "weekdays of the year", 545, None, 2990, 1336, 620),
    ("", "Sundays of Advent and Lent", 272, None, 871, 1137, 620),
    ("Deus Genitor alme", "weekdays of Advent and Lent, vigils, Ember days", 2522, None, 298, 2412, 620),
]
CREDOS = [("1", 344), ("2", 2983), ("3", 749), ("4", 678), ("5", 955), ("6", 2934)]
ASPERGES = {"asperges": (497, "Asperges me"), "vidi": (958, "Vidi aquam")}
ITE_EASTER_OCTAVE, BENEDICAMUS, REQUIESCANT = 2988, 612, 823
REQUIEM = {"kyrie": 541, "sanctus": 298, "agnus": 2118, "ite": REQUIESCANT}

class Scores:
    def __init__(self, root):
        self.dir = root + "/gabc"
        self.by_slot = collections.defaultdict(list)
        self.fragments, self.texts, self.joined = {}, {}, {}
        # Which scores the 1961/62 books' own day tables use: settles ties between two melodies of one text.
        self.used = collections.Counter(re.findall(r'"\w\wID": (\d+)', open(root + "/propersdata.js").read()))
        self.vatican = set(re.findall(r'parenthetic:"Vatican",id:(\d+)', open(root + "/propersdata.js").read()))
        for f in sorted(os.listdir(self.dir)):
            if not re.fullmatch(r"\d+a?\.gabc", f): continue
            h, body = gabc_split(open(f"{self.dir}/{f}").read())
            slot = PART.get(h.get("office-part", "").lower())
            if not slot: continue
            c, n = core(gabc_words(body, slot))
            if len(c) >= 12: self.by_slot[slot].append((f[:-5], c, n, h, bool(re.search(r"T\.\s*P\.", body)), "gloriapatri" in "".join(letters(re.sub(r"\([^)]*\)|<[^>]*>", "", body)))))

    def add(self, fid, num, title):
        """Register a score as a fragment; it is engraved later."""
        text = open(f"{self.dir}/{num}.gabc").read()
        h, _ = gabc_split(text)
        self.texts[fid] = text
        book = h.get("book", "").split(" & ")[0]
        self.fragments[fid] = {"title": title, "images": [], "source": f"GregoBase {num}" + (f"; {book}" if book else "")}
        return fid

    def match(self, slot, text):
        """Best score for a Latin text: (number, how) or (None, why). The words must be the same."""
        words = letters(text)
        gloria = "gloriapatri" in "".join(words)
        if slot == "introit": words = cut_gloria(words)
        want, n = core(words)
        if len(want) < 12: return None, "no text"
        if n and (slot, want) in TURNED: return TURNED[slot, want], "near"
        best = []
        grams = {want[i:i + 5] for i in range(0, len(want) - 4)}
        for num, c, m, h, tp, doxology in self.by_slot[slot]:
            if c != want:
                if abs(len(c) - len(want)) > 0.06 * len(want) + 2 and num not in READ: continue
                g = {c[i:i + 5] for i in range(0, len(c) - 4)}
                if len(g & grams) < 0.6 * len(grams): continue
                sim = SequenceMatcher(None, want, c, autojunk=False).ratio()
                if sim < (READ_MIN if num in READ else LOOSE if c[:16] == want[:16] else NEAR): continue
            else: sim = 1.0
            # An alleluia too many or too few is another version of the chant, except where the score itself
            # labels it "T. P." (sung in Eastertide only).
            gap = abs(m - n)
            if slot in ("alleluia", "gradual", "sequence"): gap = 0    # there it is the refrain, written once or twice
            elif num in READ or tp and m > n: gap = 0
            best.append((gap, -sim, slot == "introit" and doxology != gloria, num in self.vatican, -self.used[num], int(num.rstrip("a")), num))
        if not best: return None, "no score"
        best.sort()
        if best[0][0]: return None, "alleluias differ"
        same = [b for b in best if b[:4] == best[0][:4]]
        return best[0][6], ("exact" if best[0][1] == -1 else "near") + (" tie" if len(same) > 1 else "")

    def proper(self, slot, text):
        """Fragment id for a day's text, or None, and how it went."""
        num, how = self.match(slot, text)
        paras = [p for p in text.split("\n") if core(letters(p))[0]]
        if not num and slot in ("alleluia", "gradual") and 2 <= len(paras) <= 6:
            # Eastertide has two alleluias, each with its verse; and the page may give gradual and alleluia as one.
            # (Vigil of Pentecost: alleluia and tract.)
            for i, second in [(i, x) for i in range(1, len(paras)) for x in ("alleluia", "tract")]:
                two = [self.proper(x, "\n".join(p)) for x, p in ((slot, paras[:i]), (second, paras[i:]))]
                if all(f for f, _ in two):
                    fid = two[0][0] + "_" + two[1][0][1:]
                    self.joined[fid] = [f for f, _ in two]
                    return fid, "near" if any("near" in h for _, h in two) else "exact"
        if not num: return None, how
        fid = "p" + num
        if fid not in self.fragments:
            h, _ = gabc_split(open(f"{self.dir}/{num}.gabc").read())
            self.add(fid, num, f"{LABEL[slot]}: {h.get('name', '').strip()}")
        return fid, how
# Missal and Gradual differ by a word here and there. Every pair between these limits was read through by hand.
NEAR, LOOSE = 0.96, 0.92
# Scores of the same chant whose text in the Graduale is further from the Missal's than that (a repeated or missing
# phrase, another word order, an alleluia more or less). Each was compared by hand with the day's text, and the
# Graduale-based day tables in jgabc's propersdata.js give the same score for that day.
READ, READ_MIN = {"920", "538", "1183", "798", "591", "1248", "458", "731", "60", "1054", "1322", "236", "28", "799", "822",
    "339", "709", "900", "1308", "821", "600", "338", "1199", "200", "409", "552", "224", "702", "534", "523", "42", "981",
    "190", "715", "159", "231", "567", "919"}, 0.8

# ---------------------------------------------------------------- the day's Masses, from build_mass.py's output
MARK = re.compile(r"<!--chant:(\w+)-->")

def read_slots(epub):
    """[(slot key, Latin text)] in page order. The second gradual of a Mass has the key gradual#2, and so on."""
    with zipfile.ZipFile(epub) as z:
        page = "".join(z.read(n).decode() for n in z.namelist() if n.endswith((".xhtml", ".html")))
    out, seen = [], collections.Counter()
    marks = list(MARK.finditer(page))
    for i, m in enumerate(marks):
        end = marks[i + 1].start() if i + 1 < len(marks) else len(page)
        part = page[m.end():end]
        part = re.split(r"<h[1-6]\b", part, maxsplit=1)[0]
        seen[m.group(1)] += 1
        n = seen[m.group(1)]
        out.append((m.group(1) + (f"#{n}" if n > 1 else ""), latin(part)))
    return out

def latin(part):
    """The Latin of a stretch of our markup, without rubrics and references. Paragraphs are separated by newlines."""
    # Latin stands in a pair's div.la, or alone in <p lang="la"> where the English has no counterpart
    part = "\n".join(a or b for a, b in re.findall(r'<div class="la"[^>]*>(.*?)</div>|<p lang="la">(.*?</p>)', part, re.S))
    part = re.sub(r'<p class="(?:rub|cite|note)"[^>]*>.*?</p>|<span class="r"[^>]*>.*?</span>', " ", part, flags=re.S)
    return html.unescape(re.sub(r"<[^>]*>", "", part.replace("</p>", "</p>\n")))

# ---------------------------------------------------------------- suggested ordinary
def easter(y):
    a, b, c = y % 19, y // 100, y % 100
    h = (19 * a + b - b // 4 - (b - (b + 8) // 25 + 1) // 3 + 15) % 30
    l = (32 + 2 * (b % 4) + 2 * (c // 4) - h - c % 4) % 7
    m = (a + 11 * h + 22 * l) // 451
    return dt.date(y, (h + l - 7 * m + 114) // 31, (h + l - 7 * m + 114) % 31 + 1)

def season(d):
    e = easter(d.year)
    advent = dt.date(d.year, 12, 3) - dt.timedelta((dt.date(d.year, 12, 3).weekday() + 1) % 7)
    if d >= dt.date(d.year, 12, 25) or d <= dt.date(d.year, 1, 13): return "christmas"
    if d >= advent: return "advent"
    if e - dt.timedelta(46) <= d < e: return "lent"
    if e <= d <= e + dt.timedelta(55): return "easter"      # to the Saturday after Pentecost
    return "year"

MARIAN = re.compile(r"Our Lady|B\. ?M\. ?V|Mari[æa]e? Virgin|Beat[æa]e? Mari[æa]|Matris Jesu|Immaculat[æa]|Rosari|Septem Dolor|S(anct[æa]|\.) Mari[æa]e? (Sabbato|in Sabbato|ad Nives)|Nominis Mari|Cordis Mari", re.I)

def suggest(d, day, slots):
    """(setting id, credo id) the books suggest.

    Rule: the headings printed over the Masses of the Kyriale (Graduale Romanum 1961, as given by jgabc's
    ordinarydata.js; see KYRIALE): I Eastertide; II, III feasts of the I class; IV-VIII of the II class; IX, X of
    Our Lady; XI Sundays of the year; XII-XIV feasts of the III class; XV weekdays of Christmastide; XVI weekdays of
    the year; XVII Sundays of Advent and Lent; XVIII weekdays of Advent and Lent, vigils, Ember and Rogation days.
    Where a heading offers several, this picks one: II (first listed), VIII among IV-VIII because it is the one most
    choirs know, IX for greater and X for lesser feasts of Our Lady, XII (first listed). A setting without a Gloria is
    not suggested where the Mass has one. The headings are not binding: choirs may use any of them on any day.
    Credo: the Kyriale's headings give no Credo for particular days. It prints I first, so I is always suggested;
    that is our reading, and III and IV in particular are common on feasts.
    """
    title = day.get("title", "") + " / " + day.get("title_en", "")
    rank, s = day.get("rank", ""), season(d) if d else "year"
    cls = 1 if re.match(r"I\b", rank) else 2 if re.match(r"II\b", rank) else 3 if re.match(r"III\b", rank) else 4
    sunday = d is not None and d.weekday() == 6 and re.search(r"Dominica|Sunday", title)
    weekday = re.search(r"\bFeria\b|Quatt?uor Temporum|Sabbato |Vigili|Rogation|Ember|Cinerum", title) and not re.search(r"Resurrectionis|Pentecost(es|en)\b.*Octav", title)
    saint = re.search(r"\bS[Ss]?\.|\bSanct|\bBeat|Commun|\bSt\.? |\bSaint", day.get("title", ""))
    if re.search(r"Defunct|Requiem", title): k = "requiem"
    elif re.search(r"in C(?:œ|oe|e)na Domini", title, re.I): k = "02"      # I class, with Gloria, though its title says Feria
    elif re.search(r"Sabbato Sancto", title, re.I): k = "01"              # the vigil Mass is the first of Easter
    elif MARIAN.search(title) and not re.search(r"Vigili|Sponsi|Confessoris|Matris B", title): k = "09" if cls <= 2 else "10"
    elif s == "easter" and (sunday or weekday or not saint): k = "01"
    elif re.search(r"infra Octavam Nativ", title, re.I) and not sunday: k = "15"
    elif sunday and not (cls == 1 and s == "year"): k = "17" if s in ("advent", "lent") else "11"
    elif weekday: k = "18" if s in ("advent", "lent") or re.search(r"Vigili|Temporum|Ember|Rogation", title) else "15" if s == "christmas" else "16"
    else: k = {1: "02", 2: "08", 3: "12"}.get(cls, "15" if s == "christmas" else "01" if s == "easter" else "18" if s in ("advent", "lent") else "16")
    if "gloria" in slots and k in ("16", "17", "18"): k = {"christmas": "15", "easter": "01"}.get(s, "11" if sunday else "12")
    return k, "1"

# ---------------------------------------------------------------- putting it together
def add_kyriale(sc):
    settings = []
    for i, (name, use, *nums) in enumerate(KYRIALE):
        rom, sid, parts = ROMAN[i], f"{i + 1:02d}", {}
        for part, num in zip(("kyrie", "gloria", "sanctus", "agnus", "ite"), nums):
            if num: parts[part] = sc.add(f"{part[0]}{sid}", num, f"{'Ite missa est' if part == 'ite' else part.capitalize()} {rom}")
        # Under the 1960 rubrics the Ite is said at every Mass but a few; XVI-XVIII have none of their own, and XV's is lent.
        if i > 14: sc.fragments[parts["ite"]]["title"] = "Ite missa est (from Mass XV)"
        settings.append({"id": sid, "label": f"Mass {rom}" + (f", {name}" if name else ""), "for": use, "parts": parts})
    parts = {p: sc.add(f"{p[0]}req", n, f"{'Requiescant in pace' if p == 'ite' else {'agnus': 'Agnus Dei'}.get(p, p.capitalize()) + ' (Requiem)'}") for p, n in REQUIEM.items()}
    settings.append({"id": "requiem", "label": "Requiem", "for": "Masses for the dead", "parts": parts})
    credos = [{"id": c, "label": f"Credo {ROMAN[int(c) - 1]}", "fragment": sc.add("c" + c, n, f"Credo {ROMAN[int(c) - 1]}")} for c, n in CREDOS]
    for fid, (n, t) in ASPERGES.items(): sc.add(fid, n, t)
    sc.add("ioct", ITE_EASTER_OCTAVE, "Ite missa est (Easter octave)")
    sc.add("iben", BENEDICAMUS, "Benedicamus Domino")
    settings.insert(1, {**settings[0], "id": "01o", "label": settings[0]["label"] + " (Easter week)", "for": "the octave of Easter",
                        "parts": {**settings[0]["parts"], "ite": "ioct"}})
    # Holy Thursday: the third Agnus ends "miserere nobis" to the melody of the "dona nobis pacem" (jgabc: agnusReplace)
    t = sc.texts["a02"]
    new, k = re.subn(r"d[oó](\([^)]+\))na(\([^)]+\))\s+n[oó](\([^)]+\))bis(\([^)]+\))\s+p[aá](\([^)]+\))cem\.?(\([^)]+\))",
                     r"mi\1se\2ré\3re\4 no\5bis.\6", t, flags=re.I)
    assert k == 1
    sc.add("a02h", 555, "Agnus Dei II (Holy Thursday)"); sc.texts["a02h"] = new
    i = next(i for i, x in enumerate(settings) if x["id"] == "02")
    settings.insert(i + 1, {**settings[i], "id": "02h", "label": settings[i]["label"] + " (Holy Thursday)", "for": "Holy Thursday",
                            "parts": {**settings[i]["parts"], "agnus": "a02h", "ite": "iben"}})
    return settings, credos

def mass_entry(sc, d, day, epub, report):
    """One Mass's entry for `days`."""
    slots = read_slots(epub)
    names = {s for s, _ in slots}
    entry, props = {}, {}
    entry["setting"], entry["credo"] = suggest(d, day, names)
    for key, text in slots:
        slot = key.split("#")[0]
        # these sections go on with other prayers
        if slot == "offertory": text = re.split(r"Súscipe, sancte Pater", re.split(r"Orémus\.", text, maxsplit=1)[-1])[0]
        if slot == "ite": text = text.split("Pláceat")[0]
        words = "".join(letters(text))
        if slot in LABEL:
            fid, how = sc.proper(slot, text)
            if fid and (str(d)[5:], key) in FIXED:
                fid = "p" + FIXED[str(d)[5:], key]
                if fid not in sc.fragments: sc.add(fid, fid[1:], sc.fragments["p953"]["title"].split("...")[0])
            report.append((str(d), day.get("title", ""), key, how, fid, " ".join(text.split())[:160]))
            if fid: props[key] = fid
        elif slot == "asperges":
            for fid, first in (("asperges", "asperges"), ("vidi", "vidiaquam")):
                if words.startswith(first): entry["asperges"] = fid
        elif slot == "agnus" and words and entry["setting"] == "02" and "donanobispacem" not in words: entry["setting"] = "02h"
        elif slot == "ite" and entry["setting"] == "01" and "alleluiaalleluia" in words: entry["setting"] = "01o"
    if entry["credo"] and "credo" not in names: del entry["credo"]
    entry["propers"] = props
    return entry

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="out")
    ap.add_argument("--jgabc", default=HOME + "/jgabc")
    ap.add_argument("--cache", default=HOME + "/.cache/missal-chant")
    ap.add_argument("--from", dest="start", default="0000"); ap.add_argument("--to", default="9999")
    ap.add_argument("--report", help="write every proper slot with its result here (TSV)")
    ap.add_argument("--match-only", action="store_true", help="only print and report the matches")
    ap.add_argument("--workers", type=int, default=2)
    a = ap.parse_args()
    a.out += "/missal"
    sc = Scores(a.jgabc)
    settings, credos = add_kyriale(sc)
    days, report = {}, []
    mass = a.out + "/index/mass.json"
    if os.path.exists(mass):
        mass = json.load(open(mass))
        for date, day in sorted(mass["days"].items()):
            if not a.start <= date <= a.to: continue
            d = dt.date.fromisoformat(date)
            days[date] = {str(m["id"]): mass_entry(sc, d, day, f"{a.out}/{m['file']}", report) for m in day["masses"]}
        for m in mass.get("extras", []):
            e = mass_entry(sc, None, {"title": m["label"], "rank": ""}, f"{a.out}/{m['file']}", report)
            days.setdefault("extra", {})[str(m["id"])] = e   # the plugin looks extras up under this key
    else: print("no index/mass.json yet: building the Kyriale only", file=sys.stderr)

    if a.report:
        with open(a.report, "w") as fh: fh.writelines("\t".join(str(x) for x in r) + "\n" for r in report)
    if a.match_only: return summary(report)
    os.makedirs(a.cache, exist_ok=True)
    keys = {f: cache_key(t) for f, t in sc.texts.items()}
    todo = {}
    for f, k in keys.items():
        if not os.path.isdir(f"{a.cache}/{k}"): todo[k] = sc.texts[f]
    items = list(todo.items())
    batches = [items[i:i + 20] for i in range(0, len(items), 20)]
    errs = {}
    with cf.ThreadPoolExecutor(a.workers) as ex:
        for n, e in enumerate(ex.map(lambda b: engrave(b, a.cache), batches), 1):
            errs.update(e); print(f"engraved batch {n}/{len(batches)}", file=sys.stderr)

    root = a.out + "/chant"
    new = root + ".new"
    shutil.rmtree(new, ignore_errors=True)
    files = size = 0
    for f, k in keys.items():
        if k in errs: print(f"not engraved: {f} {sc.fragments[f]['source']}: {errs[k]}", file=sys.stderr); del sc.fragments[f]; continue
        shutil.copytree(f"{a.cache}/{k}", f"{new}/{f}")
        n = len(os.listdir(f"{new}/{f}"))
        sc.fragments[f]["images"] = [f"chant/{f}/{i}.png" for i in range(1, n + 1)]
        files += n; size += sum(os.path.getsize(f"{new}/{f}/{i}.png") for i in range(1, n + 1))
    for f, parts in sc.joined.items():
        if all(p in sc.fragments for p in parts):
            fr = [sc.fragments[p] for p in parts]
            sc.fragments[f] = {"title": " / ".join([fr[0]["title"]] + [x["title"].split(": ", 1)[1] if x["title"].split(":")[0] == fr[0]["title"].split(":")[0] else x["title"] for x in fr[1:]]),
                               "images": [i for x in fr for i in x["images"]], "source": "; ".join(x["source"] for x in fr)}
    prune(sc.fragments, settings, credos, days)
    shutil.rmtree(root, ignore_errors=True); os.rename(new, root)
    index = {"schema": 1, "fragments": sc.fragments, "settings": settings, "credos": credos, "days": days,
             "about": "Scores: GregoBase (gregobase.selapa.net), CC0, by way of github.com/bbloomf/jgabc (Unlicense); "
                      "from the Graduale Romanum and Liber Usualis, 1961. Settings are the Kyriale's suggestions."}
    os.makedirs(a.out + "/index", exist_ok=True)
    with open(a.out + "/index/chant.json.tmp", "w") as fh: json.dump(index, fh, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
    os.replace(a.out + "/index/chant.json.tmp", a.out + "/index/chant.json")

    print(f"{len(sc.fragments)} fragments, {files} images, {size / 1e6:.1f} MB")
    summary(report)

def summary(report):
    table = collections.defaultdict(collections.Counter)
    for _, _, key, how, fid, _ in report: table[key.split("#")[0]]["matched" if fid else how] += 1
    for slot, c in table.items(): print(f"{slot:10}", dict(c))

def prune(fragments, settings, credos, days):
    """Drop references to scores that could not be engraved."""
    for s in settings: s["parts"] = {p: f for p, f in s["parts"].items() if f in fragments}
    credos[:] = [c for c in credos if c["fragment"] in fragments]
    for e in [e for m in days.values() for e in m.values()]:
        e["propers"] = {p: f for p, f in e["propers"].items() if f in fragments}

if __name__ == "__main__": main()
