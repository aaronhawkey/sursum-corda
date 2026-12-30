"""Shared helpers: deterministic tiny EPUBs and the common stylesheet."""
import html, os, re, zipfile

CSS = """
@page { margin: 0 }
body { margin: 0; padding: 0; line-height: 1.25; text-align: left; hyphens: none; }
h1.title { font-size: 1.3em; text-align: center; margin: 0.2em 0 0.1em; font-weight: bold; }
p.subtitle { text-align: center; font-style: italic; margin: 0 0 0.6em; text-indent: 0; }
h2.sec { font-size: 1.1em; text-align: center; margin: 1em 0 0.4em; font-weight: bold; page-break-after: avoid; }
h3.sub { font-size: 1em; text-align: center; margin: 0.7em 0 0.3em; font-weight: normal; font-style: italic; page-break-after: avoid; }
p { margin: 0 0 0.35em; text-indent: 0; }
.pair { margin: 0 0 0.55em; }
.la { font-weight: normal; }
.en { font-size: 0.92em; color: #333333; padding-left: 0.9em; }
p.rub { font-style: italic; font-size: 0.85em; color: #555555; }
span.r { font-style: italic; color: #555555; font-size: 0.9em; }
p.cite { font-size: 0.85em; font-style: italic; color: #555555; margin-bottom: 0.15em; }
p.note { font-size: 0.85em; color: #555555; }
.proper { border-left: 2px solid #000000; padding-left: 0.5em; }
hr { border: 0; border-top: 1px solid #888888; margin: 0.8em 25%; }
"""

NCX = 'xmlns="http://www.daisy.org/z3986/2005/ncx/" version="2005-1"'
_TS = (2026, 1, 1, 0, 0, 0)

def esc(s): return html.escape(s, quote=False)

def pair(la, en):
    """la/en are inner XHTML (already escaped, with <p> elements)."""
    return f'<div class="pair"><div class="la" lang="la">{la}</div><div class="en" lang="en">{en}</div></div>\n'

def section(title, anchor=None):
    """Heading that write_epub picks up for the table of contents. title is plain text."""
    a = f' id="{anchor}"' if anchor else ''
    return f'<h2 class="sec"{a}>{esc(title)}</h2>\n'

def write_epub(path, title, body, uid, lang="la", author="Missal", extra_css=""):
    """One-document EPUB2. h2.sec headings become the TOC. Byte-for-byte deterministic."""
    toc, n = [], 0
    def mark(m):
        nonlocal n
        n += 1
        attrs, inner = m.group(1), m.group(2)
        i = re.search(r'id="([^"]+)"', attrs)
        anchor = i.group(1) if i else f"s{n}"
        if not i: attrs += f' id="{anchor}"'
        toc.append((anchor, re.sub(r"<[^>]+>", "", inner).strip()))
        return f"<h2{attrs}>{inner}</h2>"
    body = re.sub(r'<h2((?:\s[^>]*)?\bclass="sec"[^>]*)>(.*?)</h2>', mark, body, flags=re.S)
    if not toc: toc = [("top", esc(title))]
    t = esc(title)
    page = ('<?xml version="1.0" encoding="utf-8"?>\n<!DOCTYPE html PUBLIC "-//W3C//DTD XHTML 1.1//EN" "http://www.w3.org/TR/xhtml11/DTD/xhtml11.dtd">\n'
            f'<html xmlns="http://www.w3.org/1999/xhtml" xml:lang="{lang}"><head><title>{t}</title>'
            f'<link rel="stylesheet" type="text/css" href="s.css"/></head><body id="top">\n{body}</body></html>')
    nav = "".join(f'<navPoint id="n{k}" playOrder="{k}"><navLabel><text>{x}</text></navLabel><content src="t.xhtml#{a}"/></navPoint>'
                  for k, (a, x) in enumerate(toc, 1))
    ncx = (f'<?xml version="1.0" encoding="utf-8"?>\n<ncx {NCX}><head><meta name="dtb:uid" content="{esc(uid)}"/></head>'
           f'<docTitle><text>{t}</text></docTitle><navMap>{nav}</navMap></ncx>')
    opf = ('<?xml version="1.0" encoding="utf-8"?>\n<package xmlns="http://www.idpf.org/2007/opf" version="2.0" unique-identifier="id">'
           '<metadata xmlns:dc="http://purl.org/dc/elements/1.1/">'
           f'<dc:identifier id="id">{esc(uid)}</dc:identifier><dc:title>{t}</dc:title><dc:creator>{esc(author)}</dc:creator><dc:language>{lang}</dc:language></metadata>'
           '<manifest><item id="ncx" href="toc.ncx" media-type="application/x-dtbncx+xml"/><item id="t" href="t.xhtml" media-type="application/xhtml+xml"/>'
           '<item id="c" href="s.css" media-type="text/css"/></manifest><spine toc="ncx"><itemref idref="t"/></spine></package>')
    cont = ('<?xml version="1.0"?>\n<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container"><rootfiles>'
            '<rootfile full-path="content.opf" media-type="application/oebps-package+xml"/></rootfiles></container>')
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    tmp = path + ".tmp"
    with zipfile.ZipFile(tmp, "w") as z:
        def add(name, data, comp=zipfile.ZIP_DEFLATED):
            zi = zipfile.ZipInfo(name, _TS); zi.compress_type = comp; zi.external_attr = 0o644 << 16
            z.writestr(zi, data)
        add("mimetype", "application/epub+zip", zipfile.ZIP_STORED)
        add("META-INF/container.xml", cont); add("content.opf", opf); add("toc.ncx", ncx)
        add("s.css", CSS + extra_css); add("t.xhtml", page)
    os.replace(tmp, path)
