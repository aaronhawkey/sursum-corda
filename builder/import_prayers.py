#!/usr/bin/env python3
"""One-off importer: copies prayers out of the source checkouts in ~/missal-sources into content/. The result is meant to be edited
by hand afterwards, so existing files are left alone unless --force is given. Building the EPUBs needs only build_prayers.py."""
import argparse, json, os, re, sys
from import_lib import *
from prayer_format import dump, parse

ITEMS, MISSING = [], []
def bk(name, start, *a, **k): return lambda: book(name, start, *a, **k)
def H(t): return lambda: [("h", t)]
def S(t): return lambda: [("sub", t)]
def R(t): return lambda: [("rub", t)]
def D(path, sec, *a, **k): return lambda: do(path, sec, *a, **k)
PC = "horas/Psalterium/Common/Prayers"
def P(sec, **k): return D(PC, sec, **k)
def add(cat, id_, title, *parts, la="", tags="", also="", note="", src=None):
    ITEMS.append(dict(cat=cat, id=id_, title=title, la=la, tags=tags, also=also, note=note, parts=parts, src=src))
G = lambda start, **k: bk("gahan", start, **k)
HA = lambda start, **k: bk("hammer", start, **k)
M = lambda start, **k: bk("monthly", start, **k)

LUX = P("Requiem")
def la_only(path, sec): return lambda: [("p", "\n".join(x for x in g)) for g in groups(do_la(path, sec))]
def psalms(*ns, gloria=True): return lambda: [b for n in ns for b in psalm(n, gloria)]
def collect(day, sec="Oratio"): return lambda: split_end(do("horas/Sancti/" + day, sec))

# ---------------------------------------------------------------- daily
add("daily", "our-father", "Our Father", P("Pater noster"), la="Pater noster", also="The Lord's Prayer", tags="basic")
add("daily", "hail-mary", "Hail Mary", P("Ave Maria"), la="Ave Maria", also="Angelical Salutation; Angelic Salutation", tags="basic")
add("daily", "glory-be", "Glory Be", P("Gloria"), la="Gloria Patri", also="Glory be to the Father; Doxology; Lesser Doxology", tags="basic")
add("daily", "apostles-creed", "The Apostles' Creed", P("Credo"), la="Credo in Deum; Symbolum Apostolorum", also="I believe in God", tags="basic")
add("daily", "confiteor", "Confiteor", P("Confiteor_"), P("Misereatur"), P("Indulgentiam"), la="Confiteor Deo omnipotenti", also="I confess to Almighty God", tags="basic")
add("daily", "morning-prayers", "Morning Prayers (1844)", G("Awaking in the Morning, say:", skip_start=False, end="The Lord's Prayer.", after=1500), also="On rising; Prayers on waking")
add("daily", "morning-prayers-short", "Morning Prayers (short)", HA("On awaking, sign yourself with the sign of the cross, saying:", skip_start=False, end="Acts of Faith, Hope, and Charity"), also="Suscipe; Take O Lord and receive", tags="")
add("daily", "suscipe", "Take, O Lord, and Receive", lambda: suscipe(), la="Suscipe, Domine", also="Prayer of St Ignatius; Suscipe; Self-offering")
add("daily", "morning-offering", "Daily Offering to the Sacred Heart", HA("DAILY OFFERING", end="_Ejaculation_"), also="Morning Offering; Apostleship of Prayer", tags="")
add("daily", "daily-offering-precious-blood", "Daily Offering in the Wounds of Christ", M("Daily Offering."), also="Morning Offering")
add("daily", "act-of-faith", "Act of Faith", G("An Act Of Faith."), also="Acts of Faith Hope and Charity; Theological virtues; O my God I firmly believe")
add("daily", "act-of-hope", "Act of Hope", G("An Act Of Hope."), also="Acts of Faith Hope and Charity; Theological virtues")
add("daily", "act-of-charity", "Act of Charity", G("An Act Of Charity."), also="Act of Love; Acts of Faith Hope and Charity; Theological virtues")
add("daily", "acts-short", "Acts of Faith, Hope and Charity (short)", HA("Acts of Faith, Hope, and Charity"), also="Act of Faith; Act of Hope; Act of Love; Theological virtues")
add("daily", "evening-prayers", "Evening Prayers", HA("Evening Prayers", end="An Act of Contrition", after=200), S("An Act of Contrition"), HA("An Act of Contrition", end="To the Sacred Heart of Jesus", after=200), also="Night prayers; Before bed; Prayers for night")
add("daily", "before-retiring", "Before Retiring", HA("Before Retiring", end="Prayers at Holy Mass"), also="Night prayer; Bedtime; Jesus Mary and Joseph I give you my heart and my soul")
add("daily", "visita-quaesumus", "Visit, we beseech Thee, this dwelling", P("Oratio Visita_"), P("Per Dominum"), la="Visita, quaesumus, Domine", also="Compline prayer; House blessing prayer; Night prayer")
add("daily", "te-lucis", "Before the Ending of the Day", D("horas/Psalterium/Special/Minor Special", "Hymnus Completorium"), la="Te lucis ante terminum", also="Compline hymn; Night hymn")
add("daily", "aspirations", "Aspirations through the Day", G("Which may be secretly repeated in the heart, amidst the ordinary", end="Prayers For Night.", drop=[r"^actions of the day"]), also="Ejaculations; Short prayers")
add("daily", "for-all-things-necessary", "Prayer for All Things Necessary to Salvation", G("For All Things Necessary To Salvation.", mode="text"), also="Universal Prayer; Clement XI; O my God I believe in thee do thou strengthen my faith")
add("daily", "te-deum", "Te Deum", P("Te Deum", chunk=4), la="Te Deum laudamus", also="We praise thee O God; Hymn of thanksgiving; Ambrosian hymn")
add("daily", "divine-praises", "The Divine Praises", bk("gregory", "Slowly", end="Page 230-231", after=7895, mode="litany", fix=[("; Blessed be", ";\nBlessed be"), ("Sacred Heart, Blessed Jesus in", "Sacred Heart;\nBlessed be Jesus in")]), also="Blessed be God; Benediction")
add("daily", "athanasian-creed", "Athanasian Creed", psalms(234, gloria=False), la="Quicumque vult", also="Whosoever will be saved; Trinity Sunday")
# ---------------------------------------------------------------- Mass
add("mass", "before-mass", "Prayer Before Mass", HA("Preparatory Prayer"), also="Preparation for Mass")
add("mass", "before-mass-gahan", "A Prayer Before Mass (1844)", G("A Prayer Before Mass."), also="Preparation for Mass")
add("mass", "asperges", "Asperges Me", lambda: psalm_line(50, "50:9") + psalm_line(50, "50:3") + do(PC, "Gloria"), la="Asperges me, Domine", also="Thou shalt sprinkle me with hyssop; Sprinkling of holy water")
add("mass", "judica-me", "Psalm 42: Judge me, O God", psalms(42), la="Judica me, Deus", also="I will go in to the altar of God; Introibo; Psalm 43")
add("mass", "psalm-83", "Psalm 83: How lovely are thy tabernacles", psalms(83), la="Quam dilecta", also="Psalm 84; Preparation for Mass")
add("mass", "after-mass", "Prayer After Mass", G("A Prayer After Mass."), also="Thanksgiving after Mass")
add("mass", "leonine-prayers", "Prayers After Low Mass", R("Hail Mary, three times."), P("Ave Maria"), S("Salve Regina"), lambda: do("horas/Psalterium/Mariaant", "Postpentecost")[:2],
    lambda: leonine(), la="Orationes Leonis XIII", also="Leonine prayers; O God our refuge and our strength; Prayer to St Michael")
add("mass", "benedicite", "Canticle of the Three Children", lambda: benedicite(), la="Benedicite, omnia opera Domini", also="All ye works of the Lord bless the Lord; Trium puerorum; Thanksgiving after Mass; Daniel 3")
# ---------------------------------------------------------------- Communion
C = lambda s, **k: HA(s, after=800, **k)
for i, t, s, k in [("act-of-faith-communion", "Act of Faith before Communion", "An Act of Faith", {}), ("act-of-hope-communion", "Act of Hope before Communion", "An Act of Hope", {}),
                ("act-of-love-communion", "Act of Love before Communion", "An Act of Love", {}), ("act-of-desire-communion", "Act of Desire before Communion", "An Act of Desire", {}),
                ("act-of-humility-communion", "Act of Humility before Communion", "An Act of Humility", {"end": "IMMEDIATELY BEFORE COMMUNION"})]:
    add("communion", i, t, HA(s, after=480, **k), also="Preparation for Communion; Before Communion")
add("communion", "domine-non-sum-dignus", "Lord, I Am Not Worthy", lambda: non_sum(), la="Domine, non sum dignus", also="Say but the word and my soul shall be healed; Before Communion")
add("communion", "thanksgiving-after-communion", "Act of Thanksgiving after Communion", HA("An Act of Thanksgiving"), also="After Communion")
add("communion", "adoration-after-communion", "Act of Adoration after Communion", HA("An Act of Adoration"), also="After Communion")
add("communion", "oblation-after-communion", "Act of Oblation after Communion", HA("An Act of Oblation"), also="After Communion; Offering of self")
add("communion", "offering-after-communion", "Offering and Petition after Communion", HA("Offering and Petition", end="INVOCATIONS"), also="After Communion")
add("communion", "anima-christi", "Anima Christi", HA("INVOCATIONS", end="Prayer to Jesus Crucified", mode="verse"), la="Anima Christi", also="Soul of Christ, sanctify me; Prayer of St Ignatius; After Communion")
add("communion", "prayer-before-a-crucifix", "Prayer Before a Crucifix", HA("Prayer to Jesus Crucified"), la="En ego, O bone et dulcissime Jesu", also="Look down upon me good and gentle Jesus; Behold O kind and most sweet Jesus; After Communion")
add("communion", "aquinas-thanksgiving", "Thanksgiving of St Thomas Aquinas", lambda: post_la("Oratio S. Thomæ Aquinatis"), la="Gratias tibi ago, Domine sancte", also="After Communion", note="Latin only: the English in the source is a modern version whose translator is not named.")
add("communion", "bonaventure-transfige", "Prayer of St Bonaventure", lambda: post_pair("Oratio S. Bonaventuræ", "Prayer of S. Bonaventure"), la="Transfige, dulcissime Domine Jesu", also="Pierce the very marrow of my soul; After Communion")
add("communion", "spiritual-communion", "Spiritual Communion", HA("Spiritual Communion"), also="Act of Spiritual Communion; I embrace Thee I unite myself with Thee")
# ---------------------------------------------------------------- Confession
add("confession", "act-of-contrition", "Act of Contrition", G("An Act Of Contrition."), also="O my God I am heartily sorry for having offended thee", tags="basic")
add("confession", "act-of-contrition-2", "Act of Contrition (evening form)", HA("An Act of Contrition", end="PETITION"), also="O my God I am deeply sorry")
add("confession", "before-confession", "Before Confession", HA("Before Confession", end="After Confession", after=500), also="Preparation for confession")
add("confession", "before-examination", "Prayer Before the Examination of Conscience", G("Before The Examination Of Conscience.", after=3440), also="Preparation for confession; Come Holy Ghost light")
add("confession", "examination-of-conscience", "Examination of Conscience", G("Sins Against God.", end="After The Examination.", mode="exam"),
    also="Examen; Preparation for confession; Ten commandments; Sins", note="From a manual printed in 1844: its remarks on fasting and holy days follow the discipline of that time.")
add("confession", "at-confession", "How to Go to Confession", G("At The Confession.", mode="text"), also="Bless me Father for I have sinned; Rite of confession")
add("confession", "prayer-at-absolution", "Prayer at Absolution", G("A Prayer At Receiving Absolution."), also="While the priest gives absolution")
add("confession", "after-confession", "After Confession", HA("After Confession", end="Prayers for Holy Communion", after=500), also="Thanksgiving after confession")
# ---------------------------------------------------------------- Marian
MA = "horas/Psalterium/Mariaant"
add("marian", "salve-regina", "Hail, Holy Queen", D(MA, "Postpentecost"), la="Salve Regina", also="Salve Regina; Hail Holy Queen; Mother of Mercy; Marian antiphon", tags="basic,rosary")
add("marian", "alma-redemptoris", "Alma Redemptoris Mater", D(MA, "Advent"), S("From Christmas to the Purification"), lambda: do(MA, "Nativiti")[1:], la="Alma Redemptoris Mater", also="Loving Mother of the Redeemer; Mother of Christ hear thou thy people's cry; Marian antiphon")
add("marian", "ave-regina-caelorum", "Hail, O Queen of Heaven", D(MA, "Quadragesimae"), la="Ave Regina caelorum", also="Marian antiphon; Lent")
add("marian", "regina-caeli", "Queen of Heaven, Rejoice", D(MA, "Paschalis"), la="Regina caeli", also="Regina Coeli; O Queen of heaven rejoice; Eastertide Angelus; Marian antiphon")
add("marian", "angelus", "The Angelus", lambda: angelus(), la="Angelus Domini", also="The Angel of the Lord declared unto Mary; Noon prayer")
add("marian", "memorare", "Memorare", HA("To the Blessed Virgin Mary", after=200, drop=["^Litany of Loreto"]), la="Memorare, O piissima Virgo Maria", also="Remember O most gracious Virgin Mary; St Bernard", tags="basic")
add("marian", "sub-tuum", "We Fly to Thy Patronage", lambda: subtuum(), la="Sub tuum praesidium", also="We fly to thy protection; Beneath thy protection")
add("marian", "magnificat", "Magnificat", psalms(232), la="Magnificat", also="My soul doth magnify the Lord; Canticle of Mary; Luke 1", tags="canticle")
add("marian", "ave-maris-stella", "Hail, Star of the Sea", D("horas/Commune/C11", "Hymnus Vespera"), la="Ave maris stella", also="Ave star of ocean; Marian hymn", tags="hymn")
add("marian", "o-gloriosa-virginum", "O Glorious Virgin", D("horas/Commune/C11", "Hymnus Laudes"), la="O gloriosa virginum; O gloriosa Domina", also="Marian hymn", tags="hymn")
add("marian", "stabat-mater", "Stabat Mater", lambda: [b for h in ("Vespera", "Matutinum", "Laudes") for b in do("horas/Tempora/Quad5-5", "Hymnus " + h)], la="Stabat Mater dolorosa", also="At the cross her station keeping; Seven Sorrows; Sequence", tags="hymn")
add("marian", "consecration-to-mary", "My Queen, My Mother", HA("To the Blessed Virgin Mary", drop=["^Hail Mary, etc"]), la="O Domina mea", also="Consecration to Our Lady; I give myself entirely to thee")
add("marian", "prayer-most-holy-immaculate-virgin", "Most Holy and Immaculate Virgin", HA("Prayer to the Blessed Virgin Mary"), also="St Alphonsus prayer to Mary")
add("marian", "memorare-to-mary-family", "Remember, O Most Loving Virgin", M("Memorare To Mary."), also="Memorare")
add("marian", "thirty-days-prayer-mary", "Thirty Days' Prayer to the Blessed Virgin", G("The Thirty Days' Prayer", end="Hymns For Festivals.", drop=["^To The Blessed Virgin Mary, In"]), also="Ever glorious and blessed Mary; Petition; Lent")
add("marian", "our-lady-of-lourdes", "Our Lady of Lourdes (Collect)", collect("02-11"), la="Deus, qui per immaculatam Virginis Conceptionem", also="Immaculate Conception; Sick")
add("marian", "our-lady-health", "Our Lady, for Health of Mind and Body", D("horas/Commune/C11", "Oratio"), la="Concede nos famulos tuos", also="Collect of the Blessed Virgin")
add("marian", "our-lady-of-mount-carmel", "Our Lady of Mount Carmel (Collect)", collect("07-16"), la="Deus, qui beatissimae semper Virginis", also="Brown Scapular")
# ---------------------------------------------------------------- Rosary chaplets (the guides themselves are generated)
add("rosary", "chaplet-seven-dolors", "Chaplet of the Seven Dolors", M("Rosary or Chaplet of the Seven Dolors."), also="Seven Sorrows rosary; Servite rosary")
add("rosary", "chaplet-precious-blood", "Chaplet of the Precious Blood", M("Chaplet of the Precious Blood."), also="Precious Blood rosary")
# ---------------------------------------------------------------- Holy Ghost
add("holy-ghost", "veni-creator", "Come, Creator Spirit", D("horas/Psalterium/Special/Minor Special", "Hymnus Pasc7 Tertia"), la="Veni Creator Spiritus", also="Come Holy Ghost Creator blest; Pentecost hymn; Before work or study", tags="hymn")
add("holy-ghost", "veni-sancte-spiritus", "Come, Holy Ghost", D("missa/Tempora/Pasc7-0", "Sequentia"), la="Veni Sancte Spiritus", also="Golden Sequence; Pentecost", tags="hymn")
add("holy-ghost", "come-holy-ghost", "Come, Holy Ghost, Fill the Hearts", lambda: come_holy_ghost(), la="Veni, Sancte Spiritus, reple tuorum corda; Deus, qui corda fidelium", also="Come Holy Spirit; Send forth thy Spirit; Before study; Before meetings; Decision", tags="basic")
add("holy-ghost", "act-of-oblation-holy-ghost", "Act of Oblation to the Holy Ghost", M("Act Of Oblation To The Holy Ghost."), also="Consecration to the Holy Spirit; Holy Spirit; On my knees before the great cloud of witnesses")
add("holy-ghost", "prayer-to-the-holy-ghost", "Prayer to the Holy Ghost", G("A Prayer To The Holy Ghost."), also="Holy Spirit")
add("holy-ghost", "litany-holy-ghost", "Litany of the Holy Ghost", M("Litany of the Holy Ghost.", mode="litany"), also="Holy Spirit", tags="litany")
add("holy-ghost", "office-of-the-holy-ghost", "Little Office of the Holy Ghost", M("At Matins.", mode="verse", skip_start=False, end="Novena to the Holy Ghost."), also="Holy Spirit; Little hours")
# ---------------------------------------------------------------- Sacred Heart and Passion
add("sacred-heart", "sacred-heart-alphonsus", "Prayer to the Sacred Heart (St Alphonsus)", HA("To the Sacred Heart of Jesus", drop=["Prayer of St"]), also="Adorable Heart of my Jesus")
add("sacred-heart", "act-of-oblation-sacred-heart", "Act of Oblation to the Sacred Heart", HA("An Act of Oblation to the Sacred Heart", end="DAILY OFFERING"), also="Divine Heart of my Jesus")
add("sacred-heart", "consecration-sacred-heart", "Act of Consecration to the Sacred Heart", G("Act Of Consecration.", end="The Litany Of The Sacred Heart Of Jesus."), also="To thee O Sacred Heart of Jesus I devote and offer up my life; First Friday")
add("sacred-heart", "consecration-holy-family", "Act of Consecration to the Holy Family", M("Act Of Consecration."), also="Jesus Mary Joseph")
add("sacred-heart", "five-wounds", "Prayers to the Five Wounds", M("Prayers to the Five Wounds of Our Lord."), also="Passion; Sacred wounds")
add("sacred-heart", "prayer-jesus-suffering", "Prayer to Jesus Suffering", M("A Prayer to Jesus Suffering."), also="Passion; O spotless Lamb")
add("sacred-heart", "prayer-suffering-redeemer", "Prayer to Our Suffering Redeemer", HA("Prayer to Our Suffering Redeemer"), also="Prayer of St Augustine; Passion")
add("sacred-heart", "seven-offerings-precious-blood", "Seven Offerings of the Precious Blood", M("Seven Offerings of the Precious Blood of Jesus."), also="Eternal Father I offer Thee the merits")
add("sacred-heart", "three-offerings-precious-blood", "Three Offerings of the Precious Blood", M("Three Offerings of the Precious Blood."), also="Eternal Father")
add("sacred-heart", "prayers-of-st-bridget", "Fifteen Prayers of St Bridget", G("The Prayers Of St. Bridget.", end="Devotions To The", mode="text", drop=["^To Be Said In Honour"]), also="St Birgitta; Passion")
add("sacred-heart", "vexilla-regis", "The Royal Banners Forward Go", D("horas/Psalterium/Special/Major Special", "Hymnus Quad5 Vespera"), la="Vexilla Regis", also="Abroad the regal banners fly; Passiontide hymn; Holy Cross", tags="hymn")
add("sacred-heart", "psalter-of-jesus", "The Psalter of Jesus", G("The Psalter Of Jesus.", end="The Rosary Of", mode="text"), also="Fifteen petitions; Holy Name")
# ---------------------------------------------------------------- Eucharist
add("eucharist", "visit-blessed-sacrament", "Visit to the Blessed Sacrament (St Alphonsus)", HA("Visit to the Blessed Sacrament", drop=["Prayer of St"]), also="Adoration; Holy Hour")
add("eucharist", "prayer-before-blessed-sacrament", "Prayer Before the Blessed Sacrament", G("A Prayer Before The Blessed Sacrament."), also="Adoration; Holy Hour")
add("eucharist", "adoro-te", "Adoro Te Devote", lambda: adoro(), la="Adoro te devote", also="Godhead here in hiding; St Thomas Aquinas", tags="hymn")
T = "horas/Tempora/Pent01-4"
add("eucharist", "pange-lingua", "Pange Lingua with Tantum Ergo", D(T, "Hymnus Vespera"), S("Prayer"), lambda: do(T, "Oratio"), la="Pange lingua gloriosi; Tantum ergo Sacramentum", also="Sing my tongue the Saviour's glory; Down in adoration falling; Benediction", tags="hymn")
add("eucharist", "verbum-supernum", "Verbum Supernum with O Salutaris", D(T, "Hymnus Laudes"), la="Verbum supernum prodiens; O salutaris Hostia", also="O saving Victim; Benediction", tags="hymn")
add("eucharist", "sacris-solemniis", "Sacris Solemniis with Panis Angelicus", D(T, "Hymnus Matutinum"), la="Sacris solemniis; Panis angelicus", also="Bread of angels", tags="hymn")
add("eucharist", "lauda-sion", "Lauda Sion", D("missa/Tempora/Pent01-4", "Sequentia"), la="Lauda Sion Salvatorem; Ecce panis angelorum", also="Sion lift thy voice and sing; Corpus Christi sequence", tags="hymn")
add("eucharist", "ave-verum", "Ave Verum Corpus", lambda: ave_verum(), la="Ave verum Corpus", also="Hail true Body", note="Latin only: no English found in the source books.", tags="hymn")
# ---------------------------------------------------------------- Saints and angels
add("saints", "st-michael", "Prayer to St Michael", lambda: michael(), la="Sancte Michael Archangele", also="St Michael the Archangel defend us in battle; Leo XIII; Spiritual warfare", tags="basic")
add("saints", "guardian-angel", "Angel of God", HA("To the Angel Guardian"), la="Angele Dei", also="Guardian angel prayer; My guardian dear", tags="basic")
add("saints", "guardian-angel-prayer", "Prayer to the Guardian Angel", M("Prayer To The Guardian Angel."), also="Angel guardian")
add("saints", "guardian-angel-consecration", "Consecration to the Guardian Angel", M("Act Of Consecration To Our Guardian Angel."), also="Angel guardian")
add("saints", "three-archangels", "Prayers to Sts Michael, Gabriel and Raphael", M("Prayers To St. Michael, St. Gabriel, And St. Raphael."), also="Archangels")
add("saints", "guardian-angels-collect", "Holy Guardian Angels (Collect)", collect("10-02"), la="Deus, qui ineffabili providentia", also="Angel guardian")
add("saints", "st-raphael", "St Raphael the Archangel (Collect)", collect("10-24"), la="Deus, qui beatum Raphaelem", also="Travellers; Travel; Tobias")
add("saints", "st-gabriel", "St Gabriel the Archangel (Collect)", collect("03-24"), la="Deus, qui inter ceteros Angelos", also="Annunciation")
add("saints", "st-joseph-collect", "St Joseph (Collect)", collect("03-19"), la="Sanctissimae Genitricis tuae Sponsi", also="Spouse of Mary")
add("saints", "st-joseph-purity", "Guardian of Virgins (to St Joseph)", HA("To St. Joseph"), la="Virginum custos", also="Purity; Chastity")
add("saints", "st-joseph-patron", "Choice of St Joseph as Patron", M("Choice Of St. Joseph As A Patron."), also="Consecration to St Joseph")
add("saints", "st-joseph-sorrows-joys", "Seven Sorrows and Joys of St Joseph", M("Sorrows and Joys of St. Joseph."), also="Seven Sundays of St Joseph")
add("saints", "st-joseph-responsory", "Responsory to St Joseph", M("Responsory To St. Joseph.", mode="verse", fix=[("His\nhouse.", "His house.")]), la="Quicumque sanus vivere", also="Ye that would live and die secure")
add("saints", "st-joseph-thirty-days", "Thirty Days' Prayer to St Joseph", M("Thirty Days’ Prayer To St. Joseph.", drop=["^_To Obtain"]), also="Ever blessed and glorious Joseph; Happy death")
add("saints", "st-joseph-gahan", "Prayer to St Joseph (1844)", G("A Prayer To St. Joseph."), also="Illustrious saint")
for d, i, t, la, al in [("06-13", "st-anthony", "St Anthony of Padua", "Ecclesiam tuam, Deus", "Lost things"), ("10-04", "st-francis", "St Francis of Assisi", "Deus, qui Ecclesiam tuam", ""),
    ("03-07", "st-thomas-aquinas", "St Thomas Aquinas", "Deus, qui Ecclesiam tuam mira", "Study; Students"), ("03-17", "st-patrick", "St Patrick", "Deus, qui ad praedicandam gentibus", "Ireland"),
    ("10-28", "st-jude", "Sts Simon and Jude", "Deus, qui nos per beatos Apostolos", "St Jude Thaddeus; Hopeless cases"), ("05-04", "st-monica", "St Monica", "Deus, maerentium consolator", "Mothers; Children away from the faith"),
    ("10-03", "st-therese", "St Therese of the Child Jesus", "Domine, qui dixisti", "Little Flower; Lisieux"), ("10-15", "st-teresa-avila", "St Teresa of Avila", "Exaudi nos, Deus", ""),
    ("07-31", "st-ignatius", "St Ignatius of Loyola", "Deus, qui ad majorem tui nominis", "Jesuit"), ("08-28", "st-augustine", "St Augustine", "Adesto supplicationibus nostris", ""),
    ("07-26", "st-anne", "St Anne", "Deus, qui beatae Annae", "Mothers; Grandparents"), ("01-31", "st-john-bosco", "St John Bosco", "Deus, qui beatum Joannem", "Youth; Children; Teachers"),
    ("06-29", "sts-peter-and-paul", "Sts Peter and Paul", "Deus, qui hodiernam diem", "Apostles; The Pope"), ("06-24", "st-john-baptist", "St John the Baptist", "Deus, qui praesentem diem", ""),
    ("01-21", "st-agnes", "St Agnes", "Omnipotens sempiterne Deus, qui infirma mundi", "Purity"), ("08-10", "st-lawrence", "St Lawrence", "Da nobis, quaesumus", "Against vices")]:
    add("saints", i, t + " (Collect)", collect(d, "OratioText" if d == "06-13" else "Oratio"), la=la, also=al)
# ---------------------------------------------------------------- For the dead
add("dead", "eternal-rest", "Eternal Rest", LUX, P("Requiescant"), la="Requiem aeternam", also="Eternal rest grant unto them O Lord; Let perpetual light shine upon them", tags="basic")
add("dead", "de-profundis", "De Profundis with Prayer for the Dead", lambda: psalm(129, gloria=False), LUX, lambda: do("horas/Commune/C9", "Oratio_Fid"), la="De profundis; Fidelium Deus omnium", also="Psalm 129; Psalm 130; Out of the depths; Holy Souls; Purgatory")
add("dead", "dies-irae", "Dies Irae", D("horas/Commune/C9", "Sequentia"), la="Dies irae, dies illa", also="Day of wrath; Requiem sequence", tags="hymn")
add("dead", "for-one-departed", "For One Departed", D("horas/Commune/C9", "Oratio1"), la="Absolve, quaesumus, Domine", also="Funeral; Day of death")
add("dead", "for-friends-and-benefactors", "For Departed Relatives and Benefactors", P("deus veniae_"), P("Per Dominum"), la="Deus veniae largitor", also="Parents; Family; Holy Souls")
add("dead", "day-of-burial", "Prayer on the Day of Death or Burial", G("Of A Person's Decease Or Burial."), S("Another Prayer"), G("Another Prayer.", after=11980), also="Funeral")
add("dead", "all-buried-here", "For All Buried in a Churchyard", G("In A Church Or Church-yard.", end="Exequies, Or Sacred Rites Over The Tomb.", after=11525), also="Cemetery visit")
add("dead", "litany-for-the-dead", "Litany for the Dead", G("Litany For The Dead.", end="A Prayer Upon The Day", mode="litany", drop=["^\"It is a holy"]), also="Holy Souls; Purgatory", tags="litany")
# ---------------------------------------------------------------- Needs
def before_work(): return pairs(["Actiónes" + do_clean_find("Actiónes")], [actions_en()])
add("needs", "before-work", "Before Work or Study", lambda: before_work_(), la="Actiones nostras", also="Direct we beseech Thee O Lord our actions; Before study; Before any work")
add("needs", "choice-of-state", "For the Choice of a State of Life", G("A Prayer For The Choice Of A State Of Life."), also="Vocation; Discernment; Decision")
add("needs", "expectant-mother", "Prayer of an Expectant Mother", G("A Prayer For A Pregnant Woman."), also="Pregnancy; Childbirth")
HH = lambda s, **k: bk("helpers", s, after=6300, **k)
add("needs", "parents-for-children", "Parents for Their Children", HH("IV. Prayer of Parents for Their Children", gap=1, end="V. Prayer of Children for Their Parents"), also="Family; Fourteen Holy Helpers")
add("needs", "children-for-parents", "For One's Parents", HH("V. Prayer of Children for Their Parents", end="VI. Prayer of Married People"), also="Family; Fourteen Holy Helpers")
add("needs", "married-people", "Prayer of Married People", HH("VI. Prayer of Married People"), also="Family; Husband and wife; Marriage; Fourteen Holy Helpers")
add("needs", "in-illness", "Prayer in Illness", HH("II. Prayer in Illness", end="III. Prayer for the Sick"), also="Sickness; Healing; Fourteen Holy Helpers")
add("needs", "for-the-sick", "Prayer for the Sick", HH("III. Prayer for the Sick", end="IV. Prayer of Parents for Their Children"), also="Sickness; Healing; Fourteen Holy Helpers")
add("needs", "beginning-of-sickness", "At the Beginning of Sickness", G("A Prayer In The Beginning Of Sickness."), also="Illness; Resignation")
add("needs", "recovery-from-sickness", "Thanksgiving for Recovery", G("A Person From The Bed Of Sickness."), also="Health; Healing")
add("needs", "perseverance-in-prayer", "For the Grace to Pray Always (St Alphonsus)", G("A Prayer By St. Liguori."), also="Perseverance; Temptation")
add("needs", "happy-death-litany", "Litany for a Happy Death", G("Litany For A Happy Death;", mode="litany", end="Let Us Pray.", after=11300), also="Dying; Merciful Jesus have mercy on me", tags="litany")
add("needs", "travel-itinerarium", "Prayers for a Journey", lambda: itinerarium(), la="Itinerarium clericorum; In viam pacis", also="Travel; Traveller; Before travelling", note="The antiphon, versicles and collects are Latin only: the source has no English for them.")
add("needs", "renewal-baptismal-vows", "Renewal of Baptismal Vows", M("Form Of Renewing The Baptismal Vows."), also="Baptism; I renounce Satan")
# ---------------------------------------------------------------- Psalms
for n, heb, t, la, al in [(8, "8", "O Lord our Lord", "Domine, Dominus noster", ""), (15, "16", "Preserve me, O Lord", "Conserva me, Domine", ""), (18, "19", "The heavens shew forth", "Caeli enarrant", ""),
    (22, "23", "The Lord ruleth me", "Dominus regit me", "The Lord is my shepherd"), (26, "27", "The Lord is my light", "Dominus illuminatio mea", "Courage"), (33, "34", "I will bless the Lord", "Benedicam Dominum", "Taste and see"),
    (41, "42", "As the hart panteth", "Quemadmodum desiderat cervus", "Longing for God"), (45, "46", "Our God is our refuge", "Deus noster refugium", "Trouble; Be still"), (62, "63", "O God, my God, to thee do I watch", "Deus, Deus meus, ad te", "Morning psalm"),
    (69, "70", "O God, come to my assistance", "Deus, in adjutorium meum intende", "Urgent help"), (90, "91", "He that dwelleth in the aid of the Most High", "Qui habitat", "Protection; Danger; Compline"), (99, "100", "Sing joyfully to God", "Jubilate Deo", "Joy"),
    (102, "103", "Bless the Lord, O my soul", "Benedic, anima mea, Domino", "Thanksgiving"), (109, "110", "The Lord said to my Lord", "Dixit Dominus", "Vespers"), (112, "113", "Praise the Lord, ye children", "Laudate, pueri", "Vespers"),
    (116, "117", "O praise the Lord, all ye nations", "Laudate Dominum omnes gentes", "Benediction"), (120, "121", "I have lifted up my eyes to the mountains", "Levavi oculos meos", "Travel; Protection"), (126, "127", "Unless the Lord build the house", "Nisi Dominus", "Work; Family"),
    (127, "128", "Blessed are all they that fear the Lord", "Beati omnes", "Family; Marriage"), (133, "134", "Behold now bless ye the Lord", "Ecce nunc benedicite", "Night; Compline"), (138, "139", "Lord, thou hast proved me", "Domine, probasti me", ""),
    (150, "150", "Praise ye the Lord in his holy places", "Laudate Dominum in sanctis ejus", "Praise")]:
    add("psalms", f"psalm-{n}", f"Psalm {n}: {t}", psalms(n), la=la, also=(f"Psalm {heb} (Hebrew numbering); " if heb != str(n) else "") + al)
for n, heb, t, la in [(6, "6", "O Lord, rebuke me not", "Domine, ne in furore"), (31, "32", "Blessed are they whose iniquities", "Beati quorum"), (37, "38", "Rebuke me not, O Lord", "Domine, ne in furore"), (50, "51", "Have mercy on me, O God", "Miserere mei, Deus"),
    (101, "102", "Hear, O Lord, my prayer", "Domine, exaudi orationem meam"), (129, "130", "Out of the depths", "De profundis"), (142, "143", "Hear, O Lord, my prayer", "Domine, exaudi")]:
    add("psalms", f"psalm-{n}", f"Psalm {n}: {t}", psalms(n), la=la, also=(f"Psalm {heb} (Hebrew numbering); " if heb != str(n) else "") + "Penitential psalm; Lent" + ("; Miserere" if n == 50 else ""), tags="penitential")
add("psalms", "seven-penitential-psalms", "The Seven Penitential Psalms", lambda: penitential(), la="Septem psalmi paenitentiales", also="Miserere; Lent; Penance; Confession", tags="penitential")
add("psalms", "benedictus", "Benedictus", psalms(231), la="Benedictus Dominus Deus Israel", also="Canticle of Zachary; Zechariah; Luke 1; Morning", tags="canticle")
add("psalms", "nunc-dimittis", "Nunc Dimittis", psalms(233), la="Nunc dimittis servum tuum", also="Canticle of Simeon; Now thou dost dismiss thy servant; Night; Compline", tags="canticle")
# ---------------------------------------------------------------- Litanies
LX = dict(tags="litany")
add("litanies", "litany-of-loreto", "Litany of Loreto", lambda: loreto(), la="Litaniae Lauretanae", also="Litany of the Blessed Virgin Mary; Litany of Our Lady", **LX,
    note="The books used are of 1909 and 1920, so invocations added later (such as Queen assumed into heaven) are not in it. The Latin has Regina pacis, which the 1909 English does not.")
add("litanies", "litany-of-the-saints", "Litany of the Saints", lambda: saints_litany(), la="Litaniae Sanctorum", also="Rogation days; All Saints", **LX)
add("litanies", "litany-holy-name", "Litany of the Holy Name of Jesus", HA("Litany of the Most Holy Name of Jesus", mode="litany", after=1300, end="Litany of the Sacred Heart of Jesus"), la="Litaniae Sanctissimi Nominis Jesu", **LX)
add("litanies", "litany-sacred-heart", "Litany of the Sacred Heart", HA("Litany of the Sacred Heart of Jesus", mode="litany", after=1300, end="The Litany of Loreto"), la="Litaniae de Sacro Corde Jesu", also="First Friday; June", **LX)
add("litanies", "litany-st-joseph", "Litany of St Joseph (older form)", M("Litany of St. Joseph.", mode="litany"), also="Private devotion", note="A private litany from a book of 1899, before the litany approved in 1909.", **LX)
add("litanies", "litany-passion", "Litany of the Passion", M("Litany of the Passion of Our Lord.", mode="litany", drop=[r"^Jesus Christ\.$"]), also="Lent; Good Friday", **LX)
add("litanies", "litany-holy-family", "Litany of the Holy Family", M("Litany of the Holy Family.", mode="litany"), **LX)
add("litanies", "litany-infant-jesus", "Litany of the Infant Jesus", M("Litany of the Infant Jesus.", mode="litany"), also="Christmas; Holy Childhood", **LX)
add("litanies", "litany-guardian-angel", "Litany of the Guardian Angel", M("Litany of the Holy Guardian Angel.", mode="litany"), **LX)
add("litanies", "litany-providence", "Litany of Divine Providence", G("The Litany.", mode="litany", end="A Prayer", after=8700), also="Trust; Trouble", **LX)
add("litanies", "golden-litany", "The Golden Litany of the Life and Passion", G("The Golden Litany,", mode="litany", end="The Prayers Of St. Bridget.", drop=["^Containing", "^And Passion", "^Briefly Comm"]), also="Life and Passion of Christ", **LX)
add("litanies", "litany-john-vianney", "Litany of St John Vianney", bk("vianney", "(FOR PRIVATE DEVOTION.)", mode="litany", end="NOVENA"), also="Cure of Ars; Priests; Vocations", **LX)
# ---------------------------------------------------------------- Novenas
def nov(cat_id, title, start, end, also=""):
    add("novenas", cat_id, title, lambda: novena("novenas", start, end), also=also, tags="novena")
nov("novena-immaculate-conception", "Novena for the Immaculate Conception", "Novena in Honor of the Immaculate Conception of the Blessed Virgin Mary", "Novena in Honor of the Nativity of the Blessed Virgin Mary", "December 8")
nov("novena-nativity-of-mary", "Novena for the Nativity of Our Lady", "Novena in Honor of the Nativity of the Blessed Virgin Mary", "Novena for the Feast of the Annunciation of the Blessed Virgin Mary", "September 8")
nov("novena-annunciation", "Novena for the Annunciation", "Novena for the Feast of the Annunciation of the Blessed Virgin Mary", "Novena in Honor of the Seven Sorrows of Mary", "March 25; Lady Day")
nov("novena-seven-sorrows", "Novena of the Seven Sorrows", "Novena in Honor of the Seven Sorrows of Mary", "Novena for the Feast of the Assumption of the Blessed Virgin Mary", "Our Lady of Sorrows; September 15")
nov("novena-assumption", "Novena for the Assumption", "Novena for the Feast of the Assumption of the Blessed Virgin Mary", "The Litany of Loreto", "August 15")
add("novenas", "novena-holy-ghost", "Novena to the Holy Ghost", lambda: hg_novena(), also="Holy Spirit; Pentecost; Ascension", tags="novena")
add("novenas", "novena-john-vianney", "Novena to St John Vianney", lambda: days(book("vianney", "BLESSED JOHN BAPTIST VIANNEY.", end=VEND)), also="Cure of Ars; Priests", tags="novena")
add("novenas", "novena-holy-helpers", "Novena to the Fourteen Holy Helpers", lambda: novena("helpers", "Novena to All the Fourteen Holy Helpers", "Prayers of Petition and Intercession"), also="Auxiliary saints", tags="novena")
HN = [("St. George", "st-george", "St George", ""), ("St. Blase", "st-blaise", "St Blaise", "St Blase; Throat; February 3"), ("St. Christophorus", "st-christopher", "St Christopher", "Travel; Travellers; Drivers"),
      ("St. Catherine", "st-catherine", "St Catherine of Alexandria", "Students"), ("St. Barbara", "st-barbara", "St Barbara", "Happy death; Lightning"), ("St. Giles", "st-giles", "St Giles", "Good confession")]
for s, i, t, al in HN:
    add("novenas", "novena-" + i, f"Novena to {t}", (lambda s=s: helper(s)), also=(al + "; " if al else "") + "Fourteen Holy Helpers", tags="novena")
# ---------------------------------------------------------------- Stations, meals
add("stations", "stations-of-the-cross", "Stations of the Cross", lambda: stations(), la="Via Crucis", also="Way of the Cross; Lent; Friday; Passion")
BM = "horas/Appendix/Benedictio mensae"
add("meals", "grace-before-meals", "Grace Before Meals", lambda: grace("Oratio Ante"), la="Benedic, Domine, nos", also="Bless us O Lord and these thy gifts; Blessing of food", tags="basic")
add("meals", "grace-after-meals", "Grace After Meals", lambda: grace("Gratiarum Prandium"), LUXF := P("Fidelium animae"), la="Agimus tibi gratias", also="We give thee thanks almighty God for all thy benefits", tags="basic")
add("meals", "blessing-dinner", "Blessing at Dinner (long form)", lambda: meal("Prandium"), la="Benedictio mensae", also="Oculi omnium; The eyes of all hope in thee; Lunch")
add("meals", "blessing-supper", "Blessing at Supper (long form)", lambda: meal("Coenam"), la="Benedictio mensae", also="Edent pauperes; The poor shall eat; Dinner")
# ---------------------------------------------------------------- Hymns
add("hymns", "jesu-dulcis-memoria", "Jesus, the Very Thought of Thee", D("horas/Tempora/Nat2-0", "Hymnus Vespera"), la="Jesu dulcis memoria", also="St Bernard; Holy Name", tags="hymn")
add("hymns", "o-antiphons", "The O Antiphons", lambda: [b for d in range(17, 24) for b in [("h", f"December {d}")] + do("horas/Psalterium/Special/Major Special", f"Adv Ant {d}")], la="O Sapientia", also="Advent; December 17 to 23; O come Emmanuel; Great antiphons")
add("hymns", "victimae-paschali", "Victimae Paschali", D("missa/Tempora/Pasc0-0", "Sequentia"), la="Victimae paschali laudes", also="Christians to the Paschal Victim; Easter sequence", tags="hymn")
add("hymns", "te-joseph-celebrent", "Te Joseph Celebrent", D("horas/Sancti/03-19", "Hymnus Vespera"), la="Te, Joseph, celebrent", also="St Joseph hymn", tags="hymn")
for i, t, s, al in [("holy-god", "Holy God, We Praise Thy Name", "Holy God, we praise Thy Name", "Te Deum hymn"), ("faith-of-our-fathers", "Faith of Our Fathers", "Faith of our Fathers: living still", "Faber"), ("soul-of-my-saviour", "Soul of My Saviour", "Soul of my Savior sanctify my breast,", "Anima Christi hymn")]:
    add("hymns", i, t, (lambda s=s: hymn(s)), also=al, tags="hymn")

# ---- special assemblies -----------------------------------------------------------------------------------------
def psalm_line(n, v):
    r = []
    for lang in ("Latin", "English"):
        ls = [re.sub(r"^\S+ ", "", l.strip()) for l in open(f"{DO}horas/{lang}/Psalterium/Psalmorum/Psalm{n}.txt", encoding="utf-8-sig") if re.match(v + r"[a-z]? ", l)]
        r.append(re.sub(r" ?[+†]", "", " ".join(ls)) if n == 50 and v == "50:9" else ls[0])
    return [("pair", *r)]
def do_find(path, sub, lang):
    f = f"{DO}{path.split('/',1)[0]}/{lang}/{path.split('/',1)[1]}.txt"
    for l in open(f, encoding="utf-8-sig"):
        if sub in l: return re.sub(r"\s+", " ", re.sub(r"^\s*(?:!x!|[A-Zv]\.)\s*", "", l)).strip()
    raise LookupError(f"{sub} in {f}")
ORD = "missa/Ordo/Ordo"
def pt(sub_la, sub_en, path=ORD): return ("pair", do_find(path, sub_la, "Latin"), do_find(path, sub_en, "English"))
def strip_oremus(b): return ("pair", re.sub(r"^Orémus\. ", "", b[1]), re.sub(r"^Let us pray\. +", "", b[2]))
def leonine():
    g = pt("refúgium nostrum et virtus", "our refuge and our strength")
    c = pt("Cor Jesu sacratíssimum", "Most Sacred Heart of Jesus")
    return [strip_oremus(g), ("sub", "Prayer to St Michael")] + michael() + [("rub", "Three times:"), ("pair", c[1] + "\nR. " + do_find(ORD, "Miserére nobis.", "Latin").split(". ")[-1], c[2] + "\nR. " + do_find(ORD, "Have mercy upon us.", "English"))]
def michael():
    t = lambda x: x
    return [pt("defénde nos in prǽlio", "defend us in the day of battle")]
def non_sum():
    p = pt("Dómine, non sum dignus", "Lord, I am not worthy", "missa/Ordo/Communio")
    return [("rub", "Three times:"), p]
def raw_after(lang, head):
    t = open(f"{DO}missa/{lang}/Ordo/Post.txt", encoding="utf-8-sig").read()
    t = t[t.index(head) + len(head):]; t = re.split(r"\n#", t)[0]
    return [l for l in do_clean(t, lang)]
def post_la(head): return [("p", "\n".join(g)) for g in groups(raw_after("Latin", head))]
def post_pair(a, b): return pairs(raw_after("Latin", a), raw_after("English", b))
def adoro(): return pairs(raw_after("Latin", "#Rhythmus S. Thomæ Aquinatis"), raw_after("English", "#Hymn of St. Thomas Aquinas"))
def benedicite():
    out = []
    for lang in ("Latin", "English"):
        t = open(f"{DO}missa/{lang}/Ordo/Post.txt", encoding="utf-8-sig").read(); t = t[t.index("!Canticum trium"):]
        out.append(do_clean(t[:t.index("\n_")], lang))
    a, b = out
    if len(a) != len(b): raise LookupError("benedicite")
    return [("pair", "\n".join(a[i:i+2]), "\n".join(b[i:i+2])) for i in range(0, len(a), 2)]
def angelus():
    L, E = do(MA, "Advent"), None
    g = [b for b in book("gahan", "The Angelus Domini.", mode="text", end="Should the duties of your state of life afford you leisure, you")]
    t = " ".join(b[1] for b in g if b[0] in ("p",))
    hail = do(PC, "Ave Maria")[0]
    la = groups(do_la(MA, "Advent")); vla = la[1]
    out = []
    def vv(l, e): out.append(("pair", l, e)); out.append(hail)
    vv("\n".join(vla), "V. " + cut(t, "The Angel of the Lord declared unto Mary") .split(":")[0] + ".\nR. " + "And she conceived of the Holy Ghost." if False else
       "V. " + cut(t, "The Angel of the Lord", "unto Mary") + ".\nR. " + cap(cut(t, "and she conceived", "Holy Ghost.")))
    j = vulg("Luke", 1, 38)
    vv("V. " + cut(j, "Ecce", "Dómini") + ".\nR. " + cap(cut(j, "fiat", "tuum")) + ".", "V. " + cut(t, "Behold the handmaid", "Lord") + ".\nR. " + cut(t, "May it be done", "thy word."))
    k = vulg("John", 1, 14)
    vv("V. " + cut(k, "Et Verbum", "factum est") + ".\nR. " + cap(cut(k, "et habitávit", "in nobis")) + ".", "V. " + cut(t, "And the word", "Flesh") + ".\nR. " + cut(t, "And dwelt", "among us."))
    v = do(MA, "Postpentecost")[1]
    out.append(v); out.append(("rub", "Let us pray."))
    c = [x for x in la[-1] if x != "Orémus."]
    out.append(("pair", "\n".join(c), "\n".join(b[1] for b in g if b[1].startswith("Pour forth"))))
    return out
def cap(s): return s[:1].upper() + s[1:]
def subtuum():
    la = [l for l in do_la("horas/Commune/C12", "Ant Completorium_")]
    en = [b for b in book("gahan", "Anthem", mode="litany") if b[1].startswith("We fly")]
    return [("pair", re.sub(r"^Ant\. ", "", la[0]).replace(" * ", " "), en[0][1].split("\n")[0])]
def ave_verum():
    L = lines("gregory"); i = find("gregory", "Ave, ave verum Corpus natum de Maria Virgine:", find("gregory", "Ave Verum Corpus (No. 4)"))
    buf = []
    while L[i].strip(): buf.append(L[i].strip()); i += 1
    buf = [l for k, l in enumerate(buf) if not k or l.lower() != buf[k - 1].lower()]
    return [("p", "\n".join(buf).replace("Ave, ave verum", "Ave verum"))]
def suscipe():
    L = lines("gregory"); i = find("gregory", "Suscipe Domine, universam libertatem meam,"); buf = []
    while L[i].strip(): buf.append(L[i].strip()); i += 1
    la = " ".join(buf)
    for a, b in (("Quid quid", "Quidquid"), ("prorsus voluntate", "prorsus voluntati"), ("poseo", "posco"), ("mihi largitus es id", "mihi largitus es: id")): assert a in la; la = la.replace(a, b)
    return [("pair", la, next(b[1] for b in book("hammer", "OFFERING") if b[1].startswith("Take, O Lord")))]
def come_holy_ghost():
    f = lambda path, sub: do_find(path, sub, "Latin")
    e = [b for b in book("monthly", "Prayer.", after=10560, end="Second Day.") if b[0] == "p"]
    en = [l for b in e for l in b[1].split("\n")]
    o = do_la("missa/Ordo/Suffragium", "Oratio Spiritu")
    v = f("missa/Ordo/OrdoS", "Emitte Spiritum tuum"); T = open(f"{DO}missa/Latin/Ordo/OrdoS.txt", encoding="utf-8-sig").read().split("\n")
    r = next(T[k + 1] for k, l in enumerate(T) if "Emitte Spiritum tuum" in l)
    return [("pair", f("missa/Tempora/Pasc7-0", "reple tuórum corda"), en[0]), ("pair", "V. " + v + "\n" + r.strip(), en[1] + "\n" + en[2]), ("rub", "Let us pray."), ("pair", "\n".join(o), en[3])]
def do_clean_find(x): return x
def before_work_():
    la = do_find("missa/Ordo/Post", "Actiónes nostras", "Latin"); la = cut(la, "Actiónes nostras")
    la = re.split(r"(?<=\.) (?=Per Christum)", la)[0]
    en = [b for b in book("hammer", "Litany of the Saints", mode="text", after=1300) if False] 
    L = " ".join(l.strip() for l in lines("hammer") if l); en = cut(L, "Direct, we beseech Thee, O Lord, our actions", "ended.")
    return [("pair", la, en)] + do(PC, "Per Christum")
def actions_en(): return ""
def itinerarium():
    t = do_raw("horas/Appendix/Itinerarium", "Itinerarium", "Latin"); t = t[t.index("Ant. In viam pacis *"):]
    ant = t.split("\n")[0]; vs = t[t.index("V. Salvos"):t.index("!Oratio.")]; col = t[t.index("$Oremus"):t.index("(sed rubrica monastica dicitur)")]
    out = [("p", ant), ("sub", "Canticle of Zachary")] + psalm(231) + [("p", ant.replace(" * ", " "))] + do(PC, "Kyrie") + do(PC, "Pater noster")
    out += [("p", "\n".join(do_clean(vs, "Latin")))]
    fixes = [("Mitte nobis. D", "Mitte nobis, D"), ("Esto nobis. D", "Esto nobis, D"), ("Vias tuas. D", "Vias tuas, D"), ("valea mus", "valeámus"), ("pro pria", "própria"), ("uni tate", "unitáte"), ("nocto", "nocére")]
    out += [("p", x) for x in do_clean(col, "Latin")]
    out += [("p", "V. Procedámus in pace.\nR. In nómine Dómini. Amen.")] if "V. Procedámus in pace.\nR. In nómine Dómini. Amen." in t else []
    s = [(b[0],) + tuple(_fix(x, fixes) for x in b[1:]) for b in out]
    return s
def _fix(x, fixes):
    for a, b in fixes: x = x.replace(a, b)
    return x
def penitential():
    a = do("horas/Appendix/Septem psalmi paenitentiales", "Septem psalmi paenitentiales") if False else None
    ant = [[l for l in open(f"{DO}horas/{g}/Appendix/Septem psalmi paenitentiales.txt", encoding="utf-8-sig").read().split("\n") if l.startswith("Ant.") and "*" in l][0] for g in ("Latin", "English")]
    out = [("pair", *ant)]
    for n in (6, 31, 37, 50, 101, 129, 142): out += [("h", f"Psalm {n}")] + psalm(n)
    return out + [("pair", ant[0].replace(" * ", " "), ant[1].replace(" * ", " "))]
def loreto():
    L = lines("gregory"); a = find("gregory", "Kyrie eleison. Christe eleison. Kyrie eleison.", 10600); b = find("gregory", "R.  Ut digni efficiamur promissionibus Christi.", a)
    la = ["Kyrie eleison.", "Christe eleison.", "Kyrie eleison.", "Christe audi nos.", "Christe exaudi nos."]; cur = None
    assert norm(L[a]).split(". ")[0] == "Kyrie eleison" and norm(L[a+1]) == "Christe audinos. Christe exaudinos."
    for l in L[a+2:b]:
        m = re.match(r"(Chanters|Chorus|Tutti): +(.*)", l or "")
        if not m: continue
        if m.group(1) == "Chanters": cur = m.group(2).rstrip(",;")
        else: la.append(cur + ", " + m.group(2).rstrip(".;") + ".")
    fx = [("Turis", "Turris"), ("Exaudinos", "exaudi nos,"), ("Parce", "parce"), ("Parce nobis", "parce nobis,"), ("parce nobis Domine", "parce nobis, Domine")]
    la = [_fix(x, fx) for x in la]
    en = [l for b_ in book("hammer", "The Litany of Loreto", mode="litany", after=1300, end="Litany of the Saints") if b_[0] == "p" for l in b_[1].split("\n") if not re.match(r"[VR]\. ", l) and not l.startswith(("In Honor", "_In", "Pour", "Vouchsafe"))]
    pax = [x for x in la if x.startswith("Regina Pacis")]; la = [x for x in la if x not in pax]
    assert en[len(la)-1].startswith("Lamb of God") and "ercy" in en[len(la)-1], en[len(la)-1:]
    en = en[:len(la)]
    if len(la) != len(en): raise LookupError(f"loreto {len(la)} {len(en)}\n" + "\n".join(f"{x} | {y}" for x, y in zip(la, en)))
    k = next(i for i, x in enumerate(la) if x.startswith("Agnus"))
    out = [("pair", "\n".join(la[i:min(i+4, k)]), "\n".join(en[i:min(i+4, k)])) for i in range(0, k, 4)] + [("p", pax[0])] + [("pair", "\n".join(la[k:]), "\n".join(en[k:]))]
    v = do(MA, "Postpentecost")[1]
    return out + [v, ("rub", "Let us pray.")] + [("pair", "\n".join(x for x in do_la("horas/Commune/C11", "Oratio")), "\n".join(do_en("horas/Commune/C11", "Oratio")))]
VEND = "EOF"
def days(blocks):
    out = []
    for b in blocks:
        q = norm(b[1])
        m = re.match(r"(?i)((?:first|second|third|fourth|fifth|sixth|seventh|eighth|ninth|last) day)\b[:.\-\s]*(.*)", q)
        if m and len(q) < 110 and b[0] in ("sub", "p"):
            rest = m.group(2).strip(" .-"); rest = title_case(rest) if rest.isupper() else rest[:1].upper() + rest[1:]
            out.append(("h", m.group(1).title() + (": " + rest if rest else "")))
        else: out.append(b)
    if sum(b[0] == "h" for b in out) != 9: raise LookupError(f"novena has {[b[1] for b in out if b[0]=='h']}")
    return out
def novena(bookname, start, end):
    bl = days(book(bookname, start, end=end, after=find(bookname, start, 160) , drop=[r"^\(1\)", "^To all the faithful", "^Remark", "^_Remark", "^_Note"]) if False else [b for b in book(bookname, start, end=end, after=160)])
    first, name, out, n = {}, None, [], 0
    for b in bl:
        if b[0] == "h": n += 1; name = None
        elif b[0] == "sub" and "(located" not in b[1]: name = b[1].lower()
        elif n == 1 and name and "(located" not in b[1]: first.setdefault(name, []).append(b)
        m = re.match(r"(.*?) \(located", b[1])
        if not m: out.append(b); continue
        k = m.group(1)
        if k.startswith("Litany of Loreto"): out.append(("rub", "Litany of Loreto (under Litanies).")); continue
        keys = {"Litany and Prayers": ["litany", "prayer"]}.get(k, [k.lower()])
        if k == "Litany and Prayers": out.append(("rub", "Litany and prayers as on the first day.")); continue
        got = first.get(k.lower()) or (PREP() if k.startswith("Preparatory") and bookname == "helpers" else None) 
        if not got: raise LookupError(f"{start}: {k} not on the first day: {list(first)}")
        out += [("sub", k)] + got
    return [b for b in out if not re.match(r"_?(Remark|Note|NOTE)|To all the faithful|Indulgences$", b[1])]
def hg_novena():
    """The later days abbreviate the closing prayers (..., etc.): put the full text of the first day in."""
    bl = days(book("monthly", "Novena to the Holy Ghost.", end="SEPTEMBER. THE IMMACULATE HEART OF MARY.")); day1 = bl[:[i for i, b in enumerate(bl) if b[0] == "h"][1]]
    k = next(i for i, b in enumerate(day1) if b[1].startswith("O let us fall"))
    full = {"O let us fall": day1[k:k+3], "Come, Holy Spirit, etc": [b for b in day1 if b[1].startswith("Come, Holy Spirit, fill")], "V. and R. Send": [b for b in day1 if b[1].startswith("V. Send forth")], "May the blessing, etc": [b for b in day1 if b[1].startswith("May the blessing")]}
    out = []
    for b in bl:
        key = next((x for x in full if b[1].startswith(x) and "etc." in b[1]), None)
        if key and not full[key]: raise LookupError(key)
        out += full[key] if key else [b]
    return out
def PREP(): return [b for b in book("helpers", "_For Each of the Following Novenas_", end="I", after=5250)]
def helper(saint):
    name = {"St. Giles": "St. Giles"}.get(saint, saint)
    b = book("helpers", f"Novena in Honor of {name}", after=5290, gap=2)
    pr = book("helpers", "_Prayer_", after=5300, gap=2)
    out = [("sub", "Preparatory Prayer")] + PREP()
    for x in b:
        if x[1].startswith("Preparatory Prayer (loc"): continue
        if x[1].startswith("Prayer (located"): out += [("sub", "Prayer")] + pr; continue
        out.append(x)
    return [("rub", "To be said on nine successive days.")] + out
def stations():
    bl = book("hammer", "The Stations of the Cross", end="Prayer to Our Suffering Redeemer", after=900)
    out = []; o = None
    before = after = None
    for k, b in enumerate(bl):
        if b[1].startswith("Before Every Station"): before = bl[k+1]
        if b[1].startswith("After Every Station"): after = bl[k+1]
    for b in bl:
        m = b[0] == "sub" and re.match(r"(\w+) Station$", b[1])
        if b[1].startswith(("Before Every Station", "After Every Station")) or b in (before, after): continue
        if m:
            if o: out.append(after)
            o = m.group(1); out.append(("h", f"{o} Station")); out.append("BEFORE"); continue
        if out and out[-1] == "BEFORE":
            out[-1] = b; out.append(before); continue
        if o == "Fourteenth" and b[0] == "sub" and "Conclu" in b[1]: out.append(after); o = None; out.append(("h", b[1])); continue
        out.append(b)
    if o: out.append(after)
    if sum(b[0] == "h" and b[1].endswith("Station") for b in out) != 14: raise LookupError("stations")
    return out
def split_end(bl):
    """A collect and its conclusion as two pairs."""
    out = []
    for b in bl:
        x, y = b[1].split("\n"), b[2].split("\n")
        out += [("pair", x[0], y[0]), ("pair", "\n".join(x[1:]), "\n".join(y[1:]))] if len(x) > 1 and len(y) > 1 else [b]
    return out
def saints_litany():
    raw = [do_raw("horas/Psalterium/Special/Preces", "Litania", l).replace("&Dominus_vobiscum1", "") for l in ("Latin", "English")]
    a, b = [r.split("$Pater noster Et") for r in raw]
    out = pairs(do_clean(a[0], "Latin"), do_clean(b[0], "English"), 4) + do(PC, "Pater noster") + [("sub", "Psalm 69")] + psalm(69)
    x, y = a[1].split("&psalm(69)")[1].split("!Oratio"), b[1].split("&psalm(69)")[1].split("!Prayer")
    out += pairs(do_clean(x[0], "Latin"), do_clean(y[0], "English"), 4) + [("rub", "Let us pray.")]
    c = [[l for l in do_clean(re.sub(r"[&$](Dominus_vobiscum|Oremus)", "", q), g) if l not in ("Orémus", "Let us pray.")] for q, g in ((x[1], "Latin"), (y[1], "English"))]
    if len(c[0]) != len(c[1]): raise LookupError(f"collects {len(c[0])} {len(c[1])}")
    i = 0
    while i < len(c[0]):
        j = i + 1
        while j < len(c[0]) and c[0][j].startswith("R. "): j += 1
        out.append(("pair", "\n".join(c[0][i:j]), "\n".join(c[1][i:j]))); i = j
    return out
def grace(sec): return do(BM, sec)
def meal(w):
    def sec(s, lang):
        t = do_raw(BM, s, lang)
        m = re.match(r"@:(.*?):s/(.*)", t)
        return t, m
    def versus(which, lang):
        t = do_raw(BM, f"Versus {which} {w}", lang)
        return [x for x in re.findall(r"s/\\\$REGULAR_VERSUS\d?/(.*?)/(?= |$)", t)]
    a = [versus("Ante", l) for l in ("Latin", "English")]; p = [versus("Post", l) for l in ("Latin", "English")]
    fam = {"Prandium": "Prandium", "Coenam": "Coenam"}[w]; ben = {"Prandium": "Benedictio Ante Prandium", "Coenam": "Benedictio Ante coenam"}[w]
    out = [("h", "Before the meal"), ("pair", "\n".join(a[0]), "\n".join(a[1]))] + do(PC, "Gloria") + do(PC, "Kyrie") + do(PC, "Pater noster") + do(BM, "Oratio Ante") + do(BM, ben)
    post = pairs(*[[x for x in do_clean(re.sub(r"\$Pater totum secreto\n", "", do_raw(BM, "Oratio Post", l)), l)] for l in ("Latin", "English")], chunk=4)
    out += [("h", "After the meal"), ("pair", "\n".join(p[0]), "\n".join(p[1]))] + do(PC, "Gloria") + do(BM, "Gratiarum " + fam) + psalm(116) + do(PC, "Kyrie") + do(PC, "Pater noster") + post
    return out
def hymn(first):
    L = lines("gregory"); i = next(k for k in range(1200, len(L)) if L[k] and norm(L[k]).rstrip(",.;:").lower() == norm(first).rstrip(",.;:").lower() and (L[k-1] or "").strip().rstrip(".") == "1")
    buf, st, out = [], None, []
    while not L[i].startswith(("Page", "-----", "No.")):
        l = L[i].strip()
        if re.fullmatch(r"\d+\.", l) or not l:
            if buf: out.append(("p", "\n".join(buf))); buf = []
        else: buf.append(l)
        i += 1
    if buf: out.append(("p", "\n".join(buf)))
    return out

RUB = {"before-confession": "^(Examine your|Before entering)", "evening-prayers": "^Examine your", "morning-prayers-short": "^(On awaking|After dressing)", "happy-death-litany": "^_Composed", "psalter-of-jesus": "^This Psalter is"}
def tidy(id_, blocks):
    out = []
    for b in blocks:
        if id_ == "examination-of-conscience":
            if b[0] == "sub": b = ("h", b[1])
            elif b[0] == "rub": b = ("sub", b[1].rstrip(".")) if len(b[1]) < 45 and "?" not in b[1] and b[1].endswith(".") else ("p", b[1])
        if b[0] == "p" and id_ in RUB and re.match(RUB[id_], b[1]): b = ("rub", b[1].replace("_", ""))
        if b[0] != "h": b = (b[0],) + tuple(re.sub(r"(?<![^\s(])\+ ", "✠ ", x) for x in b[1:])
        if b[0] == "p" and id_ == "office-of-the-holy-ghost" and re.fullmatch(r"(At|For) [A-Z]\w+\.", b[1]): b = ("h", b[1].rstrip("."))
        out.append(b)
    return out

def cites(it, used, blocks):
    return "; ".join([BOOKS[b][1] for b in used if b in BOOKS] + ([DOCITE] if "do" in used else []))

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--out", default=os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "content"))
    ap.add_argument("--force", action="store_true"); ap.add_argument("--only", default=""); a = ap.parse_args()
    import import_lib
    ob, od = import_lib.book, import_lib.open if hasattr(import_lib, "open") else None
    used = []
    g = globals()
    def track(name, tag):
        f = getattr(import_lib, name)
        def w(*x, **k):
            t = tag or x[0]
            if t not in used: used.append(t)
            return f(*x, **k)
        return w
    g["book"] = track("book", None); g["lines"] = track("lines", None)
    for n in ("do", "do_en", "do_la", "do_raw", "psalm", "vulg"): g[n] = track(n, "do")
    bad = 0; seen = set()
    for it in ITEMS:
        if a.only and not re.search(a.only, it["id"]): continue
        if it["id"] in seen: print("DUP", it["id"]); bad += 1
        seen.add(it["id"]); used.clear()
        try: blocks = [b for p in it["parts"] for b in p()]
        except Exception as e: print("FAIL", it["id"], type(e).__name__, str(e)[:300]); bad += 1; continue
        if it["id"] in ("asperges", "leonine-prayers", "st-michael", "domine-non-sum-dignus", "adoro-te", "benedicite", "aquinas-thanksgiving", "bonaventure-transfige", "before-work") and "do" not in used: used.append("do")
        lic = "Public domain" + (" (book); MIT (Divinum Officium)" if "do" in used and len(used) > 1 else "")
        if used == ["do"]: lic = "MIT (Divinum Officium)"
        meta = dict(id=it["id"], title=it["title"], title_la=it["la"], category=it["cat"], tags=[x for x in it["tags"].split(",") if x], also=[x.strip() for x in it["also"].split(";") if x.strip()],
                    source=cites(it, used, blocks), licence=lic, note=it["note"])
        if not blocks: print("EMPTY", it["id"]); bad += 1; continue
        try: text = dump(meta, tidy(it["id"], blocks)); parse(text, it["id"])
        except Exception as e: print("BADFMT", it["id"], str(e)[:200]); bad += 1; continue
        f = f"{a.out}/prayers/{it['cat']}/{it['id']}.txt"
        if os.path.exists(f) and not a.force: continue
        os.makedirs(os.path.dirname(f), exist_ok=True); open(f, "w", encoding="utf-8").write(text)
    print(len(seen), "items,", bad, "failed"); return 1 if bad else 0
if __name__ == "__main__": sys.exit(main())
