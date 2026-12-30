"""The plain-text prayer format of content/ (explained in content/README.md): parse, serialise, render, fold."""
import re, unicodedata
from common import esc, pair, section

HEAD = ("id", "title", "title_la", "category", "tags", "also", "source", "licence", "note")

def parse(text, name="?"):
    """-> (meta dict, blocks). Blocks: ('h',t) ('sub',t) ('rub',t) ('p',t) ('pair',la,en) ('page',)."""
    text = unicodedata.normalize("NFC", text.lstrip("\ufeff").replace("\r\n", "\n"))
    head, _, body = text.partition("\n\n")
    meta = {}
    for line in head.split("\n"):
        k, sep, v = line.partition(":")
        if not sep or k.strip() not in HEAD: raise ValueError(f"{name}: bad header line {line!r}")
        meta[k.strip()] = v.strip()
    for k in ("tags", "also"): meta[k] = [x.strip() for x in meta.get(k, "").split(";" if k == "also" else ",") if x.strip()]
    blocks = []
    for raw in re.split(r"\n\s*\n", body):
        raw = raw.strip("\n")
        if not raw.strip(): continue
        if raw.startswith("## "): blocks.append(("sub", raw[3:].strip()))
        elif raw.startswith("# "): blocks.append(("h", raw[2:].strip()))
        elif raw.startswith("> "): blocks.append(("rub", "\n".join(re.sub(r"^> ?", "", l) for l in raw.split("\n"))))
        elif raw.startswith("LA:"):
            la, sep, en = raw[3:].partition("\nEN:")
            if not sep or not la.strip() or not en.strip(): raise ValueError(f"{name}: a LA: block needs an EN: half: {raw[:60]!r}")
            blocks.append(("pair", la.strip(), en.strip()))
        elif raw.startswith("EN:"): raise ValueError(f"{name}: EN: without LA: (leave no blank line between them)")
        else: blocks.append(("p", raw.strip()))
    return meta, blocks

def dump(meta, blocks):
    out = []
    for k in HEAD:
        v = meta.get(k)
        if v: out.append(f"{k}: " + (("; " if k == "also" else ", ").join(v) if isinstance(v, list) else v))
    parts = ["\n".join(out)]
    for b in blocks:
        t = b[0]
        parts.append({"h": "# ", "sub": "## ", "p": ""}[t] + b[1] if t in ("h", "sub", "p") else
                     "\n".join("> " + l for l in b[1].split("\n")) if t == "rub" else f"LA: {b[1]}\nEN: {b[2]}")
    return unicodedata.normalize("NFC", "\n\n".join(parts)) + "\n"

def inline(line):
    s = esc(line.strip())
    m = re.match(r"([VR])\. ", s)
    if m: s = f'<span class="r">{"℣" if m.group(1) == "V" else "℟"}.</span> ' + s[3:]
    s = re.sub(r"_([^_]+)_", r"<i>\1</i>", s)
    return s

def para(text, cls=""):
    lines = [inline(l) for l in text.split("\n") if l.strip()]
    return f"<p{cls}>" + "<br/>".join(lines) + "</p>"

def render(blocks):
    out = []
    for b in blocks:
        if b[0] == "h": out.append(section(b[1]))
        elif b[0] == "sub": out.append(f'<h3 class="sub">{inline(b[1])}</h3>\n')
        elif b[0] == "rub": out.append(para(b[1], ' class="rub"') + "\n")
        elif b[0] == "pair": out.append(pair(para(b[1]), para(b[2])))
        else: out.append(para(b[1]) + "\n")
    return "".join(out)

_MAP = str.maketrans({"æ": "ae", "Æ": "AE", "œ": "oe", "Œ": "OE", "ß": "ss", "’": "", "‘": "", "'": "", "ø": "o"})
def fold(s):
    """Lower-case ASCII words separated by single spaces; same result as Logic.fold in the plugin."""
    s = unicodedata.normalize("NFD", unicodedata.normalize("NFC", s).translate(_MAP))
    s = "".join(c for c in unicodedata.normalize("NFD", s.translate(_MAP)) if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]+", " ", s.lower()).strip()

def plain(blocks):
    return " ".join(re.sub(r"_", "", x) for b in blocks for x in b[1:])
