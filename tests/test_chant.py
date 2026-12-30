#!/usr/bin/env python3
"""python3 tests/test_chant.py   Chant matching, compose() under KOReader's own LuaJIT, and the built data if present."""
import datetime as dt, json, os, re, subprocess, sys, tempfile, unittest, zipfile
from xml.dom import minidom
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT + "/builder")
import build_chant as bc, common
from PIL import Image

KO = os.environ.get("KOREADER", os.path.expanduser("~/koreader/lib/koreader"))
JGABC = os.path.expanduser("~/jgabc")
OUT = os.environ.get("MISSAL_OUT", ROOT + "/out/missal")

RUN = r"""
package.path = arg[1] .. "/plugin/sursumcorda.koplugin/?.lua;" .. package.path
require("setupkoenv")
local json = require("rapidjson")
local a = json.load(arg[2])
local ok, err = require("chantmix").compose(a.base, a.out, a.choices, a.index, a.dir)
io.stdout:write("\nRESULT ", tostring(ok), " ", tostring(err), "\n")
"""

def compose(base, out, choices, index, dir):
    with tempfile.TemporaryDirectory() as d:
        with open(d + "/run.lua", "w") as f: f.write(RUN)
        with open(d + "/a.json", "w") as f: json.dump(dict(base=base, out=out, choices=choices, index=index, dir=dir), f)
        r = subprocess.run(["./luajit", d + "/run.lua", ROOT, d + "/a.json"], cwd=KO, capture_output=True, text=True)
        m = re.search(r"RESULT (\S+) (.*)", r.stdout)
        assert m, r.stdout + r.stderr
        return m.group(1) == "true", m.group(2)

BODY = "".join(common.section(t) + f"<!--chant:{s}-->\n" + common.pair(f"<p>{l}</p>", "<p>english</p>") for t, s, l in [
    ("Introit", "introit", "Ad te levávi"), ("Kyrie", "kyrie", "Kýrie eléison"), ("Gradual", "gradual", "one"), ("Gradual", "gradual", "two"), ("Credo", "credo", "Credo")])

class Compose(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory(); self.addCleanup(self.t.cleanup)
        d = self.d = self.t.name
        os.makedirs(d + "/chant/k"); os.makedirs(d + "/out")
        for i in (1, 2): Image.new("P", (990, 40)).save(f"{d}/chant/k/{i}.png")
        common.write_epub(d + "/base.epub", "T", BODY, "u")
        self.index = {"fragments": {"k": {"title": "Kyrie <VIII> & 100%1", "images": ["chant/k/1.png", "chant/k/2.png"]},
                                    "gone": {"title": "x", "images": ["chant/k/1.png", "chant/none.png"]}}}
    def go(self, choices, base=None, out=None):
        return compose(base or self.d + "/base.epub", out or self.d + "/out/m.epub", choices, self.index, self.d)
    def left(self): return os.listdir(self.d + "/out")

    def test_good(self):
        ok, err = self.go({"kyrie": "k", "gradual#2": "k", "introit": "gone", "credo": "unknown"})
        self.assertTrue(ok, err); self.assertEqual(self.left(), ["m.epub"])
        with zipfile.ZipFile(self.d + "/out/m.epub") as z, zipfile.ZipFile(self.d + "/base.epub") as b:
            self.assertIsNone(z.testzip())
            i = z.infolist()
            self.assertEqual((i[0].filename, i[0].compress_type), ("mimetype", 0))
            self.assertEqual([x.compress_type for x in i if x.filename.endswith(".png")], [0, 0])
            page = z.read("t.xhtml").decode()
            minidom.parseString(page); opf = minidom.parseString(z.read("content.opf"))
            hrefs = {e.getAttribute("href") for e in opf.getElementsByTagName("item")}
            srcs = re.findall(r'<img src="([^"]+)"', page)
            self.assertEqual(len(srcs), 4); self.assertLessEqual(set(srcs), hrefs); self.assertLessEqual(set(srcs), set(z.namelist()))
            self.assertIn("Kyrie &lt;VIII&gt; &amp; 100%1", page)
            for w in ("Ad te levávi", "Kýrie eléison", "one", "two", "english"): self.assertIn(w, page)
            for w in ("introit", "credo", "gradual"): self.assertIn(f"<!--chant:{w}-->", page)
            self.assertLess(page.index("<img"), page.index("Kýrie")); self.assertGreater(page.index("Kýrie"), page.index("Ad te"))
            self.assertEqual(z.read("toc.ncx"), b.read("toc.ncx"))
    def test_failures_leave_nothing(self):
        open(self.d + "/bad.epub", "w").write("not a zip")
        whole = open(self.d + "/base.epub", "rb").read(); open(self.d + "/cut.epub", "wb").write(whole[:len(whole) // 2])
        for kw in (dict(choices={}), dict(choices={"kyrie": "gone"}), dict(choices={"kyrie": "k"}, base=self.d + "/bad.epub"),
                   dict(choices={"kyrie": "k"}, base=self.d + "/cut.epub"), dict(choices={"kyrie": "k"}, base=self.d + "/no.epub")):
            ok, err = self.go(**kw)
            self.assertFalse(ok, kw); self.assertNotEqual(err, "nil"); self.assertEqual(self.left(), [], kw)
        ok, _ = self.go({"kyrie": "k"}, out=self.d + "/nodir/m.epub"); self.assertFalse(ok)
        open(self.d + "/chant/k/2.png", "w").write("x")
        ok, _ = self.go({"kyrie": "k"}); self.assertFalse(ok); self.assertEqual(self.left(), [])
    def test_failure_keeps_old_copy(self):
        self.assertTrue(self.go({"kyrie": "k"})[0])
        self.assertFalse(self.go({"kyrie": "gone"})[0]); self.assertEqual(self.left(), ["m.epub"])
    def test_disk_full(self):
        if not os.path.exists("/dev/full") or os.geteuid() != 0: self.skipTest("needs root")
        m = self.d + "/small"; os.mkdir(m)
        if subprocess.run(["mount", "-t", "tmpfs", "-o", "size=8k", "none", m], capture_output=True).returncode: self.skipTest("no mount")
        try:
            os.urandom(1)
            open(self.d + "/chant/k/1.png", "ab").write(os.urandom(60000))
            ok, err = self.go({"kyrie": "k"}, out=m + "/m.epub")
            self.assertFalse(ok); self.assertEqual(os.listdir(m), [])
        finally: subprocess.run(["umount", m])

@unittest.skipUnless(os.path.isdir(JGABC), "jgabc is not checked out")
class Matching(unittest.TestCase):
    @classmethod
    def setUpClass(cls): cls.sc = bc.Scores(JGABC)
    AD_TE = """Ad te levávi ánimam meam: Deus meus, in te confído, non erubéscam: neque irrídeant me inimíci mei: étenim univérsi,
      qui te exspéctant, non confundéntur. Vias tuas, Dómine, demónstra mihi: et sémitas tuas édoce me. Glória Patri, et Fílio."""
    def test_same_text(self): self.assertEqual(self.sc.match("introit", self.AD_TE)[0], "132")
    def test_slot_matters(self): self.assertIsNone(self.sc.match("communion", self.AD_TE)[0])
    def test_same_opening_other_text(self):
        self.assertIsNone(self.sc.match("introit", "Ad te levávi ánimam meam: Deus meus, in te confído, laudábo nomen tuum in sǽculum sǽculi.")[0])
    def test_other_verse(self):
        self.assertIsNone(self.sc.match("introit", self.AD_TE.replace("Vias tuas, Dómine, demónstra mihi: et sémitas tuas édoce me", "Beáti immaculáti in via, qui ámbulant in lege Dómini"))[0])
    def test_easter(self): self.assertEqual([str(bc.easter(y)) for y in (2026, 2027, 2028)], ["2026-04-05", "2027-03-28", "2028-04-16"])
    def test_season(self):
        for d, s in {"2027-11-27": "year", "2027-11-28": "advent", "2027-12-25": "christmas", "2027-02-10": "lent", "2027-02-09": "year",
                     "2027-05-22": "easter", "2027-05-23": "year"}.items(): self.assertEqual(bc.season(dt.date.fromisoformat(d)), s, d)
    def test_kyriale_names(self):
        for i, (_, _, *nums) in enumerate(bc.KYRIALE):
            for part, n in zip(("Kyrie", "Gloria", "Sanctus", "Agnus"), nums):
                if n:
                    h, _ = bc.gabc_split(open(f"{JGABC}/gabc/{n}.gabc").read())
                    self.assertTrue(re.match(rf"{part}\b.*\b{bc.ROMAN[i]}\b", h["name"]), (part, i + 1, h["name"]))
        for c, n in bc.CREDOS: self.assertEqual(bc.gabc_split(open(f"{JGABC}/gabc/{n}.gabc").read())[0]["name"], "Credo " + bc.ROMAN[int(c) - 1])

@unittest.skipUnless(os.path.exists(OUT + "/index/chant.json"), "chant not built")
class Built(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ix = json.load(open(OUT + "/index/chant.json")); cls.mass = json.load(open(OUT + "/index/mass.json"))
    def masses(self, d): return self.mass["extras"] if d == "extra" else self.mass["days"][d]["masses"]
    def test_references(self):
        fr = self.ix["fragments"]; used = set()
        for f in fr.values():
            self.assertTrue(f["images"] and f["title"] and f["source"].startswith("GregoBase "))
            for i in f["images"]:
                self.assertTrue(i.isascii()); used.add(i)
                with Image.open(f"{OUT}/{i}") as im: self.assertEqual((im.size[0], im.format), (990, "PNG")); self.assertLess(im.size[1], 420)
        self.assertEqual(used, {os.path.relpath(os.path.join(r, x), OUT) for r, _, fs in os.walk(OUT + "/chant") for x in fs})
        for s in self.ix["settings"]: self.assertLessEqual(set(s["parts"].values()), set(fr))
        for c in self.ix["credos"]: self.assertIn(c["fragment"], fr)
        ids = {s["id"] for s in self.ix["settings"]}
        for d, ms in self.ix["days"].items():
            self.assertEqual(set(ms), {str(m["id"]) for m in self.masses(d)})
            for e in ms.values(): self.assertIn(e["setting"], ids); self.assertLessEqual(set(e["propers"].values()), set(fr))
    def test_every_chant_has_the_page_words(self):
        """Independent of the matcher: the page's words are looked up in the score's, word by word."""
        seen = 0
        for d, ms in self.ix["days"].items():
            for m in self.masses(d):
                slots = dict(bc.read_slots(f"{OUT}/{m['file']}"))
                for slot, fid in ms[str(m["id"])]["propers"].items():
                    self.assertIn(slot, slots); seen += 1
                    if not fid.startswith("p"): continue
                    n = fid[1:].split("_")
                    sung = "".join("".join(bc.gabc_words(bc.gabc_split(open(f"{JGABC}/gabc/{x}.gabc").read())[1], slot.split("#")[0])) for x in n)
                    page = slots[slot].split("Glória Patri")[0]
                    if slot == "offertory": page = page.split("Orémus.")[-1].split("Súscipe, sancte Pater")[0]
                    words = [w.replace("coel", "cael") for w in bc.letters(page) if len(w) > 3 and w != "alleluia"]
                    miss = [w for w in words if w not in sung.replace("coel", "cael")]
                    self.assertLessEqual(len(miss), max(5, 0.15 * len(words)), (d, slot, fid, miss))
        self.assertGreater(seen, 1000)
    def test_agrees_with_the_books_day_table(self):
        """jgabc's table of the 1961/62 books names the scores per Mass; our text matches must form one of its Masses."""
        rows = set()
        with open(JGABC + "/propersdata.js") as f: s = f.read()
        for block in re.split(r'\n    "', s[s.index("var proprium"):]): rows.add(frozenset(re.findall(r'"(\w\w)ID": (\d+)', block)))
        bad = []
        for d, ms in self.ix["days"].items():
            for i, e in ms.items():
                mine = {(k, e["propers"][x][1:]) for k, x in (("in", "introit"), ("of", "offertory"), ("co", "communion")) if x in e["propers"]}
                if mine and not any(mine <= r for r in rows): bad.append((d, i))
        self.assertLessEqual(len(bad), 3, bad)      # the chrism Mass is not in the table
    def test_no_leftover_marker_text(self):
        d = min(self.ix["days"]); e = next(iter(self.ix["days"][d].values()))
        s = next(s for s in self.ix["settings"] if s["id"] == e["setting"])
        base = f"{OUT}/{self.mass['days'][d]['masses'][0]['file']}"
        with tempfile.TemporaryDirectory() as t:
            ok, err = compose(base, t + "/m.epub", {**s["parts"], **e["propers"]}, self.ix, OUT)
            self.assertTrue(ok, err)
            with zipfile.ZipFile(t + "/m.epub") as z, zipfile.ZipFile(base) as b:
                strip = lambda p: re.sub(r"\s+", " ", re.sub(r"<!--.*?-->|<[^>]+>|<style.*?</style>", " ", re.sub(r'<p class="chantname">.*?</p>|<style.*?</style>', "", p, flags=re.S), flags=re.S))
                self.assertEqual(strip(z.read("t.xhtml").decode()), strip(b.read("t.xhtml").decode()))

if __name__ == "__main__": unittest.main(warnings="ignore")
