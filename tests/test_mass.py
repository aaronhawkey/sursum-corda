#!/usr/bin/env python3
"""python3 tests/test_mass.py   Checks the Latin Mass files in out/ against pages fetched afresh from Divinum Officium.
MISSAL_FULL=1 compares every day instead of a sample (about 3 minutes). MISSAL_OUT, DO_PATH override the paths."""
import datetime as dt, glob, html, json, os, re, subprocess, sys, tempfile, unicodedata, unittest, zipfile
from concurrent.futures import ProcessPoolExecutor
from xml.dom import minidom
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT + "/builder")
import build_mass as bm
import warnings; warnings.simplefilter("ignore", ResourceWarning)
OUT = os.environ.get("MISSAL_OUT", ROOT + "/out/missal")
DO = os.environ.get("DO_PATH", os.path.expanduser("~/divinum-officium"))
V = "Rubrics 1960 - 1960"
SPECIAL = """2026-12-24 2026-12-25 2026-12-27 2027-01-01 2027-01-06 2027-01-11 2027-01-26 2027-02-02 2027-02-10 2027-02-14 2027-02-17
2027-02-20 2027-02-24 2027-03-14 2027-03-21 2027-03-22 2027-03-23 2027-03-24 2027-03-25 2027-03-26 2027-03-27 2027-03-28 2027-03-31 2027-04-03
2027-05-03 2027-05-06 2027-05-15 2027-05-16 2027-05-22 2027-05-27 2027-05-31 2027-06-04 2027-08-09 2027-08-15 2027-09-15 2027-09-22
2027-09-25 2027-10-24 2027-10-31 2027-11-02 2027-12-08 2027-12-12 2027-12-15 2027-12-18 2027-12-25""".split()

# ---- words, extracted without using the builder's parser
def words(s):
    s = unicodedata.normalize("NFKD", html.unescape(s).replace("æ", "ae").replace("Æ", "ae").replace("œ", "oe").replace("Œ", "oe").replace("ǽ", "ae"))
    return re.findall(r"[a-z]+", re.sub(r"[\u0300-\u036f]", "", s).lower().replace("j", "i"))

def columns(page):
    """[(spoken, everything)] for Latin and English, from the raw HTML of the source."""
    page = page[page.index("<TABLE"):page.index("</TABLE>")]
    out = []
    for col in (0, 1):
        spoken, every = [], []
        for row in re.split(r"<TR>", page)[1:]:
            cell = re.split(r"<TD\b[^>]*>", row)[1:][col]
            cell = re.sub(r"<DIV ALIGN='right'>.*?</DIV>", " ", cell, flags=re.S)
            cell = re.sub(r"<A HREF.*?</A>", " ", cell, flags=re.S | re.I)
            cell = re.sub(r"<FONT SIZE='\+[12]' COLOR=\"red\"><B><I>(\w)</I></B></FONT>", r"\1", cell)
            cell = re.sub(r"<FONT SIZE='\+1' COLOR=\"red\"><B><I><FONT COLOR=\"red\"><I>N\.</I></FONT></I></B></FONT>", " ", cell)
            cell = re.sub(r"<FONT SIZE='\+[12]' COLOR=\"red\"><B><I>N\.</I></B></FONT>", "N.", cell)
            every += words(re.sub(r"<[^>]+>", lambda m: " " if m[0].lower().startswith("<br") else "", cell))
            cell = re.sub(r"<FONT SIZE='\+[12]' COLOR=\"red\">(?:(?!<FONT).)*?</FONT>", " ", cell, flags=re.S)
            for _ in range(3): cell = re.sub(r"<FONT (?:SIZE='1' )?COLOR=\"red\">(?:(?!<FONT).)*?</FONT>", " ", cell, flags=re.S)
            spoken += words(re.sub(r"<[^>]+>", lambda m: " " if m[0].lower().startswith("<br") else "", cell))
        out.append((spoken, every))
    return out

def xhtml(path):
    with zipfile.ZipFile(path) as z: return z.read("t.xhtml").decode()

def printed(path):
    """((spoken Latin, all Latin), (spoken English, all English)) words of one of our files, in page order."""
    s = xhtml(path); s = s[s.index("<body"):]
    res = []
    for lang in ("la", "en"):
        def text(drop):
            t = s
            t = re.sub(r'<div class="%s"[^>]*>.*?</div>' % ("en" if lang == "la" else "la"), " ", t, flags=re.S)
            t = re.sub(r'<p lang="%s">.*?</p>' % ("en" if lang == "la" else "la"), " ", t, flags=re.S)
            if drop: t = re.sub(r"<h[1-6][^>]*>.*?</h[1-6]>", " ", t, flags=re.S)
            t = re.sub(r'<!--.*?-->|<p class="(note|subtitle)"[^>]*>.*?</p>', " ", t, flags=re.S)
            if drop: t = re.sub(r'<p class="(rub|cite)"[^>]*>.*?</p>', " ", t, flags=re.S)
            t = re.sub(r'<span class="r">[^(<]*</span>', " ", t)
            t = re.sub(r'<span class="r">\([^<]*</span>', " ", t) if drop else t
            return words(re.sub(r"<(?!/?(p|br|div)\b)[^>]+>", "", re.sub(r"<(p|/p|br|div|/div)\b[^>]*>", " ", t)))
        res.append((text(True), text(False)))
    return res

# Text of the source left out on purpose, by date: repeated or misplaced words in the English column.
KNOWN = {"2027-03-27": ["withdrawing it yet again he again lowers it to the bottom of the vessel repeating in yet a higher tone",
                        "genuflects toward the paschal candle singing in response"],
         "2027-02-24": ["per dominum"]}
EDITORIAL = ["rubrica"]        # '(rubrica 1960)', a note of the source's editors inside the Canon
# Latin rubrics that the source prints partly in plain type. Rubrics are printed in English.
RUBRICS = ["deinde disiunctis manibus dicit"]
EASTER_EXTRA = "alleluia alleluia"

def compare(src, out, sources, elsewhere, known):
    """Every spoken word of src must be in out in the same order. Words out has besides must be a passage of one of sources."""
    bad, i, j, K = [], 0, 0, 6
    joined = [" " + " ".join(x) + " " for x in sources]
    def grams(x):
        d = {}
        for k in range(len(x)): d.setdefault(tuple(x[k:k + K]), []).append(k)
        return d
    go, gs = grams(out), grams(src)
    while i < len(src) or j < len(out):
        if i < len(src) and j < len(out) and src[i] == out[j]: i += 1; j += 1; continue
        k = next((k for k in go.get(tuple(src[i:i + K]), []) if k >= j), None) if i < len(src) else len(out)
        if k is not None:           # an insertion
            extra = out[j:k]; j = k
            while extra:
                n = next((n for n in range(len(extra), 0, -1) if any(" " + " ".join(extra[:n]) + " " in x for x in joined)), 0)
                if not n: bad.append("added: " + " ".join(extra[:14])); break
                extra = extra[n:]
            continue
        m = next((m for m in range(1, len(src) - i + 1) if i + m == len(src) or any(k >= j for k in go.get(tuple(src[i + m:i + m + K]), []))))
        lost = " ".join(src[i:i + m]); i += m
        if lost in known: continue
        left = lost.split()         # printed after all, as a rubric, a heading, or Latin that the source repeats untranslated
        while left:
            n = next((n for n in range(len(left), 1, -1) if " " + " ".join(left[:n]) + " " in elsewhere), 0)
            if not n: break
            left = left[n:]
        if not left: continue
        bad.append("lost: " + lost[:120])
    return bad

def people():
    page, _ = bm.run_do(DO, "mpopup.pl", popup="Communio", rubrics=1, lang1="Latin", lang2="English", version=V)
    return columns(page)

def check_day(a):
    date, number, path, votive, pop = a
    d = dt.date.fromisoformat(date)
    S = columns(bm.run_mass(DO, d, V, 1, number, votive)[0]); L = columns(bm.run_mass(DO, d, V, 0, number, votive)[0])
    P = printed(path); bad = []
    for col in (0, 1):
        spoken, every = P[col]
        allout = " " + " ".join(every) + " " + (" ".join(P[0][1]) + " " if col else "")      # rubric lines; English cells still in Latin
        known = KNOWN.get(date, []) + RUBRICS + EDITORIAL + ([EASTER_EXTRA] if col and "2027-03-28" <= date <= "2027-04-03" else [])
        bad += [f"{date}/{number} {'EN' if col else 'LA'} {x}" for x in compare(S[col][0], spoken, [S[col][1], L[col][1], pop[col][1]], allout, known)]
    return bad

class Text(unittest.TestCase):
    @classmethod
    def setUpClass(cls): cls.index = json.load(open(OUT + "/index/mass.json", encoding="utf-8"))
    def test_words(self):
        days = self.index["days"]
        full = os.environ.get("MISSAL_FULL")
        pick = [d for k, d in enumerate(sorted(days)) if full or k % 9 == 0 or d in SPECIAL]
        pop = people()
        jobs = [(d, int(m["id"]), os.path.join(OUT, m["file"]), "Hodie", pop) for d in pick for m in days[d]["masses"]]
        code = {e[0]: e[2] for e in bm.EXTRAS}
        jobs += [(str(bm.EXTRA_DAY), 1, os.path.join(OUT, e["file"]), code[e["id"]], pop) for e in self.index["extras"]]
        with ProcessPoolExecutor(2) as ex: bad = [x for r in ex.map(check_day, jobs, chunksize=4) for x in r]
        print(f"\ncompared {len(jobs)} Masses with the source, {len(bad)} differences", file=sys.stderr)
        self.assertEqual(bad, [])
    def test_detector(self):
        a = "in illo tempore dixit iesus discipulis suis parabolam hanc simile est regnum caelorum homini".split()
        self.assertEqual(compare(a, a, [a], " ", []), [])
        self.assertTrue(compare(a, a[:5] + a[7:], [a], " ", []))
        self.assertTrue(compare(a, a[:5] + ["aliud"] + a[5:], [a], " ", []))
        self.assertTrue(compare(a, a[7:] + a[:7], [a], " ", []))

class Index(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.index = json.load(open(OUT + "/index/mass.json", encoding="utf-8")); cls.days = cls.index["days"]
        cls.files = [m["file"] for d in cls.days.values() for m in d["masses"]] + [e["file"] for e in cls.index["extras"]]
    def test_schema(self):
        a, b = dt.date.fromisoformat(self.index["from"]), dt.date.fromisoformat(self.index["to"])
        self.assertEqual(sorted(self.days), [str(a + dt.timedelta(i)) for i in range((b - a).days + 1)])
        self.assertNotIn("null", json.dumps(self.index)); self.assertEqual(self.index["schema"], 1)
        for d, x in self.days.items():
            self.assertTrue(x["title"], d); self.assertIn(x["color"], ("green", "white", "red", "violet", "black", "rose"), d)
            self.assertNotRegex(json.dumps(x, ensure_ascii=False), r";|<|&\w+;", d)
        self.assertEqual(sorted(self.files), sorted(os.path.relpath(f, OUT) for f in glob.glob(OUT + "/mass/**/*.epub", recursive=True)))
        self.assertTrue(all(f.isascii() for f in self.files)); self.assertEqual(len(set(self.files)), len(self.files))
    def test_several_masses(self):
        n = {d: len(x["masses"]) for d, x in self.days.items() if len(x["masses"]) > 1}
        for d in ("2026-12-25", "2027-11-02", "2027-12-25"): self.assertEqual(n[d], 3)
        self.assertEqual(self.days["2027-03-25"]["masses"][0]["label"], "Evening Mass of the Lord's Supper")
    def test_colours(self):
        for d, c in {"2027-02-10": "violet", "2027-03-07": "rose", "2027-12-12": "rose", "2027-11-02": "black", "2027-03-28": "white", "2027-07-11": "green",
                     "2027-05-16": "red", "2027-06-29": "red", "2027-02-14": "violet"}.items(): self.assertEqual(self.days[d]["color"], c, d)
    def test_titles_by_rule(self):
        for la, en in {"Dominica XV Post Pentecosten": "Fifteenth Sunday after Pentecost", "Dominica I in Quadragesima": "First Sunday of Lent",
                       "Feria Quinta infra Hebdomadam VII post Octavam Pentecostes": "Thursday in the Seventh Week after Pentecost",
                       "Dominica II Adventus": "Second Sunday of Advent", "S. Laurentii Martyris": None, "Dominica Resurrectionis": None}.items():
            self.assertEqual(bm.english_by_rule(la), en, la)

class Files(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.index = json.load(open(OUT + "/index/mass.json", encoding="utf-8"))
        cls.pages = {(d, m["id"]): xhtml(os.path.join(OUT, m["file"])) for d, x in cls.index["days"].items() for m in x["masses"]}
        cls.extra = {e["id"]: xhtml(os.path.join(OUT, e["file"])) for e in cls.index["extras"]}
    def slots(self, k): return re.findall(r"<!--chant:(\w+)-->", self.pages[k])
    def test_markup(self):
        for k, s in {**self.pages, **self.extra}.items():
            minidom.parseString(s.encode())
            self.assertEqual(s, unicodedata.normalize("NFC", s), k)
            self.assertNotRegex(s[s.index("<body"):], r"(?i)<a\b|<font|<img|>\s*(top|next)\s*<|&amp;nbsp|\bundefined\b|[\x01-\x08]", k)
            for a, b in re.findall(r'<div class="pair"><div class="la" lang="la">(.*?)</div><div class="en" lang="en">(.*?)</div></div>', s, re.S):
                self.assertTrue(words(re.sub("<[^>]+>", " ", a)) and words(re.sub("<[^>]+>", " ", b)), k)
                self.assertNotIn("<!--", a + b)
            self.assertFalse(re.search(r"<!--chant", s) and re.search(r"(?m)^[^\n]+<!--chant|<!--chant:\w+-->[^\n]", s), k)
    def test_markers_follow_heading(self):
        for k, s in self.pages.items():
            for m in re.finditer(r"<!--chant:\w+-->", s): self.assertRegex(s[:m.start()].rstrip().rsplit("\n", 1)[-1], r"^<h[23]", (k, m[0]))
    def test_slots(self):
        base = ["introit", "kyrie", "offertory", "sanctus", "agnus", "communion", "ite"]
        for (d, n), s in self.pages.items():
            t = self.slots((d, n))
            if d == "2027-03-26": self.assertEqual(t, []); continue
            if d == "2027-03-27": continue
            for b in base: self.assertEqual(t.count(b), 1, (d, n, b))
            self.assertTrue({"gradual", "alleluia", "tract"} & set(t), (d, n))
            for slot, word in (("gloria", "Glória in excélsis Deo"), ("credo", "Credo in unum Deum")):
                self.assertEqual(slot in t, word in s, (d, n, slot))
            wd = dt.date.fromisoformat(d).weekday()
            self.assertEqual("asperges" in t, wd == 6 and d not in ("2027-03-21",), (d, n))
        self.assertIn("sequence", self.slots(("2027-05-16", "1"))); self.assertIn("tract", self.slots(("2027-02-14", "1")))
        self.assertNotIn("alleluia", self.slots(("2027-02-14", "1"))); self.assertNotIn("credo", self.slots(("2027-11-02", "1")))
    def test_no_stray_tract_label(self):
        for k, s in self.pages.items(): self.assertNotRegex(s, r'<p class="rub"[^>]*>Tract(us)?\.?</p>', k)
    def test_order(self):
        order = "introit kyrie gloria credo offertory sanctus agnus communion ite".split()
        for k in self.pages:
            t = [x for x in self.slots(k) if x in order]; self.assertEqual(t, sorted(t, key=order.index), k)
    def test_requiem(self):
        for s in [self.extra["requiem"]] + [self.pages["2027-11-02", str(n)] for n in (1, 2, 3)]:
            self.assertIn("dona eis réquiem", s); self.assertIn("Requiéscant in pace", s); self.assertNotIn("Ite, Missa est", s)
            self.assertNotIn("Glória Patri", s)
    def test_name_placeholders(self):
        for k, s in self.pages.items(): self.assertNotRegex(s, r"nomen Episcopi|\bLeone\b|\bLeo\b our Pope", k)
    def test_deterministic(self):
        with tempfile.TemporaryDirectory() as t:
            subprocess.run([sys.executable, ROOT + "/builder/build_mass.py", "--from", "2027-02-24", "--to", "2027-02-24", "--no-extras", "--out", t, "--do", DO], check=True, stdout=subprocess.DEVNULL)
            f = "/mass/2027-02/2027-02-24-1.epub"
            self.assertEqual(open(t + "/missal" + f, "rb").read(), open(OUT + f, "rb").read())

if __name__ == "__main__": unittest.main(warnings="ignore")
