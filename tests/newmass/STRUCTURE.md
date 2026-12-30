Observed 2026-12-23 at https://bible.usccb.org/bible/readings/122726.cfm (pages exist for future dates; the RSS feed only has today + past days).
Text in fixtures must be synthetic, not the copyrighted readings.

<title>The Holy Family of Jesus, Mary and Joseph | USCCB</title>
div.b-pager ul.pager li.current time[datetime="2026-12-27"]
div.b-lectionary  h2 = day title, p = "Lectionary: 17"
then one or more: div.wr-block.b-verse .innerblock containing either ONE or SEVERAL of:
  <header class="content-header"><h3 class="name">Reading 1 </h3><p class="address"> <a href="https://bible.usccb.org/bible/sirach/3?2 ">Sirach 3:2-6, 12-14 </a> </p></header>
  <p>line<br>line&nbsp;<br>..</p><p>or&nbsp;</p><p><a href="...">Genesis 15:1-6; 21:1-3</a></p><p>...</p>
  psalm refrain: R. (cf. 1) <strong>Blessed ...</strong><br>  ; "<strong>or</strong>" separates alternatives; some pages may wrap text in div.content-body
Days with several Masses (e.g. 122526.cfm) have no readings, only links in <main>:
  https://bible.usccb.org/bible/readings/122526-Vigil.cfm | Vigil Mass ; -Night.cfm | Mass during the Night ; -Dawn.cfm ; -Day.cfm
Optional memorials: "Readings for the <a href=.../1223-memorial-john-kanty.cfm>Optional Memorial of ...</a>" in ul.nested.
RSS https://bible.usccb.org/readings.rss : items with escaped HTML: <h4>Reading 1 <a href>cite</a></h4><div class="poetry"><p>..<br>..</p></div>, trailing "- - -" + copyright paragraph.
Copyright line must be kept with the readings (Lectionary for Mass (c) Confraternity of Christian Doctrine; Psalm refrain (c) ICEL).

## More pages looked at in a browser (2026-12-23; markup only, text cut)
Pages: 122726, 122526, 122526-Night, 122326, 010427, 010127, 032827 (Easter Day), 032727 (Vigil), 032127 (Palm Sunday), 032527 (Holy Thursday), 051627 (Pentecost).
- All readings of a page are in ONE div.b-verse > .innerblock, as flat siblings: header.content-header, p, p, header, ... No div.content-body was seen.
- Heading names: "Reading 1" or "Reading I", "Responsorial Psalm", "Reading 2/II", "Alleluia", "Verse before the Gospel", "Sequence - Victimæ paschali laudes",
  "Epistle", "Gospel", "At the Procession with Palms - Gospel", "At the Mass - Reading I".
- Alternatives come in three ways:
  1. a heading of their own: h3.name "Or" / "or" / "Or at afternoon or evening mass" (Easter Day, Easter Vigil);
  2. in the text: `<p>or&nbsp;</p><p><a>cite</a></p>`, `<p><strong>Or</strong><br><a>cite</a></p>`, `...<br><strong>Or</strong></p><p><a>cite</a></p>`, `<p>OR:</p><p><a>..`,
     `<p><strong>Or</strong> <a>cite</a><br><br>R. ...` in the Alleluia; a longer/shorter form has the same markup;
  3. two refrains: `R. (24) <strong>..</strong><br> or:<br> R. <strong>Alleluia.</strong>`.
- Refrain: `R. (cf. 1) <strong>..`, `R.<strong> ..`, `R.&nbsp;(5b) <strong>`, `R. <strong>(2a) ..`, `<strong>R.&nbsp;&nbsp; (8ab) ..</strong>`.
- No citation: `<p class="address"><a href="https://bible.usccb.orgroute?<nolink> "></a></p>` ("<" and ">" inside the attribute).
- Indent = leading &nbsp; (2 per step or more; sometimes on every line, sometimes only on the first). Many lines END with &nbsp;. `<br><br>` = empty line.
- Title: h2 may have `<br>`: "The Resurrection of the Lord <br> The Mass of Easter Day", "The Nativity.. <br> Mass during the Night".
- Links to other Masses are twice on the page: div.b-note ul.nested ("Readings for the <a class=item>") and, on index pages, a second div.b-lectionary with `<p><a>`; labels can differ.
  Suffixes seen: -Vigil -Night -Dawn -Day -Extended -EveningMass, and Holy Thursday links 032427-Chrism (date code of the DAY BEFORE).
  A Mass page (122526-Night) links back to its siblings and to the index page. The Easter Vigil is simply the page of Holy Saturday (032727).
- A memorial with readings of its own is linked as /bible/readings/MMDD-memorial-name.cfm, above (010427) or below (122326) the readings.
- Copyright: the paragraph in div.b-note.small near the end of <main>.
Not looked at: raw HTTP response to a client that is not a browser, the RSS XML, optional memorial pages themselves.
fixtures.py builds synthetic pages with this markup.
