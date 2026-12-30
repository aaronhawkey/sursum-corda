"""Synthetic pages with the markup of the bishops' site (see STRUCTURE.md). The text is made up."""
import datetime

COPY = ("<p>Lectionary for Mass for Use in the Dioceses of the United States, second typical edition, "
        "Copyright &copy; 2001 Example Confraternity. TEST FIXTURE, not real readings.</p>")

def code(d): return d.strftime("%m%d%y")
def long(d): return f"{d:%B} {d.day}, {d.year}"

def pager(d):
    a, b = d - datetime.timedelta(1), d + datetime.timedelta(1)
    return (f'<div class="wr-block b-pager readings no-container"><div class="container"><ul class="pager">'
            f'<li><a class="prev" href="/bible/readings/{code(a)}.cfm">{long(a)}</a></li>'
            f'<li class="current"><time datetime="{d.isoformat()}">{long(d)}</time></li>'
            f'<li><a class="next" href="/bible/readings/{code(b)}.cfm">{long(b)}</a></li></ul></div></div>')

BUTTONS = ('<div class="b-button-container to-center wr-block"><div class="container"><ul><li class="item">'
           '<a class="btn" href="/podcasts/audio/x">LISTEN PODCAST</a></li><li class="item">'
           '<a class="btn" href="/readings/calendar">View Calendar</a></li></ul></div></div>')

def sec(name, cite, body, nolink=False):
    a = (f'<a href="https://bible.usccb.org/bible/x/3?2 ">{cite} </a>' if not nolink
         else '<a href="https://bible.usccb.orgroute?<nolink> "></a>')
    return (f'<header class="content-header"><h3 class="name">{name} </h3>'
            f'<p class="address"> {a} </p></header>{body}')

def nested(links):
    return ('<div class="b-note wr-block bg-white"><div class="container"><ul class="nested">'
            + "".join(f'<li>Readings for the <a class="item" href="https://bible.usccb.org/bible/readings/{n}.cfm">{t}</a></li>'
                      for n, t in links) + '</ul></div></div>')

def page(d, title, lect, body="", before="", after="", index=()):
    idx = "".join(f'<p><a href="https://bible.usccb.org/bible/readings/{n}.cfm">{t}</a></p>' for n, t in index)
    if idx: idx = f'<div class="wr-block b-lectionary padding-bottom-xs"><div class="container"><div class="innerblock">{idx}</div></div></div>'
    if body: body = f'<div class="wr-block b-verse bg-white"><div class="container"><div class="row"><div class="innerblock">{body}</div></div></div></div>'
    plain = title.replace("<br>", "")
    return (f'<!DOCTYPE html><html lang="en"><head><title>{plain} | USCCB</title><script>if (1<2) document.write("<h3>Reading 9</h3>")</script></head>'
            f'<body><header class="top"><nav><ul><li><a href="/x">About</a></li></ul></nav></header><main id="main-content">'
            f'<h1 class="title-page">Daily Readings</h1>{pager(d)}{before}{BUTTONS}'
            f'<div class="wr-block b-lectionary"><div class="container"><div class="innerblock"><h2>{title} </h2><p>Lectionary: {lect}</p></div></div></div>'
            f'{idx}{body}{after}{BUTTONS}<div class="b-note wr-block small"><div class="innerblock">{COPY}</div></div>'
            f'<div class="wr-block b-signup" id="subscribe"><h2>Get the Daily Readings<br>Every Morning</h2><p>I agree</p></div>{pager(d)}</main>'
            f'<footer><h6>Topics</h6><p>Gospel of footer links</p></footer>'
            f'<script src="/cdn-cgi/challenge-platform/scripts/x.js"></script></body></html>')

READING = ("<p>Brothers and sisters:<br> This is an invented line of a reading,&nbsp;<br> and the line that follows it is rather longer so that it must wrap on a small screen;<br>"
           " &ldquo;Look,&rdquo; said the tester &amp; friend,<br> or like something that begins with a small word.<br><br> After an empty line<br> a second part starts.</p>")
POETRY = ("<p>&nbsp;&nbsp; The first invented verse<br> &nbsp;&nbsp; has no more indent than the rest;<br> &nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp; this one has,<br>"
          " &nbsp;&nbsp; and this one ends.</p>")
def psalm(ref, words, style=0):
    r = [f"R. ({ref}) <strong>{words}</strong>", f"R.<strong> {words}</strong>", f"R.&nbsp;<strong>{words}</strong>"]
    if style: r = [f"<strong>R.&nbsp;&nbsp;({ref}) {words}</strong>"] + [f"<strong>R.&nbsp;&nbsp; {words}</strong>"] * 2
    return (f"<p>{r[0]}<br> Made up verse of a psalm,<br> with its second half.<br> {r[1]}<br> Another invented verse<br> and what goes with it;<br>{r[2]}")
ALL = "<p>R. <strong>Alleluia, alleluia.</strong><br> An invented verse before the Gospel.<br>R. <strong>Alleluia, alleluia.</strong></p>"
GOSPEL = ("<p>In those days a tester went out,<br>and it was written:</p><p>&nbsp; &nbsp; <em>A quoted verse,</em><br><em>in two lines.</em></p><p>\"Go,\" he said, &#8220;and check the page.&#8221;</p>")

def weekday(d):
    return page(d, "Tuesday of a Test Week", 199,
        sec("Reading 1", "Testiment 3:1-4, 23-24", READING) + sec("Responsorial Psalm", "Psalm 25:4-5ab, 8-9.", psalm("see Luke 21:28", "Lift up the test and see.") + "</p>")
        + sec("Alleluia", "", ALL, nolink=True) + sec("Gospel", "Luke 1:57-66", GOSPEL),
        after=nested([(d.strftime("%m%d") + "-memorial-saint-test", "Optional Memorial of Saint Test, Priest")]))

def memorial(d):  # bold "R." inside the refrain, own readings listed above
    return page(d, "Memorial of Saint Example, Religious", 212,
        sec("Reading I", "1 John 3:22–4:6", READING) + sec("Responsorial Psalm", "Psalm 2:7bc-8", psalm("8ab", "I will give the invented refrain.", 1) + "</p>")
        + sec("Alleluia", "See Matthew 4:23", ALL.replace("R. <strong>", "<strong>R. ")) + sec("Gospel", "Matthew 4:12-17", GOSPEL),
        before=nested([(d.strftime("%m%d") + "-memorial-example", "Memorial of Saint Example, religious [In the Dioceses of the United States]")]))

def sunday(d):  # alternatives inside the text
    link = lambda c: f'<a href="https://bible.usccb.org/bible/x/15?1">{c}</a>'
    return page(d, "The Holy Test of Many Alternatives", 17,
        sec("Reading 1", "Sirach 3:2-6", READING + f"<p>or&nbsp;</p><p>{link('Genesis 15:1-6; 21:1-3')}</p>" + POETRY)
        + sec("Responsorial Psalm", "Psalm 128:1-2.", psalm("cf. 1", "Blessed are those who test.") + f"<br><br><strong>or</strong></p><p>{link('Psalm 105:1-2')}</p>" + psalm("7a , 8a", "The tester remembers.") + "<br>&nbsp;</p>")
        + sec("Reading 2", "Colossians 3:12-21", READING + f"<p><strong>Or</strong><br>{link('Colossians 3:12-17')}</p><p>A shorter form.</p><p><strong>Or</strong></p><p>{link('Hebrews 11:8')}</p><p>A third choice.</p>")
        + sec("Alleluia", "Colossians 3:15a", ALL + f"<p><strong>Or</strong> {link('Hebrews 1:1-2 ')}<br><br>R. <strong>Alleluia, alleluia.</strong><br>Another verse.<br>R. <strong>Alleluia, alleluia.</strong></p>")
        + sec("Gospel", "Luke 2:22-40", GOSPEL[:-4] + f"<br><strong>Or</strong></p><p>{link('Luke 2:22, 39-40')}</p><p>The shorter Gospel form.</p>"))

def easter(d):  # alternatives as headings, "or:" between two refrains
    ps = "<p>" + "Verse one of it,<br> verse two.<br> ".join(["R. (24) <strong>This is the test day.</strong><br> or:<br> R. <strong>Alleluia.</strong><br> "] * 3) + "</p>"
    return page(d, "The Resurrection Test<br> The Mass of Test Day", 42,
        sec("Reading 1", "Acts 10:34a", READING) + sec("Responsorial Psalm", "Psalm 118:1-2", ps) + sec("Reading 2", "Colossians 3:1-4", READING)
        + sec("Or", "1 Corinthians 5:6b-8", READING) + sec("Sequence - Victimæ test", "", POETRY, nolink=True) + sec("Alleluia", "cf. 1 Corinthians 5:7", ALL)
        + sec("Gospel", "John 20:1-9", GOSPEL) + sec("Or", "Mark 16:1-7", GOSPEL) + sec("Or at afternoon or evening mass", "Luke 24:13-35", GOSPEL))

CHRISTMAS = [("Vigil", "Vigil Mass"), ("Night", "Mass during the Night"), ("Dawn", "Mass at Dawn"), ("Day", "Mass during the Day")]
def christmas(d):
    links = [(f"{code(d)}-{s}", t) for s, t in CHRISTMAS]
    return page(d, "The Nativity Test", "13, 14", before=nested(links), index=links)
def christmas_mass(d, s, t):
    links = [(f"{code(d)}-{x}", y) for x, y in CHRISTMAS if x != s] + [(code(d), "The Nativity Test")]
    return page(d, f"The Nativity Test <br> {t}", 14, sec("Reading I", "Isaiah 9:1-6", POETRY)
        + sec("Responsorial Psalm", "Psalm 96: 1-2.", psalm("Lk 2:11", "Today the test is run.") + "</p>") + sec("Reading II", "Titus 2:11-14", READING)
        + sec("Alleluia", "Luke 2:10-11", ALL) + sec("Gospel", "Luke 2:1-14", GOSPEL), before=nested(links))
def holy_thursday(d):  # one Mass is linked under the day before
    links = [(f"{code(d - datetime.timedelta(1))}-Chrism", "Chrism Mass"), (f"{code(d)}-EveningMass", "Evening Mass of the Lord&rsquo;s Supper")]
    return page(d, "Thursday of Test Week", "260, 39", before=nested([(n, "Holy Thursday - " + t) for n, t in links]), index=links)

CHALLENGE = '<!DOCTYPE html><html><head><title>Just a moment...</title></head><body><script src="/cdn-cgi/challenge-platform/h/b"></script></body></html>'

def rss(days):
    import html
    out = ""
    for d, title in days:
        h = "".join(f'<h4>{n} <a href="https://bible.usccb.org/bible/x/1">{c}</a></h4><div class="poetry">{b}</div>' for n, c, b in [
            ("Reading 1", "Testiment 3:1-4", READING), ("Responsorial Psalm", "Psalm 25:4-5ab", psalm("1", "From the feed.") + "</p>"),
            ("Alleluia", "", ALL), ("Gospel", "Luke 1:57-66", GOSPEL)]) + "<p>- - -</p>" + COPY
        out += (f"<item><title>{title}</title><link>https://bible.usccb.org/bible/readings/{code(d)}.cfm</link>"
                f"<description>{html.escape(h)}</description></item>")
    return f'<?xml version="1.0" encoding="utf-8"?><rss version="2.0"><channel><title>Daily Readings</title>{out}</channel></rss>'
