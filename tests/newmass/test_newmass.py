"""python3 -m unittest tests/newmass/test_newmass.py   (needs KOReader for Linux; KOREADER=dir)"""
import datetime, gzip, http.server, json, os, pathlib, re, shutil, socket, subprocess, sys, tempfile, threading, time, unittest, zipfile
import xml.dom.minidom
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import fixtures as F
KO = os.environ.get("KOREADER", os.path.expanduser("~/koreader/lib/koreader"))
MOD = os.path.join(HERE, "../../plugin/sursumcorda.koplugin/newmass.lua")
D = datetime.date

class Site(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    def log_message(self, *a): pass
    def do_GET(self):
        s = self.server
        s.log.append((self.path, dict(self.headers)))
        s.active += 1; s.peak = max(s.peak, s.active)
        try:
            r = s.pages.get(self.path, 404)
            if callable(r): return r(self)
            if r == 404: return self.send(b"<html><title>Page not found</title></html>", 404)
            self.send(r.encode())
        except OSError: pass
        finally: s.active -= 1
    def send(self, body, status=200, **h):
        self.send_response(status)
        for k, v in {"Content-Type": "text/html; charset=UTF-8", "Content-Length": str(len(body)), "Connection": "close", **h}.items():
            self.send_header(k.replace("_", "-"), v)
        self.end_headers(); self.wfile.write(body)

def url(d, suffix=""): return f"/bible/readings/{F.code(d)}{suffix}.cfm"

class T(unittest.TestCase):
    def setUp(self):
        self.srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Site)
        self.srv.daemon_threads = True
        self.srv.log, self.srv.pages, self.srv.active, self.srv.peak = [], {}, 0, 0
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.base = f"http://127.0.0.1:{self.srv.server_port}"
        self.dir = tempfile.mkdtemp()
    def tearDown(self):
        self.srv.shutdown(); self.srv.server_close(); shutil.rmtree(self.dir)
    def lua(self, chunk, today="2026-12-22", base=None):
        p = subprocess.run(["./luajit", os.path.join(HERE, "run.lua"), os.path.realpath(MOD), base or self.base, self.dir, today, chunk],
                           cwd=KO, capture_output=True, text=True, timeout=90)
        got = [json.loads(l[2:]) for l in p.stdout.splitlines() if l.startswith("@@")]
        self.assertEqual(p.returncode, 0, p.stderr[-2000:] + p.stdout[-500:])
        return [[g.get(str(i)) for i in range(1, g["n"] + 1)] if isinstance(g, dict) else g for g in got]
    def fetch(self, date, force=False, **k): return self.lua(f'local a,b,c = NM.fetch(DIR,"{date}",{str(force).lower()}) out(a or false,b or "",c or "")', **k)[0]
    def files(self): return sorted(os.listdir(self.dir + "/newmass")) if os.path.isdir(self.dir + "/newmass") else []
    def bytes(self): return {f: pathlib.Path(self.dir, "newmass", f).read_bytes() for f in self.files()}
    def book(self, name):
        with zipfile.ZipFile(f"{self.dir}/newmass/{name}") as z:
            self.assertIsNone(z.testzip())
            i = z.infolist()[0]; self.assertEqual((i.filename, i.compress_type), ("mimetype", 0))
            for n in z.namelist():
                if n.endswith(("xhtml", "ncx", "opf", "xml")): xml.dom.minidom.parseString(z.read(n))
            t = z.read("t.xhtml").decode()
            self.assertFalse(re.search(r"<(img|script|a) ", t))
            return t, re.findall(r"<text>(.*?)</text>", z.read("toc.ncx").decode())[1:]
    def lines(self, t): return [re.sub(r"<[^>]+>", "", x) for x in re.findall(r'<p class="l[^"]*">(.*?)</p>', t)]

    def test_weekday(self):
        d = D(2026, 12, 23); self.srv.pages[url(d)] = F.weekday(d)
        self.assertEqual(self.fetch(d), [True, "", ""])
        self.assertEqual(self.files(), ["2026-12-23.epub", "2026-12-23.json"])
        t, toc = self.book("2026-12-23.epub")
        self.assertEqual(toc, ["Reading 1", "Responsorial Psalm", "Alleluia", "Gospel"])
        self.assertIn("Tuesday of a Test Week</h1>", t); self.assertIn("Wednesday, December 23, 2026", t)
        self.assertIn("Lectionary: 199", t); self.assertIn("Testiment 3:1-4, 23-24", t); self.assertIn("Psalm 25:4-5ab, 8-9<", t)
        self.assertIn('<span class="r">℟.</span> <span class="r">(see Luke 21:28)</span> <b>Lift up the test and see.</b>', t)
        self.assertEqual(t.count("℟.</span> "), 5); self.assertEqual(t.count("<b>Lift up the test and see.</b>"), 3)
        self.assertIn("or like something that begins with a small word.", self.lines(t))
        self.assertIn("“Look,” said the tester &amp; friend,", self.lines(t))
        self.assertIn('<p class="l"><i>A quoted verse,</i></p>', t)
        self.assertIn("Optional Memorial of Saint Test, Priest", t)
        self.assertIn("Example Confraternity", t); self.assertIn(url(d), t)
        for junk in ("Reading 9", "footer links", "PODCAST", "Every Morning", "I agree", "December 24"): self.assertNotIn(junk, t)
        n = len(self.srv.log)
        self.assertEqual(n, 1)
        self.assertEqual(self.fetch(d)[0], True); self.assertEqual(len(self.srv.log), n)      # not again
        self.assertEqual(self.fetch(d, True)[0], True); self.assertEqual(len(self.srv.log), n + 1)
        l = self.lua('out(NM.list(DIR,"2026-12-23"), NM.list(DIR,"2026-12-24"), NM.list(DIR,"rubbish"))')[0]
        self.assertEqual(l[0], [{"label": "Tuesday of a Test Week", "title": "Tuesday of a Test Week", "file": "newmass/2026-12-23.epub"}])
        self.assertFalse(l[1] or l[2])
        ua = self.srv.log[0][1]; self.assertTrue(ua["User-Agent"].startswith("KOReader")); self.assertNotIn("Cookie", ua)

    def test_memorial(self):
        d = D(2027, 1, 4); self.srv.pages[url(d)] = F.memorial(d)
        self.assertTrue(self.fetch(d)[0])
        t, _ = self.book("2027-01-04.epub")
        self.assertIn('<span class="r">(8ab)</span> <b>I will give the invented refrain.</b>', t)
        self.assertEqual(t.count("<b>Alleluia, alleluia.</b>"), 2)
        self.assertIn("Memorial of Saint Example, religious [In", t)

    def test_sunday_alternatives(self):
        d = D(2026, 12, 27); self.srv.pages[url(d)] = F.sunday(d)
        self.assertTrue(self.fetch(d)[0])
        t, toc = self.book("2026-12-27.epub")
        self.assertEqual(toc, ["Reading 1", "Or: Genesis 15:1-6; 21:1-3", "Responsorial Psalm", "Or: Psalm 105:1-2", "Reading 2",
                               "Or: Colossians 3:12-17", "Or: Hebrews 11:8", "Alleluia", "Or: Hebrews 1:1-2", "Gospel", "Or: Luke 2:22, 39-40"])
        self.assertIn("The shorter Gospel form.", t); self.assertIn("A shorter form.", t)
        self.assertRegex(t, r'<p class="l">The first invented verse</p>\s*<p class="l">has no more[^\n]*\n<p class="l i1">this one has,')

    def test_easter(self):
        d = D(2027, 3, 28); self.srv.pages[url(d)] = F.easter(d)
        self.assertTrue(self.fetch(d, today="2027-03-20")[0])
        t, toc = self.book("2027-03-28.epub")
        self.assertEqual(toc, ["Reading 1", "Responsorial Psalm", "Reading 2", "Or: 1 Corinthians 5:6b-8", "Sequence - Victimæ test", "Alleluia",
                               "Gospel", "Or: Mark 16:1-7", "Or at afternoon or evening mass: Luke 24:13-35"])
        self.assertEqual(t.count('<p class="or">or</p>'), 3)
        self.assertIn("The Resurrection Test</h1>\n<p class=\"subtitle\">The Mass of Test Day</p>", t)

    def xmas(self, d):
        self.srv.pages[url(d)] = F.christmas(d)
        for s, l in F.CHRISTMAS: self.srv.pages[url(d, "-" + s)] = F.christmas_mass(d, s, l)
    def test_christmas(self):
        d = D(2026, 12, 25); self.xmas(d)
        self.assertEqual(self.fetch(d), [True, "", ""])
        l = self.lua('out(NM.list(DIR,"2026-12-25"))')[0][0]
        self.assertEqual([x["label"] for x in l], ["Vigil Mass", "Mass during the Night", "Mass at Dawn", "Mass during the Day"])
        self.assertEqual(l[1]["file"], "newmass/2026-12-25-night.epub")
        self.assertEqual(len(self.srv.log), 5); self.assertEqual(self.srv.peak, 1)
        self.assertIn("Mass at Dawn</p>", self.book("2026-12-25-dawn.epub")[0])

    def test_christmas_one_missing_then_completed(self):
        d = D(2026, 12, 25); self.xmas(d); good = self.srv.pages.pop(url(d, "-Dawn"))
        ok, err, kind = self.fetch(d)
        self.assertFalse(ok); self.assertIn("Mass at Dawn", err)
        self.assertEqual(len(self.lua('out(NM.list(DIR,"2026-12-25"))')[0][0]), 3)
        self.srv.pages[url(d, "-Dawn")] = good; self.srv.log.clear()
        self.assertTrue(self.fetch(d)[0])
        self.assertEqual([p for p, _ in self.srv.log], [url(d), url(d, "-Dawn")])
        self.assertEqual([x["label"] for x in self.lua('out(NM.list(DIR,"2026-12-25"))')[0][0]][2], "Mass at Dawn")

    def test_holy_thursday(self):
        d = D(2027, 3, 25); w = D(2027, 3, 24)
        self.srv.pages[url(d)] = F.holy_thursday(d)
        self.srv.pages[url(w, "-Chrism")] = F.weekday(w); self.srv.pages[url(d, "-EveningMass")] = F.weekday(d)
        self.assertEqual(self.fetch(d, today="2027-03-20"), [True, "", ""])
        self.assertEqual([x["label"] for x in self.lua('out(NM.list(DIR,"2027-03-25"))')[0][0]], ["Chrism Mass", "Evening Mass of the Lord’s Supper"])

    def test_failures_keep_saved_copy(self):
        d = D(2026, 12, 23); p = self.srv.pages; p[url(d)] = F.weekday(d)
        self.assertTrue(self.fetch(d)[0])
        before = self.bytes()
        full = F.weekday(d).encode()
        def cut(h):   # announces more than it sends
            h.send_response(200); h.send_header("Content-Length", str(len(full))); h.end_headers(); h.wfile.write(full[:3000]); h.close_connection = True
        def chunked_cut(h):
            h.send_response(200); h.send_header("Transfer-Encoding", "chunked"); h.end_headers(); h.wfile.write(b"5DC\r\n" + full[:1500] + b"\r\n"); h.close_connection = True
        def slow(h): time.sleep(2.5)
        def drip(h):
            h.send_response(200); h.send_header("Content-Length", "100000"); h.end_headers()
            for _ in range(30): h.wfile.write(b"<p>"); h.wfile.flush(); time.sleep(0.3)
        cases = {"404": (404, "notfound"), "cut": (cut, "incomplete"), "chunked": (chunked_cut, "incomplete"), "slow": (slow, "timeout"), "drip": (drip, "timeout"),
                 "short": (F.weekday(d)[:3000], "incomplete"), "wrong date": (F.weekday(D(2026, 12, 24)), "wrongdate"),
                 "challenge": (F.CHALLENGE, "blocked"), "403": (lambda h: h.send(F.CHALLENGE.encode(), 403), "blocked"), "500": (lambda h: h.send(b"x", 500), "server"),
                 "no gospel": (F.page(d, "T", 1, F.sec("Reading 1", "A 1:1", F.READING) + F.sec("Alleluia", "B", F.ALL)), "incomplete"),
                 "empty": (F.page(d, "T", 1), "parse"), "huge": (lambda h: h.send(b"x" * 4000000), "toolarge"),
                 "portal": (lambda h: h.send(b"", 302, Location="http://login.example/"), "offline"),
                 "loop": (lambda h: h.send(b"", 302, Location=url(d)), "server")}
        for name, (r, kind) in cases.items():
            with self.subTest(name):
                p[url(d)] = r
                got = self.fetch(d, True)
                self.assertEqual((got[0], got[2]), (False, kind)); self.assertTrue(0 < len(got[1]) < 120, got[1])
                self.assertEqual(self.bytes(), before)
        got = self.fetch(d, True, base="http://127.0.0.1:9")
        self.assertEqual((got[0], got[2]), (False, "offline"))

    def test_nothing_partial_when_disk_fails(self):
        d = D(2026, 12, 25); self.xmas(d); os.makedirs(self.dir + "/newmass/2026-12-25-day.epub.tmp/x")   # last file cannot be written
        got = self.fetch(d)
        self.assertEqual((got[0], got[2]), (False, "disk"))
        self.assertEqual(self.files(), ["2026-12-25-day.epub.tmp"])

    def test_gzip_and_redirect(self):
        d = D(2026, 12, 23); z = gzip.compress(F.weekday(d).encode())
        self.srv.pages["/moved.cfm"] = lambda h: h.send(z, Content_Encoding="gzip")
        self.srv.pages[url(d)] = lambda h: h.send(b"", 301, Location="/moved.cfm")
        self.assertEqual(self.fetch(d), [True, "", ""])

    def test_rss_fallback(self):
        d = D(2026, 12, 23); self.srv.pages["/readings.rss"] = F.rss([(D(2026, 12, 22), "Other"), (d, "Test Day from Feed")])
        self.assertEqual(self.fetch(d, today="2026-12-23"), [True, "", ""])
        t, toc = self.book("2026-12-23.epub")
        self.assertEqual(toc, ["Reading 1", "Responsorial Psalm", "Alleluia", "Gospel"])
        self.assertIn("Test Day from Feed</h1>", t); self.assertIn("Testiment 3:1-4", t); self.assertIn("Example Confraternity", t); self.assertNotIn("- - -", t)
        self.srv.log.clear(); self.assertFalse(self.fetch("2026-12-24", today="2026-12-23")[0])
        self.assertEqual(len(self.srv.log), 1)   # not asked for a future day

    def test_changed_markup(self):
        d = D(2026, 12, 23); s = F.weekday(d)
        for a, b in [("h3", "h4"), (' class="name"', ""), ("content-header", "x"), (" b-verse", " verses"), ('<p class="address">', '<p class="address small">')]: s = s.replace(a, b)
        s = s.replace("<p>In those", '<div class="content-body"><p>In those').replace("page.&#8221;</p>", "page.&#8221;</p></div>").replace('datetime="2026-12-23"', "")
        self.srv.pages[url(d)] = s
        self.assertEqual(self.fetch(d), [True, "", ""])
        t, toc = self.book("2026-12-23.epub"); self.assertEqual(toc, ["Reading 1", "Responsorial Psalm", "Alleluia", "Gospel"]); self.assertNotIn("Every Morning", t)

    def test_ahead_limits_and_stop(self):
        for i in range(20): d = D(2026, 12, 23) + datetime.timedelta(i); self.srv.pages[url(d)] = F.weekday(d)
        del self.srv.pages[url(D(2026, 12, 30))]
        r = self.lua('local n=0 local a,b,c=NM.fetchAhead(DIR,"2026-12-23",60,function(i,t,d) n=n+1 end) out(a,b,c,n)', today="2026-12-23")[0]
        self.assertEqual([r[0], r[1], r[3]], [14, 1, 15]); self.assertIn("no page", r[2])
        self.assertFalse(self.fetch("2027-01-07", today="2026-12-23")[0])
        n = len(self.srv.log)
        self.srv.pages[url(D(2026, 12, 30))] = lambda h: h.send(b"no", 403)
        r = self.lua('out(NM.fetchAhead(DIR,"2026-12-30",5))', today="2026-12-23")[0]
        self.assertEqual(r[:2], [0, 5]); self.assertEqual(len(self.srv.log), n + 1)
        self.assertEqual(self.lua('out(NM.fetchAhead(DIR,"2026-12-23",3,function() return false end))')[0][:2], [0, 0])

    def test_cleanup(self):
        for d in (D(2026, 12, 23), D(2026, 12, 24)): self.srv.pages[url(d)] = F.weekday(d); self.assertTrue(self.fetch(d)[0])
        n = self.dir + "/newmass/"
        os.mkdir(n + "2026-12-23.sdr"); open(n + "2026-12-23.sdr/metadata.epub.lua", "w").close()
        os.mkdir(n + "2026-12-22.sdr"); open(n + "2026-12-22.sdr/mine.txt", "w").close()
        for f in ("notes.txt", "2020-01-01 my notes.epub", "2020-01-01.pdf"): open(n + f, "w").close()
        self.lua('NM.cleanup(DIR,"2026-12-24")')
        self.assertEqual(self.files(), ["2020-01-01 my notes.epub", "2020-01-01.pdf", "2026-12-22.sdr", "2026-12-24.epub", "2026-12-24.json", "notes.txt"])
        self.lua('NM.cleanup(DIR,"nonsense")'); self.assertEqual(len(self.files()), 6)

    def test_list_without_manifest(self):
        d = D(2026, 12, 25); self.xmas(d); self.fetch(d)
        pathlib.Path(self.dir, "newmass/2026-12-25.json").write_text("{broken")
        self.assertEqual([x["label"] for x in self.lua('out(NM.list(DIR,"2026-12-25"))')[0][0]], ["Dawn", "Day", "Night", "Vigil"])

if __name__ == "__main__": unittest.main()
