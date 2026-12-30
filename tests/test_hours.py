#!/usr/bin/env python3
"""Checks out/missal/hours against Divinum Officium's own output.

  python3 tests/test_hours.py [--all | --sample N] [--out DIR] [--do PATH]

The word test reads the source HTML with its own small parser (not the builder's) and requires the
words of each language, in order, to equal the words in the book. Only these are left out of the
comparison: title lines (checked separately), "{...}" source notes, "Hymnus{omittitur}" lines, [n] counters,
and the psalm number in "92:1".
"""
import argparse, datetime, html, json, os, random, re, subprocess, sys, unittest, xml.dom.minidom, zipfile
from concurrent.futures import ThreadPoolExecutor
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "out", "missal")
DO = os.path.expanduser("~/divinum-officium")
NAMES = dict(matins="Matutinum", lauds="Laudes", prime="Prima", terce="Tertia", sext="Sexta", none="Nona",
             vespers="Vesperae", compline="Completorium")
FIXED = ["2026-12-24", "2026-12-25", "2026-12-26", "2026-12-27", "2027-01-01", "2027-01-05", "2027-01-06", "2027-02-10",
         "2027-03-21", "2027-03-25", "2027-03-26", "2027-03-27", "2027-03-28", "2027-03-29", "2027-03-30", "2027-04-04",
         "2027-05-06", "2027-05-16", "2027-05-19", "2027-05-21", "2027-05-22", "2027-05-27", "2027-06-04", "2027-08-15",
         "2027-09-15", "2027-09-17", "2027-09-18", "2027-11-01", "2027-11-02", "2027-12-15", "2027-12-17"]
SAMPLE = 25


def words(s):
    return re.findall(r"[^\W_]+|[℣℟✠*‡†+]", html.unescape(s))


def source(date, hid):
    d = datetime.date.fromisoformat(date)
    q = f"version=Rubrics 1960 - 1960&command=pray{NAMES[hid]}&date={d:%m-%d-%Y}&lang1=Latin&lang2=English&content=1"
    return subprocess.run(["perl", "officium.pl", q], cwd=DO + "/web/cgi-bin/horas", capture_output=True, check=True).stdout.decode()


def source_columns(raw):
    """(latin words, english words, titles) from the program's HTML"""
    raw = raw[raw.index("<TABLE"):].replace("s/$/~/", "")
    cols, titles = ([], []), []
    for i, cell in enumerate(re.split(r"<TD[^>]*>", raw)[1:]):
        cell = cell.split("</TD>")[0]
        cell = re.sub(r"<DIV.*?</DIV>", "", cell, flags=re.S)
        canticle = re.search(r"<B><I>(Canticum|Canticle): ", cell)   # its inner title stays in the text
        for line in cell.split("<br/>"):
            line = line.strip()
            m = re.match(r"<FONT SIZE='\+1' COLOR=\"red\"><B><I>([^<]{3,})<", line)
            red = re.match(r"<FONT COLOR=\"red\"><I>([^<]*)</I></FONT>(<FONT SIZE='-1' > \[\d+\]</FONT>)?$", line)
            t = m or (red if red and TITLE.match(red[1]) and not (canticle and red[1].startswith("Cantic")) else None)
            if t:
                if i % 2 == 0:
                    titles.append(html.unescape(t[1]).strip())
                continue
            if re.search(r"\{(omittitur|omit)\}", line):
                continue
            line = re.sub(r"^(<FONT SIZE='1' COLOR=\"red\">)\d+:", r"\1", line)
            line = re.sub(r"<FONT SIZE='-1' > \[\d+\]</FONT>", "", line)
            cols[i % 2].extend(words(re.sub(r"<[^>]*>", "", line)))
    return cols[0], cols[1], titles


# lines that are headings or repeat the heading in the book
TITLE = re.compile(r"(Psalmu?s? \d|Hymnu?s?$|Te Deum$|Nocturn(us)? I|Conclusio specialis|Commemorati(o|on of) |"
                   r"Cantic(um|le) |Symbolum )")


def book(date, hid):
    with zipfile.ZipFile(f"{OUT}/hours/{date[:7]}/{date}-{hid}.epub") as z:
        return z.read("t.xhtml").decode(), z.read("toc.ncx").decode(), z


def book_columns(x):
    dom = xml.dom.minidom.parseString(re.sub(r"<!DOCTYPE[^>]*>", "", x))
    la, en, heads, stray = [], [], [], []
    def text(n):
        if n.nodeType == n.TEXT_NODE:
            return n.data
        return "\n" if n.nodeName == "br" else "".join(map(text, n.childNodes)) + ("\n" if n.nodeName == "p" else "")
    body = dom.getElementsByTagName("body")[0]
    for n in body.childNodes:
        if n.nodeType == n.TEXT_NODE:
            if n.data.strip(): stray.append(n.data)
            continue
        c, l = n.getAttribute("class"), n.getAttribute("lang")
        if n.nodeName == "h2": heads.append(text(n))
        elif c == "pair":
            a, b = n.childNodes
            la.extend(words(text(a))); en.extend(words(text(b)))
        elif l:                                    # one language only; "la" stands in both source columns
            la.extend(words(text(n)))
            en.extend(words(text(n)))
        elif c not in ("title", "subtitle", "note"): stray.append(text(n))
    return la, en, heads, stray


def compare(key):
    date, hid = key
    sl, se, titles = source_columns(source(date, hid))
    bl, be, heads, stray = book_columns(book(date, hid)[0])
    err = []
    for lang, s, b in (("la", sl, bl), ("en", se, be)):
        if s != b:
            i = next((i for i, (p, q) in enumerate(zip(s, b)) if p != q), min(len(s), len(b)))
            err.append(f"{date} {hid} {lang}: source {s[max(0, i-4):i+6]} book {b[max(0, i-4):i+6]}")
    if stray:
        err.append(f"{date} {hid}: stray {stray[:2]}")
    want = [re.sub(r"Psalmus ", "Psalm ", t) for t in titles if t.startswith("Psalmus ")]
    have = [h.split(" · ")[0] for h in heads if re.match(r"Psalm \d", h)]
    if want != have:
        err.append(f"{date} {hid}: psalm headings {have} != {want}")
    want = [t for t in titles if t not in ("Psalmi", "Psalmi cum lectionibus")]
    if len(want) + (len(titles) - len(want) if not any(TITLE.match(t) for t in titles) else 0) != len(heads):
        err.append(f"{date} {hid}: headings {heads} for {titles}")
    return err, len(sl) + len(se)


class Hours(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(OUT + "/index/hours.json", encoding="utf-8") as f:
            cls.ix = json.load(f)

    def test_index(self):
        ix = self.ix
        a, b = (datetime.date.fromisoformat(ix[k]) for k in ("from", "to"))
        self.assertEqual(list(ix["days"]), [(a + datetime.timedelta(n)).isoformat() for n in range((b - a).days + 1)])
        self.assertEqual([h["id"] for h in ix["hours"]], list(NAMES))
        self.assertEqual([h["start"] for h in ix["hours"]], sorted(h["start"] for h in ix["hours"]))
        for d, v in ix["days"].items():
            self.assertTrue(v["title"], d)
            self.assertNotEqual(v.get("title_en", "?"), "", d)
            self.assertNotRegex(v.get("title_en", ""), r"^(Feria|Dominica|Sabbato|Die) ", d)
            self.assertEqual(list(v["files"]), list(NAMES), d)
            for p in v["files"].values():
                self.assertTrue(p.isascii() and os.path.getsize(os.path.join(OUT, p)) > 2000, p)
        self.assertEqual(ix["days"]["2026-12-25"]["title_en"], "Nativity of Our Lord Jesus Christ")

    def test_books_well_formed_and_clean(self):
        for d, v in self.ix["days"].items():
            for h, p in v["files"].items():
                x, ncx, z = book(d, h)
                self.assertEqual(z.infolist()[0].filename, "mimetype")
                xml.dom.minidom.parseString(ncx)
                b = x.split("<body", 1)[1]
                for bad in ("<FONT", "<a ", "<A ", "onclick", "href", "omittitur}", "{", "}", "Top<", ">Next", "&amp;lt", "_", "$"):
                    self.assertNotIn(bad, b, p)
                self.assertNotRegex(b, r"<(p|div)[^>]*>\s*</\1>", p)
                self.assertGreaterEqual(b.count('class="sec"'), 3, p)

    def test_words(self):
        days = list(self.ix["days"])
        pick = [d for d in FIXED if d in self.ix["days"]]
        rest = sorted(set(days) - set(pick))
        pick += rest if SAMPLE is None else random.Random(1960).sample(rest, min(SAMPLE, len(rest)))
        keys = [(d, h) for d in pick for h in NAMES]
        with ThreadPoolExecutor(2) as ex:
            res = list(ex.map(compare, keys))
        errs = [e for r, _ in res for e in r]
        print(f"\nword test: {len(keys)} hours, {sum(n for _, n in res)} words compared", file=sys.stderr)
        self.assertFalse(errs, f"{len(errs)} problems:\n" + "\n".join(errs[:40]))

    def test_known_days(self):
        def body(d, h): return re.sub(r"<[^>]+>", "", book(d, h)[0])
        self.assertIn("In Nativitate Domini", body("2026-12-24", "vespers"))          # first Vespers of Christmas
        self.assertIn("Gloria omittitur", body("2027-03-26", "matins"))
        self.assertNotIn("Glória Patri", body("2027-03-26", "lauds"))
        self.assertIn("Réquiem ætérnam", body("2027-11-02", "lauds"))
        self.assertIn("Regína cæli", body("2027-03-28", "compline"))
        self.assertNotIn("Dóminus vobíscum", body("2026-12-25", "lauds"))             # private recitation
        for h in ("lauds", "vespers"):
            self.assertIn("Dómine, exáudi oratiónem meam", body("2026-12-25", h))
        self.assertIn("Pater noster, qui es in cælis", body("2027-03-26", "compline"))


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--all", action="store_true"); ap.add_argument("--sample", type=int, default=SAMPLE)
    ap.add_argument("--out", default=OUT); ap.add_argument("--do", default=DO)
    a, rest = ap.parse_known_args()
    OUT, DO, SAMPLE = a.out, a.do, None if a.all else a.sample
    unittest.main(argv=sys.argv[:1] + rest, verbosity=2)
