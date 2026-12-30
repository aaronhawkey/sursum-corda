#!/usr/bin/env python3
"""Latin Mass (Rubrics 1960) EPUBs from Divinum Officium's Mass program. See SPEC.md."""
import argparse, datetime as dt, html, json, os, re, subprocess, sys, unicodedata
from concurrent.futures import ThreadPoolExecutor
from html.parser import HTMLParser

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import esc, pair, section, write_epub

# ---------------------------------------------------------------- run the source

# Runs missa.pl (or mpopup.pl) unchanged and prints its variables after its page.
PERL = r'''
our (%winner, %winner2, %commemoratio, %commemoratio2, @commemoentries, @dayname, $winner, $rank, $rule,
     $communerule, $votive, $error, $solemn, $dayofweek);
my $script = shift @ARGV;
END {
  if ($script =~ /^missa/) {
    my %m = (winner => $winner, rank => $rank, rule => $rule, crule => $communerule, votive => $votive, error => $error, week => $dayname[0],
      la => $winner{Rank}, en => $winner2{Rank}, off_la => $winner{Officium}, off_en => $winner2{Officium},
      com_la => $commemoratio{Rank}, com_en => $commemoratio2{Rank}, com_head => $dayname[2], coms => join(',', @commemoentries),
      alts => (eval { setmissanumber() } || ''));
    for my $k (sort keys %m) { my $v = $m{$k} // ''; $v =~ s/\\/\\\\/g; $v =~ s/\n/\\n/g; print "\n\@\@$k=$v"; }
    print "\n";
  }
}
do "./$script"; die $@ if $@;
'''

def run_do(do, script, **params):
    d = os.path.join(do, "web/cgi-bin/missa")
    args = [f"{k}={v}" for k, v in params.items()]
    env = {k: v for k, v in os.environ.items() if k in ("PATH", "HOME", "PERL5LIB")}
    p = subprocess.run(["perl", "-e", PERL, script] + args, cwd=d, env=env, stdin=subprocess.DEVNULL,
                       capture_output=True, timeout=120)
    out = p.stdout.decode("utf-8")
    if p.returncode or "</TABLE>" not in out:
        raise RuntimeError(f"{script} {params}: exit {p.returncode} {p.stderr.decode()[-500:]}")
    page, _, tail = out.partition("\n@@")
    meta = {}
    for line in ("@@" + tail).split("\n"):
        if line.startswith("@@") and "=" in line:
            k, v = line[2:].split("=", 1)
            meta[k] = v.replace("\\n", "\n").replace("\\\\", "\\")
    return page, meta

def run_mass(do, date, version, solemn=1, number=1, votive="Hodie", rubrics=1):
    return run_do(do, "missa.pl", version=version, command="praySancta Missa", date=date.strftime("%m-%d-%Y"),
                  lang2="English", content=1, rubrics=rubrics, solemn=solemn, missanumber=number, votive=votive, pope="N.,N.", bishop="N.,N.")

# ---------------------------------------------------------------- parse its table

# A cell is a list of lines; a line is a list of (style, text).
# styles: t plain, big (heading or red capital), red (rubric line or speaker), par (rubric in parentheses), small, words (consecration)
class Table(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.rows, self.line, self.fonts, self.skip = [], None, [], []
        self.links = []
    def style(self):
        for f in reversed(self.fonts):
            if f: return f
        return "t"
    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "tr": self.rows.append([])
        elif tag == "td":
            self.rows[-1].append([[]]); self.fonts = []
        elif tag == "br" and self.rows and self.rows[-1]: self.rows[-1][-1].append([])
        elif tag == "div" and a.get("align") == "right": self.skip.append("div")
        elif tag == "font":
            size, color = a.get("size", ""), (a.get("color") or "").lower()
            self.fonts.append("words" if color == "blue" else "big" if size in ("+1", "+2") else "par" if size == "1" and color == "red"
                              else "small" if size == "-1" else "red" if color == "red" else "")
        elif tag == "a" and "popup" in a.get("href", ""):
            self.links.append(a["href"]); self.rows[-1][-1][-1].append(("link", re.search(r"popup=(\w+)", a["href"]).group(1))); self.skip.append("a")
        elif tag in ("i", "b", "span", "table", "h2", "p", "a"): pass
        else: raise ValueError(f"unknown tag {tag} {attrs}")
    def handle_endtag(self, tag):
        if self.skip and self.skip[-1] == tag: self.skip.pop()
        elif tag == "font" and self.fonts: self.fonts.pop()
    def handle_data(self, s):
        if self.skip or not self.rows or not self.rows[-1]: return
        self.rows[-1][-1][-1].append((self.style(), s))

def tidy_line(line):
    out = []
    for st, s in line:
        s = unicodedata.normalize("NFC", re.sub(r"\s+", " ", re.sub(r"\(rubrica 1960\)", "", s)))
        if out and out[-1][0] == st: out[-1][1] += s
        else: out.append([st, s])
    while out and not out[0][1].strip(): out.pop(0)
    while out and not out[-1][1].strip(): out.pop()
    if out: out[0][1] = out[0][1].lstrip(); out[-1][1] = out[-1][1].rstrip()
    return [tuple(x) for x in out]

def parse_page(page):
    p = Table(); p.feed(page[page.index("<TABLE"):page.index("</TABLE>")]); p.close()
    rows = []
    for r in p.rows:
        cells = [[l for l in map(tidy_line, c) if l] for c in r]
        if any(cells): rows.append(cells)
    return rows

# ---------------------------------------------------------------- lines -> items

# An item is (kind, tag, text): kind head | rub | cite | text. In text, control characters mark inline parts.
P0, P1, R0, R1, W0, W1 = "\x01", "\x02", "\x03", "\x04", "\x05", "\x06"
MARKS = re.compile("[\x01-\x06]")
CITE = re.compile(r"^(?:(?:[1-4]|I{1,3})\s?)?[A-Z][a-zæœ]+[.:]?\s*\d+\s*(?:[.:,]\s*\d|$)|^4 Kings, 5:1|^Esther 13; Joel 2$")
SPEAK = re.compile(r"^(℣|℟|[A-Z]|Ant|Ps|Benedictio|Absolutio)\.?$")

def strip(s): return MARKS.sub("", s)

def fold(s):
    s = unicodedata.normalize("NFD", strip(s)).lower().replace("æ", "ae").replace("œ", "oe").replace("ǽ", "ae").replace("j", "i")
    return re.sub(r"[^a-z0-9 ]", "", re.sub(r"\s+", " ", "".join(c for c in s if not unicodedata.combining(c)))).strip()

def item(line):
    line = [(s, re.sub(r"(\w)\s+!\s+(?=\w)", r"\1 ", t)) for s, t in line]       # a line-break sign of the source
    whole = "".join(t for _, t in line).strip()
    st = {s for s, _ in line}
    if st == {"link"}: return ("link", "", whole)
    bare = re.sub(r"\W", "", "".join(t for s, t in line if s == "big"))
    if "t" not in st:
        if "big" in st and len(bare) > 1 and not (line[0][0] == "red" and len(line[0][1]) > 5): return ("head", "", whole)
        if line[0][0] == "big" and len(line) > 1 and line[1][0] == "red": return ("text", "", whole)   # source marked a verse red by mistake
        if "words" in st: return ("text", "", W0 + whole + W1)
        if st <= {"red", "par", "big", "small"}: return ("cite" if CITE.match(whole) and len(whole) < 60 else "rub", "", whole)
    tag, parts = "", list(line)
    if parts[0][0] == "red" and SPEAK.match(parts[0][1].strip()):
        tag = parts.pop(0)[1].strip()
    out = ""
    for s, t in parts:
        t = re.sub(r"\((?=[^()]*[a-z]{3,}[^()]* )([^()]+)\)", P0 + r"\1" + P1, t) if s == "t" else t
        out += {"par": P0 + t + P1, "red": R0 + t + R1, "small": P0 + t + P1, "words": W0 + t + W1}.get(s, t)
    out = re.sub(r"(?<=[\w.,;:])(?=\x01)", " ", re.sub(r"\s+", " ", out)).strip()
    m = re.fullmatch(P0 + "([^\x02]*)" + P1, out)
    if m and not tag: return ("rub", "", "(" + m.group(1) + ")")
    return ("text", tag, out)

# ---------------------------------------------------------------- alignment

def size(s): return len(re.sub("\x01[^\x02]*\x02", "", s)) or 1

def tagclass(it, side):
    """Priest / answer / other. The Latin column writes S. for the priest, the English one S. for the server."""
    t = it[1].rstrip(".")
    if side == "la" and t == "S" or t in ("P", "℣", "C"): return "v"
    if t in ("℟", "M", "O", "A") or side == "en" and t == "S": return "r"
    return t

ALLE = re.compile(r"^(alleluia ?){1,3}$")

def align_items(L, E):
    """Order-preserving alignment of text items -> list of (i0,i1,j0,j1). One to one unless the source's lines differ."""
    n, m = len(L), len(E)
    lt = [tagclass(x, "la") for x in L]; et = [tagclass(x, "en") for x in E]
    ls = [size(x[2]) for x in L]; es = [size(x[2]) for x in E]
    al = [bool(ALLE.match(fold(x[2]))) for x in L]; ae = [bool(ALLE.match(fold(x[2]))) for x in E]
    import math
    INF = 1e9
    best = [[INF] * (m + 1) for _ in range(n + 1)]; back = {}
    best[0][0] = 0
    moves = [(1, 1), (1, 0), (0, 1)] + [(1, k) for k in range(2, 5)] + [(k, 1) for k in range(2, 13)]
    for i in range(n + 1):
        for j in range(m + 1):
            b = best[i][j]
            if b >= INF: continue
            for a, c in moves:
                if i + a > n or j + c > m: continue
                if not a or not c:
                    cost = 0.25 if (al[i] if a else ae[j]) else 0.75
                else:
                    x, y = sum(ls[i:i + a]) + 10, (sum(es[j:j + c]) + 10) / 1.12
                    cost = abs(math.log(x / y)) * (1.2 if min(x, y) > 40 else 0.8) + 0.12 * (a + c - 2)
                    if lt[i] != et[j]: cost += 0.35 if lt[i] and et[j] else 0.12
                    if al[i] != ae[j]: cost += 1.0
                    if a + c > 2 and (any(t != "" for t in lt[i + 1:i + a]) or any(t != "" for t in et[j + 1:j + c])): cost += 0.4
                    if (a, c) == (1, 2) and ae[j + 1] and not ae[j] and fold(L[i][2]).endswith("alleluia"): cost -= 1.0
                    if a + c > 2 and (any(al[i:i + a]) or any(ae[j:j + c])): cost += 0.5
                if b + cost < best[i + a][j + c]:
                    best[i + a][j + c] = b + cost; back[i + a, j + c] = (i, j)
    if n == m:      # same number of lines: one to one, unless the lines are plainly out of step (source leaves out one here, adds one there)
        def one(i):
            x, y = ls[i] + 10, (es[i] + 10) / 1.12
            return abs(math.log(x / y)) * (1.2 if min(x, y) > 40 else 0.8) + ((0.35 if lt[i] and et[i] else 0.12) if lt[i] != et[i] else 0) + (al[i] != ae[i])
        if n < 4 or sum(map(one, range(n))) < best[n][m] + 3: return [(i, i + 1, i, i + 1) for i in range(n)]
    beads, i, j = [], n, m
    while i or j:
        a, c = back[i, j]; beads.append((a, i, c, j)); i, j = a, c
    return beads[::-1]

ABBR = re.compile(r"(?:\b(?:N|St|Ss|S|B|V|R|Ps|cf|etc|C|J|I|D|P|M)|\d)\.$")

def sentences(s):
    """Cut at . : ; ! ? outside rubrics, keeping every character (each piece keeps its trailing space)."""
    out, start, depth = [], 0, 0
    for k, c in enumerate(s):
        if c in P0 + R0 + W0:
            if c == R0 and re.match(r"\x03\s*[A-Z]\.", s[k:]) and s[start:k].strip() and not depth: out.append(s[start:k]); start = k
            depth += 1
        elif c in P1 + R1 + W1: depth -= 1
        elif c == " " and not depth and re.search(r"[.:;!?]['\"”’»]*\x02?$", s[start:k]) and not ABBR.search(s[start:k]):
            out.append(s[start:k + 1]); start = k + 1
    if s[start:]: out.append(s[start:])
    return out

def names(s): return {w[:4] for w in fold(" ".join(re.findall(r"\b[A-ZÁÉÍÓÚÆŒ][^\W\d_]{3,}", strip(s)))).split()}

def split_long(la, en, limit=420, goal=260):
    """Split one long Latin/English paragraph into aligned smaller ones. Only cuts; never changes text."""
    import math
    if max(size(la), size(en)) < limit: return [(la, en)]
    A, B = sentences(la), sentences(en)
    n, m = len(A), len(B)
    if n < 2 or m < 2: return [(la, en)]
    ls, es = [size(x) for x in A], [size(x) for x in B]
    nl, ne = [names(x) for x in A], [names(x) for x in B]
    voice = lambda x: (re.match(r"\x03\s*([A-Z])\.", x) or [None, ""])[1].replace("J", "I")
    vl, ve = [voice(x) for x in A], [voice(x) for x in B]
    ratio = sum(es) / sum(ls)
    INF = 1e18
    best = {(0, 0): 0.0}; back = {}
    prior = {(1, 1): 0.0, (1, 2): 1.6, (2, 1): 1.6, (2, 2): 2.6, (1, 3): 3.4, (3, 1): 3.4, (2, 3): 3.8, (3, 2): 3.8, (3, 3): 4.6, (1, 4): 5, (4, 1): 5, (1, 0): 6, (0, 1): 6}
    band = max(14, abs(n - m) + 12)
    for i in range(n + 1):
        for j in range(m + 1):
            b = best.get((i, j))
            if b is None or abs(i * m - j * n) > band * max(n, m): continue
            for (a, c), p in prior.items():
                if i + a > n or j + c > m: continue
                x, y = sum(ls[i:i + a]), sum(es[j:j + c])
                d = (y - x * ratio) / math.sqrt(max(x * ratio, 12) * 5.0)
                cost = p + min(d * d / 2, 14)
                X, Y = set().union(*nl[i:i + a]), set().union(*ne[j:j + c])
                cost -= 1.6 * min(len(X & Y), 3)
                if a and c and vl[i] != ve[j]: cost += 4
                if b + cost < best.get((i + a, j + c), INF):
                    best[i + a, j + c] = b + cost; back[i + a, j + c] = (i, j)
    if (n, m) not in back: return [(la, en)]
    path, k = [(n, m)], (n, m)
    while k != (0, 0): k = back[k]; path.append(k)
    path.reverse()
    out, i0, j0 = [], 0, 0
    for i, j in path[1:]:
        x, y = "".join(A[i0:i]), "".join(B[j0:j])
        if not x or not y: continue
        rest = min(sum(ls[i:]), sum(es[j:]))
        if (i, j) == (n, m) or (size(x) >= goal and rest > 90): out.append((x.strip(), y.strip())); i0, j0 = i, j
    if (i0, j0) != (n, m):
        x, y = "".join(A[i0:]).strip(), "".join(B[j0:]).strip()
        if out: out[-1] = (out[-1][0] + " " + x if x else out[-1][0], out[-1][1] + " " + y if y else out[-1][1])
        else: return [(la, en)]
    return out

# ---------------------------------------------------------------- output blocks

def inline(s):
    s = esc(s)
    s = re.sub(P0 + r"\s*\(?([^\x02]*?)\)?\s*" + P1, r'<span class="r">(\1)</span>', s)
    return s.replace(R0, '<span class="r">').replace(R1, "</span>").replace(W0, "<b>").replace(W1, "</b>")

SHOWTAG = {"v": "℣.", "r": "℟."}

def para(it, side, tag=True):
    t = tagclass(it, side) if tag else ""
    if t: t = SHOWTAG.get(t, t + ".")
    return f'<p>{f"""<span class="r">{t}</span> """ if t else ""}{inline(it[2])}</p>'

class Body:
    """Collects blocks; wraps runs of proper blocks in div.proper."""
    def __init__(self): self.b = []
    def raw(self, html, proper=False): self.b.append((proper, html if html.endswith("\n") else html + "\n"))
    def html(self):
        out, on = [], False
        for p, h in self.b:
            if p != on: out.append('<div class="proper">\n' if p else "</div>\n"); on = p
            out.append(h)
        return "".join(out) + ("</div>\n" if on else "")

HEADS_EN = {"The Blessing of the Palms,": "The Blessing of the Palms", "Post Communion": "Postcommunion",
            "HYMN TO CHRIST THE KING": "Hymn to Christ the King", "COLLECT": "Collect", "EPISTLE": "Epistle",
            "GOSPEL": "Gospel", "PREFACE": "Preface", "DISMISSAL": "Dismissal", "Beginning": "Prayers at the Foot of the Altar"}

def heading(la, en):
    la, en = la.strip(" .,"), HEADS_EN.get(en, en).strip(" ,")
    if fold(la) == fold(en) or not en: return section(la)
    if not la: return section(en)
    if len(la) + len(en) > 44: return section(en) + f'<h3 class="sub" lang="la">{esc(la)}</h3>\n'
    return section(f"{la} · {en}")

class Mass:
    def __init__(self, rows_solemn, rows_low, people, meta, opts):
        self.o, self.meta, self.body, self.gaps = opts, meta, Body(), []
        self.slots, self.coms, self.people = [], [], people
        self.sec = self.sub = ""      # folded Latin heading of the running section / part
        self.rows = self.merge(rows_solemn, rows_low)
        self.special = "Prelude" in meta.get("rule", "") or "Quad6" in meta.get("week", "")

    # --- solemn Mass, with the commemorations and Leonine prayers of low Mass
    @staticmethod
    def group(rows):
        out = []
        for r in rows:
            it = [[item(l) for l in c] for c in r]
            h = next((c[0][2] for c in it if c and c[0][0] == "head"), None)
            if h or not out: out.append([h or "", []])
            out[-1][1].append(it)
        return out
    def merge(self, S, L):
        S, L = self.group(S), self.group(L)
        if self.o.style == "low": S, L = L, S
        out, low = [[h, r] for h, r in S], L
        self.lowonly = []
        if self.o.style != "solemn": return out
        # prayers: same section count in both; take the low Mass cell when it has more (commemorations)
        hs, hl = [h for h, _ in out], [h for h, _ in low]
        for name in ("Oratio", "Postcommunio"):
            if hs.count(name) == 1 == hl.count(name):
                i, j = hs.index(name), hl.index(name)
                if len(out[i][1]) == len(low[j][1]) and repr(low[j][1]) != repr(out[i][1]): out[i][1] = low[j][1]
        find = lambda g: [(a, b) for a, (_, rr) in enumerate(g) for b, c in enumerate(rr) if c and any(x[0] == "head" and x[2] == "Secreta" for x in c[0])]
        a, b = find(out), find(low)
        if len(a) == 1 == len(b): out[a[0][0]][1][a[0][1]] = low[b[0][0]][1][b[0][1]]
        if self.o.leonine: self.lowonly = [r for h, r in low if h.startswith("Orationes Leonis")]
        return out

    # --- emit
    def head(self, la, en, omitted=False):
        f = fold(la)
        self.sec, self.sub = f, ""
        self.body.raw(heading(la, en))
        slot = {"asperges me": "asperges", "vidi aquam": "asperges", "introitus": "introit", "kyrie": "kyrie", "gloria": "gloria", "credo": "credo",
                "offertorium": "offertory", "communio": "communion", "sequentia": "sequence"}.get(f)
        if f == "communio" and self.special and fold(self.meta["la"]).startswith("feria sexta"): slot = None
        palms = slot == "asperges" and fold(self.meta["la"]).startswith("dominica ii passionis")
        if slot and not omitted and not palms: self.slot(slot)
        if palms: self.body.raw('<p class="note">The source prints the sprinkling here as on other Sundays. It is normally left out when the palms are blessed.</p>'); slot = None
        if slot == "asperges": self.body.raw('<p class="note">Before the principal sung Mass on Sunday.</p>')
        if f == "incensatio" or f == "incense": self.body.raw('<p class="note">At a solemn or sung Mass with incense.</p>')
    def slot(self, s):
        if s in self.slots and s not in ("gradual", "alleluia"): return     # Ember days have several
        self.slots.append(s); self.body.raw(f"<!--chant:{s}-->")
    def subhead(self, text, slot=None):
        self.body.raw(f'<h3 class="sub">{esc(text)}</h3>')
        if slot: self.slot(slot)

    def rub(self, it, side="en", proper=False):
        if self.o.rubrics == "none" and not self.special: return
        if self.special and it[2].rstrip(".:").lower() in ("tract", "prayer", "lesson", "prophecy", "gospel", "gradual"): self.body.raw(f'<h3 class="sub">{esc(it[2].rstrip(".:").capitalize())}</h3>', proper); return
        if it[2] == "omit. psalm": self.body.raw('<p class="note">The psalm is not said today.</p>'); return
        self.body.raw(f'<p class="rub"{" lang=" + chr(34) + "la" + chr(34) if side == "la" else ""}>{inline(it[2])}</p>', proper)
    def cite(self, it, proper): self.body.raw(f'<p class="cite">{esc(it[2])}</p>', proper)

    PROPER_ALL = {"introitus", "lectio", "graduale", "alleluia", "sequentia", "secreta", "communio", "epistola"}
    def is_proper(self, la):
        s = self.sub or self.sec
        if s in self.PROPER_ALL: return True
        if s in ("oratio", "postcommunio"): return self.after
        if s == "evangelium": return self.after
        if s == "offertorium": return self.after
        if s in ("praefatio", "canon"): return self.after
        return False
    def step(self, la):
        """Track where in a mixed section the proper part starts and stops. la = folded Latin of the next pair."""
        s = self.sub or self.sec
        if s in ("oratio", "postcommunio"):
            if la.startswith(("oremus", "flectamus", "lectio")): self.after = True
        elif s == "evangelium":
            if la.startswith(("sequentia", "initium", "passio domini")): self.after = True
            elif la.startswith("per evangelica"): self.after = False
        elif s == "offertorium":
            if self.after is False and self.n_off: self.after = True; self.n_off = 0
            elif la == "oremus": self.n_off = 1
            else: self.after = False
        elif s == "praefatio": self.after = la.startswith(("vere dignum", "per omnia saecula saeculorum vere"))
        elif s == "canon":
            self.after = la.startswith("communicantes et") and not la.startswith("communicantes et memoriam") or la.startswith("hanc igitur") and "quam tibi offerimus pro his" in la
        else: self.after = True

    def run(self):
        self.after, self.n_off = False, 0
        for h, rows in self.rows:
            for k, r in enumerate(rows): self.row(r)
        for rows in self.lowonly:
            for r in rows: self.row(r, low=True)
        return self.body.html()

    def row(self, r, low=False):
        L, E = r
        if any(x[0] == "link" for x in L):
            if self.people:
                sec, self.sec, self.sub = self.sec, "", ""
                self.body.raw(section("Communion of the Faithful"))
                self.body.raw('<p class="note">When Holy Communion is given at this Mass. The 1960 rubrics leave out this second Confiteor and its absolution, but many churches keep them.</p>')
                for p in self.people: self.row([[item(l) for l in c] for c in p])
                self.sec = sec
            return
        # cut both columns at their headings
        def cut(col):
            out = [[None, []]]
            for it in col:
                if it[0] == "head": out.append([it, []])
                else: out[-1][1].append(it)
            return out if out[0][1] else out[1:] or out
        a, b = cut(L), cut(E)
        if len(a) != len(b) or bool(a[0][0]) != bool(b[0][0]):
            if len(a) == len(b) == 1: b[0][0] = b[0][0] or ("head", "", "")
            else:
                la = [x if x[0] != "head" else ("rub", "", x[2]) for x in L]; en = [x if x[0] != "head" else ("rub", "", x[2]) for x in E]
                hl = L[0] if L and L[0][0] == "head" else None; he = E[0] if E and E[0][0] == "head" else None
                a, b = [[hl or he, la[1:] if hl else la]], [[he or ("head", "", "") if hl or he else None, en[1:] if he else en]]
        for (ha, ia), (hb, ib) in zip(a, b):
            if ha or hb:
                ha, hb = ha or ("head", "", ""), hb or ("head", "", "")
                omit = [x for x in ia + ib if x[0] == "rub" and re.match(r"omit\b", x[2])]
                self.after, self.n_off = False, 0
                if omit and not any(x[0] == "text" for x in ia):
                    if self.o.omitted: self.body.raw(f'<p class="note">{esc(ha[2])} is not said today.</p>')
                    continue
                if low: self.body.raw(section("After Low Mass: Leonine Prayers")); self.sec = "leonine"; self.sub = ""
                elif fold(ha[2]) in ("graduale", "alleluia") and self.sec != "oratio": self.gradual(ha, hb, ia, ib); continue
                elif self.sec == "oratio" and fold(ha[2]) in ("lectio", "graduale", "oratio") and not self.rowhead(r, ha):
                    self.sub = {"lectio": "lectio", "graduale": "graduale", "oratio": "oratio"}[fold(ha[2])]
                    self.body.raw(heading(ha[2], hb[2]))
                    if self.sub == "graduale":
                        first = next((fold(x[2]) for x in ia if x[0] == "text"), "")
                        self.slot("alleluia" if first.startswith("alleluia") else "gradual")
                else:
                    self.head(ha[2], hb[2])
            self.segment(ia, ib)
    def rowhead(self, r, ha): return r[0] and r[0][0] is ha

    def segment(self, L, E):
        """Align one run of lines and emit it."""
        def lift(items):        # 'Orémus' then '!Commemoratio S. X': put the heading above the Orémus it belongs to
            out = []
            for x in items:
                if x[0] == "rub" and x[2].startswith("Commemorati") and out and out[-1][0] == "text" and fold(out[-1][2]) in ("oremus", "let us pray"): out.insert(-1, x)
                else: out.append(x)
            return out
        L, E = lift(L), lift(E)
        lt = [k for k, x in enumerate(L) if x[0] == "text"]; et = [k for k, x in enumerate(E) if x[0] == "text"]
        la, en = [L[k] for k in lt], [E[k] for k in et]
        has_en_rub = any(x[0] == "rub" for x in E)
        beads = align_items(la, en)
        pl = pe = 0
        def marks(upto_l, upto_e):
            nonlocal pl, pe
            ml, me = L[pl:upto_l], E[pe:upto_e]; pl, pe = max(pl, upto_l), max(pe, upto_e)
            p = self.after and self.is_proper("")
            rp = p and was        # a rubric that leads into the proper part stays outside it
            cites = [x for x in me if x[0] == "cite"] or [x for x in ml if x[0] == "cite"]
            if self.sec == "praefatio":      # the source names the preface in a rubric of a few words
                me = [("name", "", x[2]) if x[0] == "rub" and re.fullmatch(r"(of (the )?)?[A-Z][\w. ]{2,30}", x[2]) else x for x in me]
            for x in ml:
                if x[0] != "rub": continue
                if re.match(r"Commemorati", x[2]): continue
                if self.o.rubrics == "both" or not has_en_rub and (self.special or p): self.rub(x, "la", rp)
            for x in me if any(x[0] == "cite" for x in me) else me + cites:
                if x[0] == "cite": self.cite(x, p)
                elif x[0] == "name": self.body.raw(f'<p class="rub">Preface: {esc(x[2])}</p>', rp)
                elif x[0] == "rub":
                    if re.match(r"Commemorati", x[2]): self.commem(x[2])
                    else: self.rub(x, "en", rp)
            if not any(re.match(r"Commemorati", x[2]) for x in me):
                for x in ml:
                    if x[0] == "rub" and re.match(r"Commemorati", x[2]): self.commem(x[2])
        for i0, i1, j0, j1 in beads:
            f = fold(" ".join(x[2] for x in la[i0:i1])) if i1 > i0 else None
            was = self.after and self.is_proper("")
            if f is not None: self.step(f)
            marks(lt[i0] if i1 > i0 else pl, et[j0] if j1 > j0 else pe)
            if f is not None: self.landmark(f, la[i0], en[j0] if j1 > j0 else None)
            p = self.is_proper(f)
            if i1 == i0:
                self.body.raw(re.sub("^<p>", '<p lang="en">', para(en[j0], "en")), p); pe = et[j0] + 1; continue
            if j1 == j0:
                self.body.raw(re.sub("^<p>", '<p lang="la">', para(la[i0], "la")), p); pl = lt[i0] + 1
                if size(la[i0][2]) > 30: self.untranslated(la[i0][2], p)
                continue
            if (i1 - i0, j1 - j0) == (1, 1):
                self.pair(la[i0], en[j0], p); pl, pe = lt[i0] + 1, et[j0] + 1; continue
            self.multi(L[lt[i0]:lt[i1 - 1] + 1], E[et[j0]:et[j1 - 1] + 1], p, has_en_rub)
            pl, pe = lt[i1 - 1] + 1, et[j1 - 1] + 1
        was = self.after and self.is_proper("")
        marks(len(L), len(E))

    def untranslated(self, text, p):
        self.gaps.append(text[:60]); self.body.raw('<p class="note">No English translation of this text in the source.</p>', p)
    def same(self, a, b): return size(a[2]) > 30 and fold(a[2]) == fold(b[2])

    def pair(self, a, b, p):
        ta, tb = tagclass(a, "la"), tagclass(b, "en")
        if {ta, tb} == {"v", "r"}: b = (b[0], "℣." if ta == "v" else "℟.", b[2])     # the two columns name the speaker differently
        if self.same(a, b):
            self.body.raw(re.sub("^<p>", '<p lang="la">', para(a, "la")), p)
            self.untranslated(a[2], p); return
        for k, (x, y) in enumerate(split_long(a[2], b[2]) if self.o.split else [(a[2], b[2])]):
            self.body.raw(pair(para((a[0], a[1], x), "la", not k), para((b[0], b[1], y), "en", not k)), p)

    def multi(self, L, E, p, has_en_rub):
        """Unequal lines: one pair holding them all, or aligned pieces if both are plain running text."""
        tl, te = [x for x in L if x[0] == "text"], [x for x in E if x[0] == "text"]
        plain = len(tl) == len([x for x in L]) and len(te) == len([x for x in E]) and not any(x[1] for x in tl[1:] + te[1:])
        joined = " ".join(x[2] for x in tl), " ".join(x[2] for x in te)
        if plain and self.o.split and max(map(size, joined)) >= 420:
            self.pair((tl[0][0], tl[0][1], joined[0]), (te[0][0], te[0][1], joined[1]), p); return
        def half(items, side):
            out = ""
            for x in items:
                if x[0] == "text": out += para(x, side)
                elif x[0] == "cite": out += f'<p class="cite">{esc(x[2])}</p>'
                elif side == "en" or self.o.rubrics == "both" or not has_en_rub: out += f'<p class="rub">{inline(x[2])}</p>'
            return out
        self.body.raw(pair(half(L, "la"), half(E, "en")), p)

    def commem(self, text):
        name = re.sub(r"^Commemorati\w+\s*(of (the )?)?:?\s*", "", text).strip()
        if re.match(r"(pro|of the|for the)?\s*(vivis|defunctis|living|dead)", name, re.I) or re.search(r"living|dead|vivis|defunctis", text, re.I):
            self.subhead(text.strip()); return
        name = clean_title(name)
        if name and name not in self.coms: self.coms.append(name)
        self.body.raw(f'<h3 class="sub">{esc("Commemoration: " + name if name else "Commemoration")}</h3>')
        if self.o.style == "solemn" and not getattr(self, "noted", False):
            self.noted = True
            self.body.raw('<p class="note">Commemorations are said at low Mass; at a sung Mass only the privileged ones are.</p>')

    def landmark(self, f, a, b):
        s = self.sub or self.sec
        if f.startswith("sanctus sanctus sanctus") and "sanctus" not in self.slots and s in ("praefatio", "canon"):
            self.body.raw(section("Sanctus")); self.slot("sanctus"); self.after = False; self.sub = "x"
        elif f.startswith("agnus dei qui tollis") and "agnus" not in self.slots and s not in ("gloria", "leonine", "") and "litani" not in s:
            self.body.raw(section("Agnus Dei")); self.slot("agnus")
        elif s == "epistola" and self.special and "alleluia" not in self.slots and re.fullmatch("alleluia", f):       # Easter Vigil
            self.subhead("Allelúia", "alleluia")
        elif s == "epistola" and self.special and "alleluia" in self.slots and "tract" not in self.slots and f.startswith("laudate dominum omnes gentes"):
            self.subhead("Tractus · Tract", "tract")
        elif s == "conclusio" and "ite" not in self.slots and f.startswith(("ite missa", "benedicamus domino", "requiescant")):
            self.subhead("Dismissal", "ite")

    # --- Gradual, Alleluia, Tract
    TRACT_ONLY = ("beatus vir qui timet", "de necessitatibus meis", "laudate dominum omnes gentes", "qui regis israel intende", "domine exaudi orationem meam et clamor")
    def gradual(self, ha, hb, L, E):
        self.sec, self.sub, self.after = fold(ha[2]), "", True
        def loosen(items, last=r"[.,]?"):
            """Give the 'Alleluia, alleluia' that opens the Alleluia verse its own line when the source tacked it on to the Gradual."""
            out, texts, seen = [], [k for k, x in enumerate(items) if x[0] == "text"], False
            for k, x in enumerate(items):
                m = re.search(r"(?<=[.!?:;”] )(Allel[uú][ij]a), ?(allel[uú][ij]a)[.,:]?$", x[2]) if x[0] == "text" else None
                if m and texts and k != texts[-1] and not seen and fold(ha[2]) == "graduale":
                    seen = True
                    out += [(x[0], x[1], x[2][:m.start()].strip()), ("text", "", x[2][m.start():])]
                else: out.append(x)
            return out
        def tract_at(items):
            """Index of the first line of the Tract."""
            season = re.match("Quad", self.meta.get("week", "")) or self.meta.get("votive", "Hodie") == "C9"
            for k, x in enumerate(items):
                if x[0] == "rub" and re.match(r"Tractus|Tract\b", x[2]): return k
            if not season: return None
            seen = 0
            for k, x in enumerate(items):
                if x[0] == "cite" and seen >= 2 and k + 1 < len(items) and items[k + 1][1] == "": return k
                seen += x[0] == "text"
            return None
        L, E = loosen(L), loosen(E)
        spoken = lambda items: [fold(x[2]) for x in items if x[0] == "text"]
        if len(spoken(E)) > len(spoken(L)):     # a line the translator left in Latin beside its translation
            E = [x for x in E if not (x[0] == "text" and size(x[2]) > 30 and fold(x[2]) in spoken(L))]
        if len(spoken(E)) > 2 and ALLE.match(spoken(E)[0]) and not ALLE.match(spoken(L)[0]) and any(map(ALLE.match, spoken(E)[1:])):
            E = E[1:]       # Easter Sunday: a stray Alleluia above the Gradual, given again in its place
        pure = lambda x: x[0] == "text" and bool(ALLE.match(fold(x[2])) or fold(x[2]).startswith("alleluia alleluia "))
        first = next((fold(x[2]) for x in L if x[0] == "text"), "")
        al = [k for k, x in enumerate(L) if pure(x)]
        if self.sec == "alleluia" or (al and pure(next(x for x in L if x[0] == "text"))):
            self.body.raw(heading(ha[2], hb[2])); self.slot("alleluia"); self.segment(L, E); return
        only = first.startswith(self.TRACT_ONLY) and sum(x[0] == "text" for x in L) in (2, 3, 6) and not al and tract_at(L) is None
        self.body.raw(heading(ha[2], hb[2])); self.slot("tract" if only else "gradual")
        if al:
            ea = [k for k, x in enumerate(E) if pure(x)]
            i = al[0]
            if ea and ea[0] > 0: j = ea[0]
            else:       # English lacks the line: the verse is the last text line
                nl = sum(x[0] == "text" for x in L[i + 1:]); te = [k for k, x in enumerate(E) if x[0] == "text"]
                j = te[-nl] if 0 < nl < len(te) else len(E)
                while j and j < len(E) and E[j - 1][0] != "text": j -= 1
            self.segment(L[:i], E[:j])
            self.subhead("Allelúia", "alleluia"); self.segment(L[i:], E[j:]); return
        i, j = tract_at(L), tract_at(E)
        if i is not None:
            chapter = lambda x: re.findall(r"\d+(?=:)", x[2])[:1] if x[0] == "cite" else None
            t = next((chapter(x) for x in L[i:] if x[0] == "cite"), None); g = next((chapter(x) for x in L[:i] if x[0] == "cite"), None)
            if t and t != g and any(chapter(x) == t for x in E): j = next(k for k, x in enumerate(E) if chapter(x) == t)
            if j and E[j - 1][0] == "rub" and re.match(r"Tract", E[j - 1][2]): j -= 1
            if j is None:
                nl = sum(x[0] == "text" for x in L[i:]); te = [k for k, x in enumerate(E) if x[0] == "text"]
                nl_before = sum(x[0] == "text" for x in L[:i])
                j = te[nl_before] if nl_before < len(te) else len(E)
                while j and j < len(E) and E[j - 1][0] != "text": j -= 1
            self.segment(L[:i], E[:j])
            word = lambda items: items[1:] if items and items[0][0] == "rub" and re.fullmatch(r"Tractus\.?|Tract\.?", items[0][2]) else items
            self.subhead("Tractus · Tract", "tract"); self.segment(word(L[i:]), word(E[j:])); return
        self.segment(L, E)

# ---------------------------------------------------------------- titles, index

ORD = ("First Second Third Fourth Fifth Sixth Seventh Eighth Ninth Tenth Eleventh Twelfth Thirteenth Fourteenth Fifteenth Sixteenth "
       "Seventeenth Eighteenth Nineteenth Twentieth Twenty-first Twenty-second Twenty-third Twenty-fourth").split()
ROMAN = {r: i for i, r in enumerate("I II III IV V VI VII VIII IX X XI XII XIII XIV XV XVI XVII XVIII XIX XX XXI XXII XXIII XXIV".split(), 1)}
DAYS = {"secunda": "Monday", "tertia": "Tuesday", "quarta": "Wednesday", "quinta": "Thursday", "sexta": "Friday",
        "ii": "Monday", "iii": "Tuesday", "iv": "Wednesday", "v": "Thursday", "vi": "Friday"}
DAYNUM = "prima secunda tertia quarta quinta sexta septima octava nona decima undecima duodecima tertiadecima".split()

def clean_title(rank):
    """'Title;;Duplex;;3' -> 'Title', without the breviary's week of the month ('IV. Octobris')."""
    t = re.split(r";", rank.strip())[0].strip()
    t = re.sub(r"\s+[IV]+\.\s+(?:of\s+)?(?:August|September|October|November|Augusti|Septembris|Octobris|Novembris)\w*$", "", t)
    return re.sub(r"\s+", " ", t)

def english_by_rule(la):
    """English names for plain Sundays, ferias and numbered January days only; None for anything else."""
    f = fold(la)
    m = re.fullmatch(r"dominica ([ivx]+) (post pentecosten|post epiphaniam|post pascha|in quadragesima|adventus)", f)
    if m and m[1].upper() in ROMAN:
        w = {"post pentecosten": "after Pentecost", "post epiphaniam": "after Epiphany", "post pascha": "after Easter",
             "in quadragesima": "of Lent", "adventus": "of Advent"}[m[2]]
        return f"{ORD[ROMAN[m[1].upper()] - 1]} Sunday {w}"
    m = re.fullmatch(r"feria (\w+) infra hebdomadam ([ivx]+) (post octavam pentecostes|post epiphaniam|post octavam paschae|in quadragesima|adventus)", f)
    if m and m[1] in DAYS and m[2].upper() in ROMAN:
        w = {"post octavam pentecostes": "after Pentecost", "post epiphaniam": "after Epiphany", "post octavam paschae": "after Easter",
             "in quadragesima": "of Lent", "adventus": "of Advent"}[m[3]]
        return f"{DAYS[m[1]]} in the {ORD[ROMAN[m[2].upper()] - 1]} Week {w}"
    m = re.fullmatch(r"die (\w+) ianuarii", f)
    if m and m[1] in DAYNUM: return f"January {DAYNUM.index(m[1]) + 1}"
    return None

def english(la, en):
    en = clean_title(en)
    if en and fold(en) != fold(la): return en
    return english_by_rule(la)

COLORS = {"purple": "violet", "blue": "white", "": "white", "grey": "black", "deeppink": "rose", "black": "white", "red": "red", "green": "green"}

def color(page, la):
    m = re.search(r'<P ALIGN="CENTER"><FONT\s*(?:COLOR="(\w+)")?\s*>', page)
    c = COLORS[(m[1] or "") if m else ""]
    if fold(la) == "feria secunda in rogationibus": c = "white"     # the source gives the Sunday's Mass, not the Rogation Mass
    return c

def rank_name(page):
    m = re.search(r'color:maroon;">([^<]*)<', page)
    m = m and re.search(r"\b(IV|III|II|I)\. classis", m[1])
    return f"{m[1]} class" if m else None

def season(date, week):
    if week.startswith("Adv"): return "Advent"
    if week.startswith("Nat") or (date.month == 1 and date.day <= 13): return "Christmastide"
    if week.startswith("Epi"): return "Time after Epiphany"
    if week.startswith("Quadp"): return "Lent" if week == "Quadp3" and 3 <= date.isoweekday() <= 6 else "Septuagesima"
    if week.startswith(("Quad5", "Quad6")): return "Passiontide"
    if week.startswith("Quad"): return "Lent"
    if week.startswith("Pasc"): return "Eastertide"
    return "Time after Pentecost"

LABELS = {"missa prima": "First Mass (Midnight)", "missa secunda": "Second Mass (Dawn)", "missa tertia": "Third Mass (Day)",
          "forma longior": "Long form", "forma brevior": "Short form", "de missa chrismatis": "Chrism Mass",
          "missa in coena domini": "Evening Mass of the Lord's Supper", "1": "First Mass", "2": "Second Mass", "3": "Third Mass"}

def alternatives(meta):
    found = re.findall(r"name='missanumber' value='\d+'>([^<]*)<", meta["alts"])
    return [LABELS.get(fold(x), x.strip()) for x in found]

def day_title(la):
    """The day's own name, for days with several Masses."""
    f = fold(la)
    if f.startswith("in nativitate domini"): return "In Nativitate Domini", "Christmas Day"
    if f.startswith("in commemoratione omnium fidelium defunctorum"): return "In Commemoratione Omnium Fidelium Defunctorum", "All Souls' Day"
    if f in ("de missa chrismatis", "feria quinta in coena domini", "missa in coena domini"): return "Feria Quinta in Cœna Domini", "Holy Thursday"
    return None

# ---------------------------------------------------------------- what the source leaves out

NOTES = {
    "in purificatione beatae mariae virginis": "The blessing of candles and procession come first; Mass follows at the Introit (the prayers at the foot of the altar are omitted after the procession).",
    "feria iv cinerum": "The blessing and giving of ashes come first; Mass follows at the Introit.",
}

def note_for(la, body):
    out = []
    if re.search(r'<span class="r">\w\.</span>', body) and re.search(r"P[áa]ssio D[óo]mini", body):
        out.append("In the Passion: C. narrator, I. or J. Christ, S. other speakers.")
    return out

MANY_GAPS = '<p class="note">Most of the proper texts of this Mass have no English translation in the source; they are given in Latin alone.</p>\n'

# ---------------------------------------------------------------- one Mass

RED_SPOKEN = r"Communicating, and keeping|Sprung from a royal line"      # single lines wholly red by mistake
def unred(cell):
    """Some English cells never close a red tag, so spoken text after it looks like rubrics. Give it back its plain style, up to the next normal line."""
    on = False
    for k, l in enumerate(cell):
        whole = "".join(t for _, t in l).strip()
        if any(s == "t" for s, _ in l): on = False; continue
        drop = len(l) > 1 and l[0][0] == "big" and l[1][0] == "red" and re.match(r"[a-z]", l[1][1])
        m = re.match(r"([PS℣℟]\.)\s+(.*)", whole) if {s for s, _ in l} == {"red"} else None
        if whole.startswith(("genuflects toward the Paschal candle", "Withdrawing it yet again")): cell[k] = [("red", whole)]; continue
        if re.match(RED_SPOKEN, whole): cell[k] = [(s if s == "par" else "t", t) for s, t in l]; continue
        if drop or m: on = True
        if not on or whole.startswith("Commemorat") or CITE.match(whole) and len(whole) < 60 or any(s in ("big", "link") for s, _ in l) and not drop: continue
        cell[k] = [("red", m[1]), ("t", " " + m[2])] if m else [("t", whole)]

def fix_rows(rows):
    """Repair one slip of the source: the English line 'per Dominum' left untranslated. The same page has the translation."""
    flat = [c for r in rows if len(r) == 2 for c in [r[1]]]
    end = next((c[k:k + 2] for c in flat for k, l in enumerate(c) if "".join(t for _, t in l).startswith("Through Jesus Christ, thy Son our Lord, Who") and k + 1 < len(c)), None)
    for c in flat:
        for k, l in enumerate(c):
            if end and "".join(t for _, t in l).strip() == "per Dominum": c[k:k + 1] = end; break
        unred(c)
    return rows

def build_one(o, date, number, votive="Hodie", title=None, people=None):
    page, meta = run_mass(o.do, date, o.version, 1, number, votive)
    lowpage, _ = run_mass(o.do, date, o.version, 0, number, votive)
    if meta["error"]: raise RuntimeError(f"{date} {number}: {meta['error']}")
    rows, low = fix_rows(parse_page(page)), fix_rows(parse_page(lowpage))
    m = Mass(rows, low, people, meta, o)
    body = m.run()
    return page, lowpage, meta, m, body

def mass_file(o, date, number, count, label):
    page, _, meta, m, body = build_one(o, date, number, people=o.people)
    la = clean_title(meta["la"]); en = english(la, meta["en"])
    if meta["votive"] == "Defunct": en = "All Souls' Day"
    dt_ = day_title(la)
    if count > 1 and dt_: la, en = dt_
    sub = ", ".join(x for x in (en if en else None, f"{date.day} {date:%B %Y}") if x)
    head = f'<h1 class="title">{esc(la)}</h1>\n<p class="subtitle">{esc(sub)}{esc(" - " + label) if label and count > 1 else ""}</p>\n'
    for n in ([NOTES[fold(la)]] if fold(la) in NOTES else []) + note_for(la, body): head += f'<p class="note">{esc(n)}</p>\n'
    if len(m.gaps) > 5: head += MANY_GAPS
    rel = f"mass/{date:%Y-%m}/{date}-{number}.epub"
    write_epub(os.path.join(o.out, "missal", rel), f"{en or la}, {date}" + (f" ({label})" if count > 1 else ""), head + body, f"missal-mass-{date}-{number}", author="Divinum Officium")
    info = {"title": la, "title_en": en, "rank": rank_name(page), "color": color(page, la), "season": season(date, meta["week"]), "commemorations": m.coms or None}
    return rel, {k: v for k, v in info.items() if v}, alternatives(meta), {"slots": m.slots, "gaps": m.gaps}

def build_day(a):
    o, date = a
    rel, info, alts, extra = mass_file(o, date, 1, 1, "")
    masses = [{"id": "1", "label": "Mass", "file": rel}]; report = {"1": extra}
    if len(alts) > 1:
        masses = []
        for n, label in enumerate(alts, 1):
            rel, i, _, extra = mass_file(o, date, n, len(alts), label)
            if n == 1: info = i
            masses.append({"id": str(n), "label": label, "file": rel}); report[str(n)] = extra
        if alts[0] == "Chrism Mass": masses.reverse()      # the evening Mass is the one the people attend
    elif fold(info["title"]).startswith("feria sexta in passione"): masses[0]["label"] = "Solemn Liturgical Action"
    elif fold(info["title"]) == "sabbato sancto": masses[0]["label"] = "Easter Vigil"
    return str(date), {**info, "masses": masses}, report

# votive id, label, date whose season the text suits (an ordinary green weekday)
EXTRAS = [("requiem", "Requiem Mass (daily Mass for the dead)", "C9"),
          ("our-lady", "Our Lady: Salve, sancta Parens", "C11"),
          ("st-joseph", "St Joseph: Adjutor (Wednesday votive)", "V4"),
          ("passion", "Passion of Our Lord: Humiliavit (Friday votive)", "V6"),
          ("propagation-of-the-faith", "For the Propagation of the Faith", "Propaganda")]
EXTRA_DAY = dt.date(2027, 7, 6)

def build_extra(a):
    o, (vid, label, code) = a
    page, _, meta, m, body = build_one(o, EXTRA_DAY, 1, code, people=o.people)
    note = "" if vid == "requiem" else '<p class="note">Text for the time after Pentecost. In Septuagesima, Lent and Eastertide the Gradual, Tract or Alleluia differ.</p>\n'
    if vid == "our-lady": note += '<p class="note">The source prints the Gloria and the Creed as on a feast. At an ordinary votive Mass the Creed is not said, and the Gloria only on a Saturday.</p>\n'
    if len(m.gaps) > 5: note += MANY_GAPS
    head = f'<h1 class="title">{esc(label)}</h1>\n<p class="subtitle">{esc(clean_title(meta["la"]))}</p>\n{note}'
    rel = f"mass/extra/{vid}.epub"
    write_epub(os.path.join(o.out, "missal", rel), label, head + body, f"missal-mass-extra-{vid}", author="Divinum Officium")
    return {"id": vid, "label": label, "file": rel}, {"slots": m.slots, "gaps": m.gaps}

def people_rows(do, version):
    page, _ = run_do(do, "mpopup.pl", popup="Communio", rubrics=1, lang1="Latin", lang2="English", version=version)
    return parse_page(page)

def parser():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--from", dest="frm", default="2026-12-23"); ap.add_argument("--to", default="2027-12-31")
    ap.add_argument("--out", default="out"); ap.add_argument("--do", default=os.path.expanduser("~/divinum-officium"))
    ap.add_argument("--version", default="Rubrics 1960 - 1960")
    ap.add_argument("--style", choices=["solemn", "low"], default="solemn",
                    help="solemn: Asperges, incense, deacon's Gospel, pax, plus the commemorations of low Mass; low: low Mass only")
    ap.add_argument("--no-leonine", dest="leonine", action="store_false", help="leave out the prayers after low Mass")
    ap.add_argument("--rubrics", choices=["en", "both", "none"], default="en")
    ap.add_argument("--no-split", dest="split", action="store_false", help="keep long paragraphs whole")
    ap.add_argument("--no-omitted", dest="omitted", action="store_false", help="do not say that the Gloria or Creed is left out")
    ap.add_argument("--no-extras", dest="extras", action="store_false")
    ap.add_argument("--jobs", type=int, default=2); ap.add_argument("--report", help="write a JSON report of slots and untranslated texts")
    return ap

def main():
    o = parser().parse_args()
    o.out, o.do = os.path.abspath(o.out), os.path.abspath(o.do)
    o.people = people_rows(o.do, o.version)
    a, b = dt.date.fromisoformat(o.frm), dt.date.fromisoformat(o.to)
    days = [a + dt.timedelta(i) for i in range((b - a).days + 1)]
    from concurrent.futures import ProcessPoolExecutor
    with ProcessPoolExecutor(o.jobs) as ex:
        res = list(ex.map(build_day, [(o, d) for d in days], chunksize=4))
        extras = list(ex.map(build_extra, [(o, e) for e in EXTRAS])) if o.extras else []
    stamp = subprocess.run(["git", "-C", o.do, "log", "-1", "--format=%cs %h"], capture_output=True, text=True).stdout.strip()
    index = {"schema": 1, "version": o.version, "from": o.frm, "to": o.to, "generated": "Divinum Officium " + stamp,
             "days": {d: i for d, i, _ in res}, "extras": [e for e, _ in extras]}
    p = os.path.join(o.out, "missal/index/mass.json"); os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p + ".tmp", "w", encoding="utf-8") as f: json.dump(index, f, ensure_ascii=False, indent=1, sort_keys=True)
    os.replace(p + ".tmp", p)
    if o.report:
        with open(o.report, "w", encoding="utf-8") as f: json.dump({**{d: r for d, _, r in res}, **{e["id"]: r for e, r in extras}}, f, ensure_ascii=False, indent=1)
    print(f"{sum(len(i['masses']) for _, i, _ in res)} Masses on {len(res)} days, {len(extras)} extras")

if __name__ == "__main__": main()
