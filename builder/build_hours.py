#!/usr/bin/env python3
"""Divine Office: one EPUB per hour + index/hours.json, from Divinum Officium's officium.pl.

  build_hours.py --from D --to D --out DIR --do PATH [--version V] [--priest] [--workers 2]

DIR is the `missal` data folder. Each hour is requested on its own, so the program itself decides
the concurrence: Vespers and Compline are already those of the following day when its first Vespers
are said, and each book carries the title of the office it contains.
"""
import argparse, datetime, html, json, os, re, subprocess, sys
from concurrent.futures import ProcessPoolExecutor
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import esc, pair, section, write_epub

# id, label, Latin label, program's name, suggested from (local time)
HOURS = [("matins", "Matins", "Matutinum", "Matutinum", "00:00"), ("lauds", "Lauds", "Laudes", "Laudes", "06:00"),
         ("prime", "Prime", "Prima", "Prima", "07:30"), ("terce", "Terce", "Tertia", "Tertia", "09:00"),
         ("sext", "Sext", "Sexta", "Sexta", "12:00"), ("none", "None", "Nona", "Nona", "15:00"),
         ("vespers", "Vespers", "Vesperæ", "Vesperae", "17:00"), ("compline", "Compline", "Completorium", "Completorium", "20:30")]
CSS = "span.n { font-style: normal; }\np.st { margin-bottom: 0.1em; page-break-inside: avoid; }\n"

# English section names; the source's own English is used for everything not listed.
SECTIONS = {
    "Incipit": "Opening", "Hymnus": "Hymn", "Oratio": "Collect", "Conclusio": "Conclusion", "Invitatorium": "Invitatory",
    "Capitulum Responsorium Versus": "Chapter and Responsory", "Capitulum Hymnus Versus": "Chapter",
    "Lectio brevis": "Short Lesson", "Canticum: Benedictus": "Canticle: Benedictus",
    "Canticum: Magnificat": "Canticle: Magnificat", "Canticum: Nunc dimittis": "Canticle: Nunc dimittis",
    "Antiphona finalis B.M.V.": "Final Antiphon of Our Lady", "Versus (In loco Capituli)": "Verse",
    "Martyrologium": "Martyrology", "De Officio Capituli": "Office of the Chapter",
    "Preces Feriales": "Ferial Prayers (Preces)", "Conclusio specialis": "Conclusion",
}
RUBRICS = re.compile(r"^(Secreto|Aliquantulum altius|Et sub silentio concluditur|Sequens stropha|Prima stropha|"
                     r"Qui vero solemni|Cum solemnis vigili|Reliqua omittuntur|Completorium singulare)")
PSALM = re.compile(r"^(?:Psalmus \d|Canticum |Symbolum )")


class SourceError(Exception):
    pass


# ---------------------------------------------------------------- source
def run(do, params):
    cgi = os.path.join(do, "web", "cgi-bin", "horas")
    env = {k: v for k, v in os.environ.items() if not k.startswith(("HTTP_", "REQUEST_", "QUERY_"))}
    r = subprocess.run(["perl", "officium.pl", "&".join(f"{k}={v}" for k, v in params.items())],
                       cwd=cgi, env=env, capture_output=True)
    if r.returncode:
        raise SourceError(f"{params}: exit {r.returncode}: {r.stderr[-400:]!r}")
    return r.stdout.decode("utf-8")


def fetch(do, date, command, version, priest=False, lang1="Latin"):
    p = {"version": version, "command": command, "date": date.strftime("%m-%d-%Y"),
         "lang1": lang1, "lang2": "English", "content": "1"}
    if priest:
        p["priest"] = "yes"
    return run(do, p)


def text_of(s):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", s))).strip()


def parse_head(raw):
    """(title, rank, [notes]) from the day heading."""
    h = raw.split("\n\n", 1)[1].split("<H2", 1)[0]
    title, _, rest = h.partition("&emsp;")
    first, *notes = re.split(r"<br\s*/?>", rest)
    if not text_of(title):
        raise SourceError("no title in heading: " + h[:300])
    return text_of(title), text_of(first), [text_of(n) for n in notes if text_of(n)]


def rows(raw):
    """[(latin cell, english cell)] of the hour, UI bits removed."""
    raw = raw.replace(" s/$/~/<", "<")      # editing leftover in the source's English 9 November lesson
    m = re.search(r"<TABLE[^>]*>(.*)</TABLE>", raw, re.S)
    if not m:
        raise SourceError("no text table")
    out = []
    for r in re.findall(r"<TR>(.*?)</TR>", m[1], re.S):
        c = [re.sub(r"<DIV ALIGN='right'>.*?</DIV>\s*", "", x, flags=re.S)
             for x in re.findall(r"<TD[^>]*>(.*?)</TD>", r, re.S)]
        if len(c) != 2:
            raise SourceError(f"row with {len(c)} cells")
        out.append(tuple(c))
    return out


# ---------------------------------------------------------------- inline markup
TAG = re.compile(r"<[^>]+>")
RED = "<FONT COLOR=\"red\"><I>"


def inline(s):
    """Source inline markup -> our XHTML. Unknown tags raise, so nothing slips through unseen."""
    out, stack, pos = [], [], 0
    def text(t):
        out.append(esc(html.unescape(t)))
    for m in TAG.finditer(s):
        text(s[pos:m.start()]); pos = m.end(); t = m[0]
        if t in ("<B>", "</B>"):
            continue
        if t.startswith("<A "):
            stack.append(""); continue
        if t == "</A>":
            stack.pop(); continue
        if t == "<I>":            # inside FONT: initials and prefixes are styled by the FONT itself
            stack.append("</i>" if stack and stack[-1] == "mute" else "")
            out.append("<i>" if stack[-1] else ""); continue
        if t == "</I>":
            out.append(stack.pop()); continue
        if t == "<FONT >":        # elided vowel in a hymn
            stack.append("mute"); continue
        if t in ("<FONT SIZE='1' COLOR=\"red\">", "<FONT COLOR=\"red\">", "<FONT SIZE='-1' >"):
            stack.append("</span>"); out.append('<span class="r">'); continue
        if t in ("<FONT SIZE='+1' COLOR=\"red\">", "<FONT SIZE='+2' COLOR=\"red\">",
                 "<span style='color:red; font-size:1.25em'>"):
            stack.append(""); continue
        if t == "<span class='nigra'>":
            stack.append("</span>"); out.append('<span class="n">'); continue
        if t in ("</FONT>", "</span>"):
            e = stack.pop(); out.append("" if e == "mute" else e); continue
        raise SourceError("unknown tag " + t)
    text(s[pos:])
    if stack:
        raise SourceError("unbalanced markup: " + s[:200])
    return re.sub(r"[ \t\n]+", " ", "".join(out)).strip()


# ---------------------------------------------------------------- lines -> units
# A unit is (kind, xhtml); equal kinds on both sides are paired one to one.
def classify(line):
    """One source line -> (kind, plain title or None, xhtml or None)"""
    m = re.match(r"<FONT SIZE='\+1' COLOR=\"red\"><B><I>([^<]{3,})</I></B></FONT>", line)
    if m:
        return "head", html.unescape(m[1]).strip(), None
    m = re.match(r"<FONT SIZE='-1' >[^<]*\{(?:omittitur|omit)\}[^<]*</FONT>$", line)
    if m:
        return "omit", None, None
    if line.startswith(RED):
        t = text_of(line)
        red = html.unescape(TAG.sub("", line[len(RED):].split("</I></FONT>", 1)[0])).strip()
        if red in ("℣.", "℟.", "℟.br.", "Ant.") or re.match(r"(Benedicti?on?|Benedictio|Absolutio|Absolution)\.$", red):
            return {"℣.": "V", "℟.": "R", "℟.br.": "RB", "Ant.": "A"}.get(red, "BEN"), None, f"<p>{inline(line)}</p>"
        return "red", re.sub(r"\s*\[\d+\]$", "", t), None
    m = re.match(r"<FONT SIZE='1' COLOR=\"red\">(\d+):(\d+\w?)</FONT>(.*)$", line)
    if m:                         # psalm verse: the psalm number is in the heading
        return "v", None, f'<p><span class="r">{m[2]}</span> {inline(m[3])}</p>'
    if re.match(r"<FONT SIZE='1' COLOR=\"red\">(?:(?!</FONT>).)*</FONT>\.?$", line):
        return "rub", None, f'<p class="rub">{re.sub(r"^<span class=.r.>(.*)</span>([.]?)$", r"\1\2", inline(line))}</p>'
    return "p", None, f"<p>{inline(line)}</p>"


def lines(cell):
    c = re.sub(r"(</FONT>) ?\n<br/>", r"\1<br/>", cell)       # heading line ends with an extra newline
    c = re.sub(r"<br\s*/?>", "\x00", c).replace("\n", " ")
    return [l.strip() for l in c.split("\x00")]


def parse_cell(cell):
    """[(kind, title, xhtml)], '' lines kept as 'gap'"""
    out = []
    for l in lines(cell):
        if not text_of(l):
            if l and TAG.sub("", l).strip():
                raise SourceError("lost text " + l)
            out.append(("gap", None, None))
        else:
            out.append(classify(l))
    while out and out[-1][0] == "gap":
        out.pop()
    return out


def verses(units):
    """In hymns and the final antiphon, join the lines of each stanza into one unit."""
    out, on, buf = [], False, []
    def flush():
        if buf:
            out.append(("st", None, '<p class="st">' + "<br/>".join(b[3:-4] for b in buf) + "</p>")); buf.clear()
    for k, t, x in units:
        if k == "p" and on:
            buf.append(x); continue
        flush()
        if k in ("head", "red"):
            on = bool(re.match(r"Hymnu?s?$|Antiphona finalis|Final Antiphon", t))
        elif k not in ("gap", "rub"):
            on = False
        out.append((k, t, x))
    flush()
    return [u for u in out if u[0] != "gap"]


def para(cls, x):
    return re.sub(r"^<p", f'<p class="{cls}"', x) if cls else x


def emit(la, en):
    """A pair, or one plain paragraph when the source has no translation (falls back to Latin)."""
    if la == en:
        return re.sub(r"<p(?=[ >])", '<p lang="la"', la) + "\n"
    if not la or not en:
        return re.sub(r"<p(?=[ >])", f'<p lang="{"la" if la else "en"}"', la or en) + "\n"
    return pair(la, en)


def titled(k, t, x, rub):
    if x is not None:
        return x
    return f'<p class="{"rub" if rub else "cite"}">{esc(t)}</p>'


def heading_for(kind, la, en, next_verse):
    """English heading for a title line, or None when it is a citation or rubric."""
    if kind == "head":
        m = re.match(r"Lectio (\d+)$", la)
        if m:
            return f"Lesson {m[1]}"
        return SECTIONS.get(la, en)
    if PSALM.match(la):
        m = re.match(r"Psalmus (.+)$", la)
        name = f"Psalm {m[1]}" if m else en
        return f"{name} · {next_verse}" if m and next_verse else name
    if la in ("Hymnus", "Te Deum") or la.startswith("Conclusio specialis"):
        return SECTIONS.get(la, en)
    if la.startswith("Nocturnus "):
        return en
    if la.startswith("Commemoratio "):
        return en
    return None


SMALL = set("a ab ad cum de et ex in non per quia quóniam super ut meum tuum".split())


def incipit(units, i):
    """First words of the psalm, from its first verse, not ending on a preposition or the like."""
    for k, _, x in units[i + 1:]:
        if k == "v":
            t = text_of(re.sub(r'<span class="r">.*?</span>', "", x))
            segs = [g.split() for g in re.split(r"[,:;*.?!†‡]", t) if g.strip()]
            w = segs[0][:5]
            if len(w) == 1 and len(segs) > 1:
                return f"{w[0]}, {' '.join(segs[1][:3])}"
            while len(w) > 2 and w[-1].lower() in SMALL and len(w) < len(segs[0]):
                w.pop()
            return " ".join(w)
        if k not in ("rub", "red"):
            return None


def drop_heads(units):
    return [u for u in units if u[0] != "omit"]


def same_entries(la, en):
    """Do the two martyrologies have the same entries? Same number, and no entry of wildly different length."""
    if [u[0] for u in la] != [u[0] for u in en]:
        return False
    return all(0.45 < len(text_of(b[2])) / len(text_of(a[2])) < 2.3
               for a, b in zip(la[2:], en[2:]) if a[0] == "p")


def render_cell(la_cell, en_cell):
    la, en = drop_heads(verses(parse_cell(la_cell))), drop_heads(verses(parse_cell(en_cell)))
    martyr = bool(la) and la[0][1] == "Martyrologium"
    if martyr and len(en) > 2 and text_of(en[2][2] or "").startswith("Upon the same "):
        # the English has an extra introductory line, which belongs with the date
        en[1:3] = [(en[1][0], None, en[1][2] + en[2][2])]
    kl, ke = [u[0] for u in la], [u[0] for u in en]
    # align equal kinds from both ends; whatever does not match in between stays one block
    a = 0
    while a < min(len(kl), len(ke)) and kl[a] == ke[a]:
        a += 1
    if a == len(kl) == len(ke):
        z = 0
    else:
        z = 0
        while z < min(len(kl), len(ke)) - a and kl[-1 - z] == ke[-1 - z]:
            z += 1
    if martyr and not same_entries(la, en):
        a, z = min(a, 2), 0       # entries are split differently: only heading, date and ending line up
        while kl[-1 - z] == ke[-1 - z] != "p":
            z += 1
    done = a == len(kl) == len(ke)
    if not done and (a == len(la) - z or a == len(en) - z):
        # one side has nothing here: take in a neighbour, so that no pair has an empty half
        if a and (kl[a - 1] != "head" or not z):
            a -= 1
        elif z:
            z -= 1
    out = []
    has_psalm = any(k == "red" and PSALM.match(t) for k, t, _ in la)
    canticle = bool(la) and la[0][0] == "head" and la[0][1].startswith("Canticum")
    pend = None                   # index in out where a run of antiphons began

    def one(i, j):
        nonlocal pend
        (k, tl, xl), (_, te, xe) = la[i], en[j]
        if k in ("head", "red"):
            h = None
            if not (canticle and k == "red" and PSALM.match(tl)):
                h = heading_for(k, tl, te, incipit(la, i))
            if k == "head" and tl in ("Psalmi", "Psalmi cum lectionibus") and has_psalm:
                pend = None; return
            if h:
                if k == "red" and PSALM.match(tl) and pend is not None:
                    out.insert(pend, section(h))         # heading goes above its antiphon
                else:
                    out.append(section(h))
                pend = None; return
            rub = bool(RUBRICS.match(tl))
            out.append(emit(titled(k, tl, xl, rub), titled(k, te, xe, rub))); pend = None; return
        if k == "A" and pend is None:
            pend = len(out)
        elif k != "A":
            pend = None
        out.append(emit(xl, xe))

    for i in range(a):
        one(i, i)
    if not done:
        bl, be = la[a:len(la) - z], en[a:len(en) - z]
        for t in [u[1] for u in bl if u[0] == "head"]:
            raise SourceError(f"heading {t!r} inside an unaligned block")
        out.append(emit("".join(titled(k, t, x, bool(t and RUBRICS.match(t))) for k, t, x in bl),
                        "".join(titled(k, t, x, bool(t and RUBRICS.match(t))) for k, t, x in be)))
        pend = None
        for n in range(z, 0, -1):
            one(len(la) - n, len(en) - n)
    return "".join(out)


def render(raw, label, label_la, title_en):
    title, rank, notes = parse_head(raw)
    b = [f'<h1 class="title">{esc(label)} · {esc(label_la)}</h1>\n', f'<p class="subtitle">{esc(title)}']
    if title_en:
        b.append(f"<br/>{esc(title_en)}")
    b.append("</p>\n")
    if rank or notes:
        b.append(f'<p class="note" style="text-align:center">{esc(" · ".join([rank] * bool(rank) + notes))}</p>\n')
    b += [render_cell(l, e) for l, e in rows(raw)]
    return "".join(b)


# ---------------------------------------------------------------- driver
def english_title(do, date, command, version, latin):
    t = parse_head(fetch(do, date, command, version, lang1="English").rstrip() + "\n")[0]
    # the English files leave many day titles in Latin, with only the spelling or the month changed
    return None if t == latin or re.match(r"(Feria|Dominica|Sabbato|Die) ", t) else t


def build_day(job):
    do, date, version, priest, out = job
    iso = date.isoformat()
    title = parse_head(fetch(do, date, "kalendar", version))[0]
    title_en = english_title(do, date, "kalendar", version, title)
    seen = {title: title_en}
    files = {}
    for hid, label, label_la, name, _ in HOURS:
        try:
            raw = fetch(do, date, "pray" + name, version, priest)
            own = parse_head(raw)[0]
            if own not in seen:
                seen[own] = english_title(do, date, "pray" + name, version, own)
            body = render(raw, label, label_la, seen[own])
            if body.count('class="sec"') < 2:
                raise SourceError("hour looks empty")
        except SourceError as e:
            raise RuntimeError(f"{iso} {hid}: {e}") from None
        rel = f"hours/{iso[:7]}/{iso}-{hid}.epub"
        write_epub(os.path.join(out, rel), f"{label}, {iso}: {own}", body, f"missal-hours-{iso}-{hid}",
                   author="Divinum Officium", extra_css=CSS)
        files[hid] = rel
    d = {"title": title, "files": files}
    if title_en:
        d["title_en"] = title_en
    return iso, d


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    D = datetime.date.fromisoformat
    ap.add_argument("--from", dest="start", type=D, default=D("2026-12-23"))
    ap.add_argument("--to", dest="end", type=D, default=D("2027-12-31"))
    ap.add_argument("--out", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "out", "missal"))
    ap.add_argument("--do", default=os.path.expanduser("~/divinum-officium"))
    ap.add_argument("--version", default="Rubrics 1960 - 1960")
    ap.add_argument("--priest", action="store_true", help='"Dominus vobiscum" for a priest or deacon')
    ap.add_argument("--workers", type=int, default=2)
    a = ap.parse_args()
    days = [a.start + datetime.timedelta(n) for n in range((a.end - a.start).days + 1)]
    if not days:
        ap.error("--to is before --from")
    jobs = [(a.do, d, a.version, a.priest, a.out) for d in days]
    with ProcessPoolExecutor(a.workers) as ex:
        res = dict(ex.map(build_day, jobs, chunksize=4))
    idx = {"schema": 1, "version": a.version, "from": a.start.isoformat(), "to": a.end.isoformat(),
           "generated": datetime.date.today().isoformat(),
           "hours": [{"id": h, "label": l, "label_la": la, "start": s} for h, l, la, _, s in HOURS],
           "days": {k: res[k] for k in sorted(res)}}
    p = os.path.join(a.out, "index", "hours.json")
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p + ".tmp", "w", encoding="utf-8") as f:
        json.dump(idx, f, ensure_ascii=False, indent=0, separators=(",", ":"))
    os.replace(p + ".tmp", p)
    print(f"{len(days)} days, {len(days) * len(HOURS)} hours -> {a.out}")


if __name__ == "__main__":
    main()
