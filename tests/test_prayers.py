import hashlib, json, os, re, subprocess, sys, tempfile, unittest, zipfile
import xml.etree.ElementTree as ET
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "builder"))
from prayer_format import fold, parse
X = "{http://www.w3.org/1999/xhtml}"

def build(d): subprocess.run([sys.executable, os.path.join(ROOT, "builder", "build_prayers.py"), "--out", d], check=True, stdout=subprocess.DEVNULL)
def digest(p):
    with open(p, "rb") as h: return hashlib.sha256(h.read()).hexdigest()
def load(p):
    with open(p, encoding="utf-8") as h: return json.load(h)
def tree(d):
    r = {}
    for b, _, fs in os.walk(d):
        for f in fs: p = os.path.join(b, f); r[os.path.relpath(p, d)] = digest(p)
    return r

class Prayers(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.t = tempfile.TemporaryDirectory(); cls.d = cls.t.name; build(cls.d)
        cls.p = load(cls.d + "/index/prayers.json"); cls.v = load(cls.d + "/index/devotionals.json")
        cls.by = {x["id"]: x for x in cls.p["prayers"]}
    @classmethod
    def tearDownClass(cls): cls.t.cleanup()
    def entries(self):
        for dv in self.v["devotionals"]: yield from (dv["entries"] if dv["mode"] == "cycle" else dv["entries"].values())
    def test_index_and_files(self):
        self.assertEqual(len(self.by), len(self.p["prayers"]))
        cats = {c["id"] for c in self.p["categories"]}; files = [x["file"] for x in self.p["prayers"]] + [e["file"] for e in self.entries()]
        self.assertEqual({x["category"] for x in self.p["prayers"]}, cats)
        self.assertEqual(len(files), len(set(files)))
        self.assertEqual(set(files) | {"index/prayers.json", "index/devotionals.json"}, set(tree(self.d)))
        for f in files: self.assertTrue(f.isascii())
        self.assertNotIn("null", re.findall(r":(null)", json.dumps(self.p) + json.dumps(self.v)))
    def test_daily(self):
        d = self.p["daily"]
        for v in d.values():
            for l in (v.values() if isinstance(v, dict) else [v]):
                for i in l: self.assertIn(i, self.by)
        want = dict(sunday="glorious", monday="joyful", tuesday="sorrowful", wednesday="glorious", thursday="joyful", friday="sorrowful", saturday="glorious")
        for k, s in want.items(): self.assertEqual(d["weekday"][k][0], "rosary-" + s)
    def test_text(self):
        for x in self.p["prayers"]:
            self.assertEqual(x["text"], fold(x["text"])); self.assertRegex(x["text"], r"^[a-z0-9 ]+$")
            for t in (x["title"], x.get("title_la", "")): self.assertIn(fold(t), x["text"])
        for q, i in [("Hail Holy Queen", "salve-regina"), ("St. Michael", "st-michael"), ("Remember, O most gracious", "memorare"), ("Bless us O Lord", "grace-before-meals"), ("Miserere", "psalm-50"), ("Tantum ergo", "pange-lingua"), ("Psalm 23", "psalm-22"), ("Way of the Cross", "stations-of-the-cross"), ("Cælórum", "ave-regina-caelorum")]:
            self.assertIn(fold(q), self.by[i]["text"])
    def test_epubs(self):
        for f in [x["file"] for x in self.p["prayers"]] + [e["file"] for e in self.entries()]:
            z = zipfile.ZipFile(os.path.join(self.d, f)); s = z.read("t.xhtml").decode(); r = ET.fromstring(s)
            for div in r.iter(X + "div"):
                if div.get("class") == "pair":
                    self.assertEqual([c.get("class") for c in div], ["la", "en"], f)
                    for half in div: self.assertTrue("".join(half.itertext()).strip(), f)
            for p in r.iter(X + "p"): self.assertTrue("".join(p.itertext()).strip(), f)
            body = "".join(r.find(X + "body").itertext())
            self.assertIsNone(re.search(r"\b(THE|HOW|HAIL|MARY|GOD|LORD)\b", body), f)
            self.assertIsNone(re.search(r"(?m)^.{0,90}etc\., etc\.$", body), f)
            for bad in ("Gutenberg", "(located", "_", "LA:", "EN:", "[Illustration", "\ufffd"): self.assertFalse(bad in body, (bad, f))
    def test_rosary(self):
        for s in ("joyful", "sorrowful", "glorious", "luminous"):
            t = zipfile.ZipFile(f"{self.d}/prayers/rosary-{s}.epub").read("t.xhtml").decode()
            self.assertEqual(t.count("Ave María, grátia"), 53); self.assertEqual(t.count("Pater noster"), 6)
            self.assertEqual(len(re.findall("(?:First|Second|Third|Fourth|Fifth) Mystery:", t)), 5)
    def test_devotionals(self):
        d = {x["id"]: x for x in self.v["devotionals"]}
        self.assertEqual(len(d["imitation"]["entries"]), 114); self.assertEqual(len(d["counsels"]["entries"]), 366)
        self.assertEqual({k for k in d["counsels"]["entries"]} - {k for k in d["monthly"]["entries"]}, {f"12-{x}" for x in range(25, 32)})
    def test_deterministic(self):
        with tempfile.TemporaryDirectory() as e: build(e); self.assertEqual(tree(e), tree(self.d))
    def test_format_errors(self):
        for bad in ("id: a\ntitle: b\n\nLA: x", "id: a\nbad\n\nx", "id: a\ntitle: b\n\nEN: x"):
            with self.assertRaises(ValueError): parse(bad)

if __name__ == "__main__": unittest.main()
