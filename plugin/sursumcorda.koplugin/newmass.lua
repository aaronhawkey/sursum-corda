--[[--
New Mass readings (English, US lectionary) for personal offline reading.

The readings are copyrighted, so none of them ship with this plugin. This module fetches the
user's own copy of a day from the US bishops' site and saves it as a small EPUB in
missal/newmass/ on this device, with the copyright notice and the source address kept.

It is deliberately polite: one request at a time, a pause between requests, at most the next
14 days, and nothing is fetched twice unless asked. It says it is KOReader, and if the site
refuses or asks for a browser check, it stops and reports that; it does not try to get round it.
--]]

local NewMass = {
    base_url = "https://bible.usccb.org",
    rss_path = "/readings.rss",
    user_agent = "KOReader (saves daily readings for offline use)",
    max_days_ahead = 14,
    max_masses = 8,            -- more links than this on one day is not a page we understand
    max_bytes = 3 * 1024 * 1024,
    block_timeout = 15,        -- seconds without any data
    total_timeout = 60,        -- seconds for one page
    pause = 4,                 -- seconds between two requests
}

local DIR = "newmass"
local NBSP = "\194\160"
local DEFAULT_COPYRIGHT = "Lectionary for Mass for Use in the Dioceses of the United States © "
    .. "Confraternity of Christian Doctrine; Psalm refrain © International Committee on English "
    .. "in the Liturgy, Inc. All rights reserved."

local CHALLENGE = "The bishops' site asked for a browser check, so it cannot be read from here."

-- Same look as builder/common.py, plus sense lines.
local CSS = [[
@page { margin: 0 }
body { margin: 0; padding: 0; line-height: 1.25; text-align: left; hyphens: none; }
h1.title { font-size: 1.3em; text-align: center; margin: 0.2em 0 0.1em; font-weight: bold; }
p.subtitle { text-align: center; font-style: italic; margin: 0 0 0.2em; text-indent: 0; }
h2.sec { font-size: 1.1em; text-align: center; margin: 1em 0 0.2em; font-weight: bold; page-break-after: avoid; }
h3.sub { font-size: 1em; text-align: center; margin: 0.7em 0 0.3em; font-weight: normal; font-style: italic; page-break-after: avoid; }
p { margin: 0 0 0.35em; text-indent: 0; }
span.r { font-style: italic; color: #555555; font-size: 0.9em; }
p.cite { font-size: 0.85em; font-style: italic; color: #555555; text-align: center; margin-bottom: 0.4em; page-break-after: avoid; }
p.note { font-size: 0.85em; color: #555555; }
hr { border: 0; border-top: 1px solid #888888; margin: 0.8em 25%; }
h3.alt { border-top: 1px solid #000000; margin: 1.2em 0 0.5em; padding-top: 0.5em; font-weight: bold; }
.para { margin: 0 0 0.6em; }
p.l { margin: 0; padding-left: 1.2em; text-indent: -1.2em; }
p.i1 { padding-left: 2.4em; }
p.i2 { padding-left: 3.6em; }
p.resp { margin: 0.35em 0; }
p.or { text-align: center; font-style: italic; margin: 0.35em 0; }
]]

-- Small helpers ------------------------------------------------------------------------------

local function esc(s)
    return (s:gsub("&", "&amp;"):gsub("<", "&lt;"):gsub(">", "&gt;"):gsub('"', "&quot;"))
end

local function trim(s)
    return (s:gsub(NBSP, " "):gsub("%s+", " "):gsub("^ ", ""):gsub(" $", ""))
end

local ENTITIES = {
    amp = "&", lt = "<", gt = ">", quot = '"', apos = "'", nbsp = NBSP,
    ldquo = "“", rdquo = "”", lsquo = "‘", rsquo = "’", sbquo = "‚", bdquo = "„",
    ndash = "–", mdash = "—", hellip = "…", bull = "•", middot = "·", copy = "©", reg = "®",
    aelig = "æ", AElig = "Æ", oelig = "œ", OElig = "Œ", szlig = "ß", ccedil = "ç", ntilde = "ñ",
    aacute = "á", eacute = "é", iacute = "í", oacute = "ó", uacute = "ú",
    Aacute = "Á", Eacute = "É", Iacute = "Í", Oacute = "Ó", Uacute = "Ú",
    agrave = "à", egrave = "è", igrave = "ì", ograve = "ò", ugrave = "ù",
    auml = "ä", euml = "ë", iuml = "ï", ouml = "ö", uuml = "ü", acirc = "â", ecirc = "ê",
    dagger = "†", sect = "§", para = "¶", frac12 = "½", ensp = " ", emsp = " ", thinsp = " ",
    zwnj = "", zwj = "", shy = "",
}

local function utf8char(n)
    if not n or n == 0 or n > 0x10FFFF or (n >= 0xD800 and n <= 0xDFFF) then return "" end
    if n < 32 and n ~= 9 and n ~= 10 and n ~= 13 then return "" end
    if n < 0x80 then return string.char(n) end
    local floor = math.floor
    if n < 0x800 then return string.char(0xC0 + floor(n / 64), 0x80 + n % 64) end
    if n < 0x10000 then
        return string.char(0xE0 + floor(n / 4096), 0x80 + floor(n / 64) % 64, 0x80 + n % 64)
    end
    return string.char(0xF0 + floor(n / 262144), 0x80 + floor(n / 4096) % 64,
        0x80 + floor(n / 64) % 64, 0x80 + n % 64)
end

local function unescape(s)
    if not s:find("&", 1, true) then return s end
    return (s:gsub("&(#?)([%w]+);?", function(hash, name)
        if hash == "#" then
            local hex = name:match("^[xX](%x+)$")
            local n = hex and tonumber(hex, 16) or tonumber(name:match("^%d+$") or "")
            if n then return utf8char(n) end
            return nil
        end
        return ENTITIES[name]
    end))
end

--- Drops control characters and bytes that are not UTF-8 (they would make the XHTML invalid).
local function cleanText(s)
    s = s:gsub("[%z\1-\8\11\12\14-\31\127]", "")
    if not s:find("[\128-\255]") then return s end
    local out, pos, len = {}, 1, #s
    while pos <= len do
        local e = select(2, s:find("^[\1-\127]+", pos))
            or select(2, s:find("^[\194-\223][\128-\191]", pos))
            or select(2, s:find("^[\224-\239][\128-\191][\128-\191]", pos))
            or select(2, s:find("^[\240-\244][\128-\191][\128-\191][\128-\191]", pos))
        if e then
            out[#out + 1] = s:sub(pos, e)
            pos = e + 1
        else
            pos = pos + 1
        end
    end
    return table.concat(out)
end

local function parseDate(date)
    local y, m, d = tostring(date):match("^(%d%d%d%d)%-(%d%d)%-(%d%d)$")
    if not y then return end
    y, m, d = tonumber(y), tonumber(m), tonumber(d)
    -- noon, so that a change to or from summer time cannot move the day
    local t = os.time{ year = y, month = m, day = d, hour = 12 }
    if not t or os.date("%Y-%m-%d", t) ~= date then return end
    return t, y, m, d
end

local function addDays(date, n)
    local _, y, m, d = parseDate(date)
    return os.date("%Y-%m-%d", os.time{ year = y, month = m, day = d + n, hour = 12 })
end

--- "today" can be replaced in tests.
function NewMass.today()
    return os.date("%Y-%m-%d")
end

local function dateCode(date)
    local y, m, d = date:match("^%d%d(%d%d)%-(%d%d)%-(%d%d)$")
    return m .. d .. y
end

local MONTHS = { january = 1, february = 2, march = 3, april = 4, may = 5, june = 6, july = 7,
    august = 8, september = 9, october = 10, november = 11, december = 12 }
local MONTH_NAMES = { "January", "February", "March", "April", "May", "June", "July", "August",
    "September", "October", "November", "December" }
local DAY_NAMES = { "Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday" }

local function dateFromText(s)
    local iso = s:match("%f[%d]%d%d%d%d%-%d%d%-%d%d")
    if iso then return iso end
    local name, d, y = s:match("(%a+)%s+(%d%d?),?%s+(%d%d%d%d)")
    local m = name and MONTHS[name:lower()]
    if m then return ("%s-%02d-%02d"):format(y, m, tonumber(d)) end
end

local function longDate(date)
    local t, y, m, d = parseDate(date)
    return ("%s, %s %d, %d"):format(DAY_NAMES[tonumber(os.date("%w", t)) + 1], MONTH_NAMES[m], d, y)
end

-- HTML -> tokens -----------------------------------------------------------------------------

local RAW = { script = true, style = true, noscript = true, svg = true, iframe = true,
    template = true, select = true, textarea = true }

--- Calls on_text(text), on_open(name, attrs), on_close(name). Tolerates unquoted attributes,
-- "<" and ">" inside quoted attributes, and stray "<" in text.
local function tokenize(html, on_text, on_open, on_close)
    local pos, len = 1, #html
    while pos <= len do
        local lt = html:find("<", pos, true)
        if not lt then
            on_text(unescape(html:sub(pos)))
            return
        end
        if lt > pos then on_text(unescape(html:sub(pos, lt - 1))) end
        if html:sub(lt, lt + 3) == "<!--" then
            local _, e = html:find("-->", lt + 4, true)
            pos = (e or len) + 1
        elseif html:find("^<[!?]", lt) then
            local e = html:find(">", lt, true)
            pos = (e or len) + 1
        else
            local slash, name, p = html:match("^<(/?)(%a[%w:_-]*)()", lt)
            if not name then
                on_text("<")
                pos = lt + 1
            else
                name = name:lower()
                local attrs = {}
                while true do
                    p = html:match("^[%s/]*()", p)
                    if p > len then break end
                    if html:sub(p, p) == ">" then p = p + 1 break end
                    local key, after = html:match("^([^%s=>/]+)%s*()", p)
                    if not key then
                        p = p + 1
                    else
                        p = after
                        local value = ""
                        local vs = html:match("^=%s*()", p)
                        if vs then
                            local q = html:sub(vs, vs)
                            if q == '"' or q == "'" then
                                local e = html:find(q, vs + 1, true) or len + 1
                                value, p = html:sub(vs + 1, e - 1), e + 1
                            else
                                value, p = html:match("^([^%s>]*)()", vs)
                            end
                        end
                        attrs[key:lower()] = unescape(value)
                    end
                end
                pos = p
                if slash == "/" then
                    on_close(name)
                else
                    on_open(name, attrs)
                    if RAW[name] then
                        local e = html:lower():find("</" .. name, pos, true)
                        local gt = e and html:find(">", e, true)
                        pos = (gt or len) + 1
                    end
                end
            end
        end
    end
end

-- Page -> day --------------------------------------------------------------------------------

local BLOCK = { p = true, div = true, li = true, ul = true, ol = true, blockquote = true,
    section = true, article = true, header = true, table = true, tr = true, td = true,
    h1 = true, h2 = true, h3 = true, h4 = true, h5 = true, h6 = true }
local SECTION_NAMES = { "reading", "psalm", "alleluia", "gospel", "sequence", "epistle", "canticle",
    "verse before", "acclamation", "passion" }
-- Page furniture; the readings never continue inside these.
local FURNITURE = { "b%-button", "b%-pager", "b%-signup", "b%-title", "b%-note", "breadcrumb" }

local function looksLikeSection(name)
    name = name:lower()
    if #name > 90 then return false end
    if name == "or" or name:match("^or%W") then return true end
    for _, word in ipairs(SECTION_NAMES) do
        if name:find(word, 1, true) then return true end
    end
    return false
end

local function isOr(text)
    return text:lower():match("^[%p%s]*or[%p%s]*$") ~= nil
end

local function sectionKind(name)
    name = name:lower()
    if name:find("gospel", 1, true) and not name:find("before", 1, true) then return "gospel" end
    if name:find("psalm", 1, true) or name:find("canticle", 1, true) then return "psalm" end
    if name:find("alleluia", 1, true) or name:find("before the gospel", 1, true)
        or name:find("acclamation", 1, true) then return "verse" end
    return "reading"
end

--- Collects text into paragraphs of lines; a line is a list of runs {t=, b=, i=, a=}.
local function newCollector()
    local c = { paras = {}, bold = 0, ital = 0 }
    local para, line = {}, {}
    function c.text(s)
        if s ~= "" then
            line[#line + 1] = { t = s, b = c.bold > 0, i = c.ital > 0, a = c.href }
        end
    end
    function c.br()
        para[#para + 1] = line
        line = {}
    end
    function c.para()
        if #line > 0 then c.br() end
        if #para > 0 then
            c.paras[#c.paras + 1] = para
            para = {}
        end
    end
    return c
end

--- Turns raw runs into a clean line: { runs, text, indent (count of leading nbsp), link }.
local function cleanLine(runs)
    local out, all, indent, started, link = {}, {}, 0, false, true
    for _, r in ipairs(runs) do
        local t = cleanText(r.t):gsub("[ \t\r\n]+", " ")
        if not started then
            local pos = 1
            while true do
                if t:sub(pos, pos) == " " then
                    pos = pos + 1
                elseif t:sub(pos, pos + 1) == NBSP then
                    pos = pos + 2
                    indent = indent + 1
                else
                    break
                end
            end
            t = t:sub(pos)
        end
        t = t:gsub(NBSP, " "):gsub(" +", " ")
        if started and t:sub(1, 1) == " " and all[#all]:sub(-1) == " " then t = t:sub(2) end
        if t ~= "" then
            started = true
            if t ~= " " and not (r.a and r.a:find("/bible/", 1, true)) then link = false end
            out[#out + 1] = { t = t, b = r.b, i = r.i }
            all[#all + 1] = t
        end
    end
    -- trailing space
    while #out > 0 do
        out[#out].t = out[#out].t:gsub(" +$", "")
        if out[#out].t ~= "" then break end
        out[#out] = nil
    end
    local text = trim(table.concat(all))
    return { runs = out, text = text, indent = indent, link = link and text ~= "" }
end

--- First characters of a list of runs are dropped (n bytes).
local function dropBytes(runs, n)
    local out = {}
    for _, r in ipairs(runs) do
        if n >= #r.t then
            n = n - #r.t
        else
            out[#out + 1] = { t = r.t:sub(n + 1), b = r.b, i = r.i }
            n = 0
        end
    end
    while out[1] do
        out[1].t = out[1].t:gsub("^ +", "")
        if out[1].t ~= "" then break end
        table.remove(out, 1)
    end
    return out
end

--- Paragraphs -> blocks: para{lines}, or, alt{label, cite}.
local function buildBlocks(section, paras)
    local flat = {}
    for _, para in ipairs(paras) do
        for _, raw in ipairs(para) do flat[#flat + 1] = cleanLine(raw) end
        flat[#flat + 1] = false -- paragraph break
    end
    local blocks, cur = {}, nil
    local function flush()
        if cur and #cur.lines > 0 then
            local min, indented
            for k, l in ipairs(cur.lines) do
                if not l.resp and (not min or l.indent < min) then min = l.indent end
                if k > 1 and l.indent > 0 then indented = true end
            end
            -- Only the first line indented: a leftover of the site's layout, not poetry.
            if not indented then min = cur.lines[1].indent end
            for _, l in ipairs(cur.lines) do
                local n = l.resp and 0 or math.max(0, l.indent - (min or 0))
                l.level = n >= 7 and 2 or n >= 2 and 1 or 0
                l.indent = nil
            end
            blocks[#blocks + 1] = cur
        end
        cur = nil
    end
    local i, chars = 1, 0
    local function nextLine(k)
        k = k + 1
        while k <= #flat and (flat[k] == false or flat[k].text == "") do k = k + 1 end
        return flat[k], k
    end
    while i <= #flat do
        local l = flat[i]
        if not l or l.text == "" then
            flush()
        elseif isOr(l.text) then
            flush()
            local nxt, k = nextLine(i)
            if nxt and nxt.link then
                blocks[#blocks + 1] = { type = "alt", label = "Or", cite = nxt.text }
                i = k
            elseif nxt and chars > 0 then
                blocks[#blocks + 1] = { type = "or" }
            end
        elseif l.link then
            flush()
            local label = l.text:match("^[Oo][Rr]:? +(.+)$")
            if chars == 0 and not section.cite then
                section.cite = l.text
            else
                blocks[#blocks + 1] = { type = "alt", label = label and "Or" or nil, cite = label or l.text }
            end
        else
            -- "Or <link>" in one line
            local first = l.runs[1]
            local cite = first and first.b and l.text:match("^[Oo][Rr]:? +(%d? ?%a[%a ]+%d+:%d[%d%a%s,;:–—-]*)$")
            if cite then
                flush()
                blocks[#blocks + 1] = { type = "alt", label = "Or", cite = cite }
            else
                cur = cur or { type = "para", lines = {} }
                local full = {}
                for _, r in ipairs(l.runs) do full[#full + 1] = r.t end
                full = table.concat(full)
                local head = full:match("^R%.") or full:match("^R/%.?") or full:match("^℟%.?")
                if head then
                    l.resp = true
                    l.runs = dropBytes(l.runs, #head)
                    local rest = full:sub(#head + 1):gsub("^ +", "")
                    local ref = rest:match("^%b()")
                    -- "(cf. 1)", "(2a)", "(Lk 2:11)": a reference; anything longer is text
                    if ref and #ref <= 40 and ref:find("%d") then
                        l.ref = ref
                        l.runs = dropBytes(l.runs, #ref)
                    end
                    for _, r in ipairs(l.runs) do r.b = true end
                end
                cur.lines[#cur.lines + 1] = l
                chars = chars + #l.text
            end
        end
        i = i + 1
    end
    flush()
    section.chars = chars
    return blocks
end

--- A bot-protection page instead of the readings.
local function isChallengeTitle(html)
    local title = (html:match("<[tT][iI][tT][lL][eE][^>]*>(.-)</") or ""):lower()
    return title:find("just a moment", 1, true) or title:find("attention required", 1, true)
        or title:find("access denied", 1, true) or title:find("human verification", 1, true)
        or title:find("captcha", 1, true)
end

--- Weaker signs, which can also be in the scripts of a good page: only ask when nothing was found.
local function isChallenge(html)
    local head = html:sub(1, 20000):lower()
    return isChallengeTitle(html)
        or head:find("cf-chl", 1, true) or head:find("_cf_chl", 1, true)
        or head:find("_incapsula_", 1, true) or head:find("awswaf", 1, true)
end

--- Splits a /bible/readings/ link into date code and suffix ("Night"), or a memorial link.
local function readingsLink(href)
    local name = href:match("/bible/readings/([%w%-_%%%.]+)%.cfm")
    if not name then return end
    local code, suffix = name:match("^(%d%d%d%d%d%d)[-_]?(.*)$")
    if code then return { name = name, code = code, suffix = suffix } end
    return { name = name }
end

--[[--
Parses a readings page (or, with opts.fragment, the HTML inside an RSS item).

Returns { title, subtitle, date, lectionary, sections, masses, others, copyright }, or nil, error, kind.
  sections: { name, cite, kind, alternative, blocks = { {type="para", lines}, {type="or"}, {type="alt", label, cite} } }
  masses:   links to this day's Masses on their own pages { label, name, code, suffix }
  others:   names of optional memorials etc. that have their own readings
--]]
function NewMass.parse(html, opts)
    opts = opts or {}
    if type(html) ~= "string" or html == "" then return nil, "The page was empty.", "parse" end
    if not opts.fragment then
        if isChallengeTitle(html) then return nil, CHALLENGE, "blocked" end
        if not html:sub(-4000):lower():find("</html", 1, true) then
            return nil, "The page did not load completely.", "incomplete"
        end
    end
    local day = { sections = {}, masses = {}, others = {} }
    local section, collector           -- being read
    local heading                      -- { name=, cite=, tag= } while inside a section heading
    local address                      -- inside p.address
    local furniture                    -- depth of divs inside page furniture
    local lectionary                   -- depth of divs inside div.b-lectionary
    local pager                        -- inside ul.pager
    local h2, para, link, time_text    -- text buffers
    local page_title
    local seen_links = {}
    local stopped = false

    local function closeSection()
        if section then
            collector.para()
            section.blocks = buildBlocks(section, collector.paras)
            section, collector = nil, nil
        end
    end
    local function openSection(name, cite)
        closeSection()
        name = trim(name):gsub(":$", "")
        cite = trim(cite)
        section = { name = name, kind = sectionKind(name), cite = cite ~= "" and cite or nil }
        if name:lower():match("^or$") or name:lower():match("^or%W") then
            section.alternative = #day.sections > 0
        end
        collector = newCollector()
        day.sections[#day.sections + 1] = section
    end
    local function addLink(l)
        local text = trim(cleanText(l.text))
        local r = readingsLink(l.href)
        if not r or text == "" then return end
        r.label = text
        if r.code and r.suffix ~= "" then
            local old = seen_links[r.name]
            if old then
                -- the same Mass is linked twice; the shorter label is the plain one
                if #text < #old.label then old.label = text end
            else
                seen_links[r.name] = r
                day.masses[#day.masses + 1] = r
            end
        elseif not r.code and not seen_links[r.name] then
            seen_links[r.name] = r
            day.others[#day.others + 1] = text
        end
    end

    local function onText(s)
        if stopped then return end
        if time_text then time_text = time_text .. s end
        if page_title then page_title = page_title .. s end
        if link then link.text = link.text .. s end
        if h2 then h2[#h2] = h2[#h2] .. s end
        if para then para = para .. s end
        if heading then
            if link then heading.cite = heading.cite .. s else heading.name = heading.name .. s end
        elseif address then
            address = address .. s
        elseif collector and not furniture then
            collector.text(s)
        end
    end

    local function onOpen(name, attrs)
        if stopped then return end
        local class = " " .. (attrs.class or "") .. " "
        if name == "title" and not day.page_title then
            page_title = ""
        elseif name == "footer" then
            closeSection()
        end
        if name == "div" then
            if furniture then
                furniture = furniture + 1
            else
                for _, pat in ipairs(FURNITURE) do
                    if class:find("%s" .. pat) then
                        closeSection()
                        furniture = 1
                        break
                    end
                end
            end
            if lectionary then
                lectionary = lectionary + 1
            elseif class:find("%sb%-lectionary") then
                closeSection()
                lectionary = 1
            end
        end
        if name == "ul" and class:find(" pager ", 1, true) then pager = true end
        if name == "time" and not day.date then
            day.date = attrs.datetime and dateFromText(attrs.datetime)
            if not day.date then time_text = "" end
        end
        if name == "a" then
            link = { href = attrs.href or "", text = "" }
            if collector then collector.href = attrs.href end
        end
        if name == "br" then
            if h2 then h2[#h2 + 1] = "" end
            if heading then
                heading.name = heading.name .. " "
            elseif address then
                address = address .. " "
            elseif collector and not furniture then
                collector.br()
            end
            return
        end
        if lectionary and name == "h2" and not day.title then
            h2 = { "" }
        elseif name:match("^h[2-6]$") and not furniture and not lectionary then
            heading = { tag = name, name = "", cite = "", class = class }
        elseif name == "p" then
            if lectionary or furniture then para = "" end
            if section and class:find("%saddress") then
                collector.para()
                address = ""
                return
            end
        end
        if collector and not heading and not address then
            if BLOCK[name] then collector.para() end
            if name == "b" or name == "strong" then collector.bold = collector.bold + 1 end
            if name == "i" or name == "em" then collector.ital = collector.ital + 1 end
        end
    end

    local function onClose(name)
        if stopped then return end
        if name == "title" and page_title then
            day.page_title = trim(cleanText(page_title)):gsub("%s*|%s*USCCB$", "")
            page_title = nil
        elseif name == "time" and time_text then
            day.date = dateFromText(trim(time_text))
            time_text = nil
        elseif name == "a" and link then
            if not pager then addLink(link) end
            link = nil
            if collector then collector.href = nil end
        elseif name == "ul" then
            pager = nil
        elseif name == "main" then
            closeSection()
        end
        if name == "div" then
            if furniture then
                furniture = furniture > 1 and furniture - 1 or nil
            end
            if lectionary then
                lectionary = lectionary > 1 and lectionary - 1 or nil
            end
        end
        if name == "h2" and h2 then
            local parts = {}
            for _, s in ipairs(h2) do
                s = trim(cleanText(s))
                if s ~= "" then parts[#parts + 1] = s end
            end
            day.title = parts[1]
            if #parts > 1 then day.subtitle = table.concat(parts, " – ", 2) end
            h2 = nil
            return
        end
        if heading and name == heading.tag then
            local h = heading
            heading = nil
            local text = trim(cleanText(h.name))
            if text == "" then return end
            if looksLikeSection(text) or h.class:find(" name ", 1, true) then
                openSection(text, cleanText(h.cite))
            elseif section then
                collector.text(text)
                collector.para()
            end
            return
        end
        if name == "p" then
            if para then
                local text = trim(cleanText(para))
                para = nil
                if lectionary and text:find("^Lectionary") then
                    day.lectionary = text
                end
                if furniture and text:lower():find("copyright", 1, true) and #text > 40 then
                    day.copyright = text
                end
            end
            if address then
                local text = trim(cleanText(address)):gsub("[%.,;]$", "")
                address = nil
                if text ~= "" and section then section.cite = text end
                return
            end
        end
        if collector then
            if BLOCK[name] then collector.para() end
            if name == "b" or name == "strong" then collector.bold = math.max(0, collector.bold - 1) end
            if name == "i" or name == "em" then collector.ital = math.max(0, collector.ital - 1) end
        end
    end

    tokenize(html, onText, onOpen, onClose)
    closeSection()

    -- Drop headings without any text.
    local sections, readable, gospel = {}, 0, false
    for _, s in ipairs(day.sections) do
        if s.chars > 0 then
            sections[#sections + 1] = s
            readable = readable + 1
            if s.kind == "gospel" then gospel = true end
        end
    end
    if sections[1] then sections[1].alternative = nil end
    day.sections = sections
    day.title = day.title or day.page_title
    if readable > 0 and not (gospel and readable >= 2) then
        return nil, "The page did not have all the readings.", "incomplete"
    end
    if readable == 0 and #day.masses == 0 then
        if not opts.fragment and isChallenge(html) then return nil, CHALLENGE, "blocked" end
        return nil, "No readings were found on the page.", "parse"
    end
    return day
end

--- Finds the requested day in the RSS feed. Returns the same as parse(), or nil, error.
function NewMass.parseFeed(xml, date)
    local code = dateCode(date)
    local copyright
    for item in xml:gmatch("<item[%s>].-</item>") do
        local function field(tag)
            local s = item:match("<" .. tag .. "[^>]*>(.-)</" .. tag .. ">")
            if not s then return end
            local cdata = s:match("^%s*<!%[CDATA%[(.-)%]%]>%s*$")
            return cdata or unescape(s)
        end
        local where = (field("link") or "") .. " " .. (field("guid") or "")
        local hit = where:find("/readings/" .. code .. ".cfm", 1, true)
        if not hit and not where:find("/readings/%d%d%d%d%d%d") then
            -- no usable link: go by a date in the title
            hit = dateFromText(field("title") or "") == date
        end
        local body = hit and field("description")
        if body then
            local cut = body:find("%-%s*%-%s*%-")
            if cut then
                copyright = trim(cleanText(unescape((body:sub(cut):gsub("<[^>]*>", " ")):gsub("^[%s%-]+", ""))))
                body = body:sub(1, cut - 1)
            end
            local day, err, kind = NewMass.parse(body, { fragment = true })
            if not day then return nil, err, kind end
            if #day.sections == 0 then return nil, "The feed only links to this day.", "parse" end
            day.masses = {}
            day.date = date
            day.title = trim(cleanText(unescape(field("title") or "")))
            if day.title == "" or dateFromText(day.title) then day.title = "Daily Readings" end
            if copyright and copyright:lower():find("copyright", 1, true) then day.copyright = copyright end
            return day
        end
    end
    return nil, "This day is not in the feed.", "notfound"
end

-- Day -> EPUB --------------------------------------------------------------------------------

local function renderLine(l)
    local class = "l" .. (l.level and l.level > 0 and " i" .. l.level or "") .. (l.resp and " resp" or "")
    local out = { '<p class="', class, '">' }
    if l.resp then out[#out + 1] = '<span class="r">℟.</span> ' end
    if l.ref then out[#out + 1] = '<span class="r">' .. esc(l.ref) .. "</span> " end
    for _, r in ipairs(l.runs) do
        local t = esc(r.t)
        if r.i then t = "<i>" .. t .. "</i>" end
        if r.b then t = "<b>" .. t .. "</b>" end
        out[#out + 1] = t
    end
    out[#out + 1] = "</p>\n"
    return table.concat(out)
end

--- Returns the XHTML body and the table of contents { {title, anchor, sub={...}} }.
local function render(day, date, label, source)
    local out, toc, n = {}, {}, 0
    local function add(...) out[#out + 1] = table.concat({ ... }) end
    local function anchor(title, sub)
        n = n + 1
        local e = { title = title, anchor = "s" .. n, sub = {} }
        if sub and toc[#toc] then
            table.insert(toc[#toc].sub, e)
        else
            toc[#toc + 1] = e
        end
        return e.anchor
    end
    add('<h1 class="title">', esc(day.title or "Daily Readings"), "</h1>\n")
    if day.subtitle or label then
        add('<p class="subtitle">', esc(day.subtitle or label), "</p>\n")
    end
    add('<p class="subtitle">', esc(longDate(date)), "</p>\n")
    if day.lectionary then add('<p class="cite">', esc(day.lectionary), "</p>\n") end
    for _, s in ipairs(day.sections) do
        if s.alternative then
            local title = s.name .. (s.cite and (": " .. s.cite) or "")
            add('<h3 class="sub alt" id="', anchor(title, true), '">', esc(title), "</h3>\n")
        else
            add('<h2 class="sec" id="', anchor(s.name), '">', esc(s.name), "</h2>\n")
            if s.cite then add('<p class="cite">', esc(s.cite), "</p>\n") end
        end
        for _, b in ipairs(s.blocks) do
            if b.type == "alt" then
                local title = (b.label and b.label .. ": " or "") .. b.cite
                add('<h3 class="sub alt" id="', anchor(title, true), '">', esc(title), "</h3>\n")
            elseif b.type == "or" then
                add('<p class="or">or</p>\n')
            else
                add('<div class="para">')
                for _, l in ipairs(b.lines) do add(renderLine(l)) end
                add("</div>\n")
            end
        end
    end
    add("<hr/>\n")
    for _, name in ipairs(day.others) do
        add('<p class="note">Also has readings of its own today: ', esc(name), "</p>\n")
    end
    add('<p class="note">', esc(day.copyright or DEFAULT_COPYRIGHT), "</p>\n")
    add('<p class="note">Saved for personal use from ', esc(source), "</p>\n")
    return table.concat(out), toc
end

local function epubFiles(day, date, label, source)
    local body, toc = render(day, date, label, source)
    local title = esc((day.title or "Daily Readings") .. " (" .. date .. ")")
    local uid = esc("missal-newmass-" .. source:gsub("^%a+://[^/]+", ""))
    local n, depth = 0, 1
    local function nav(entries)
        local out = {}
        for _, e in ipairs(entries) do
            n = n + 1
            local k = n
            if #e.sub > 0 then depth = 2 end
            out[#out + 1] = ('<navPoint id="n%d" playOrder="%d"><navLabel><text>%s</text></navLabel>'
                .. '<content src="t.xhtml#%s"/>%s</navPoint>'):format(k, k, esc(e.title), e.anchor, nav(e.sub))
        end
        return table.concat(out)
    end
    local navmap = nav(toc)
    return {
        { "mimetype", "application/epub+zip" },
        { "META-INF/container.xml", '<?xml version="1.0"?>\n<container version="1.0" '
            .. 'xmlns="urn:oasis:names:tc:opendocument:xmlns:container"><rootfiles><rootfile '
            .. 'full-path="content.opf" media-type="application/oebps-package+xml"/></rootfiles></container>' },
        { "content.opf", '<?xml version="1.0" encoding="utf-8"?>\n<package xmlns="http://www.idpf.org/2007/opf" '
            .. 'version="2.0" unique-identifier="id"><metadata xmlns:dc="http://purl.org/dc/elements/1.1/">'
            .. '<dc:identifier id="id">' .. uid .. "</dc:identifier><dc:title>" .. title .. "</dc:title>"
            .. "<dc:creator>Missal</dc:creator><dc:language>en</dc:language><dc:rights>"
            .. esc(day.copyright or DEFAULT_COPYRIGHT) .. "</dc:rights></metadata><manifest>"
            .. '<item id="ncx" href="toc.ncx" media-type="application/x-dtbncx+xml"/>'
            .. '<item id="t" href="t.xhtml" media-type="application/xhtml+xml"/>'
            .. '<item id="c" href="s.css" media-type="text/css"/></manifest>'
            .. '<spine toc="ncx"><itemref idref="t"/></spine></package>' },
        { "toc.ncx", '<?xml version="1.0" encoding="utf-8"?>\n<ncx xmlns="http://www.daisy.org/z3986/2005/ncx/" '
            .. 'version="2005-1"><head><meta name="dtb:uid" content="' .. uid .. '"/><meta name="dtb:depth" content="'
            .. depth .. '"/></head><docTitle><text>' .. title .. "</text></docTitle><navMap>" .. navmap
            .. "</navMap></ncx>" },
        { "s.css", CSS },
        { "t.xhtml", '<?xml version="1.0" encoding="utf-8"?>\n<!DOCTYPE html PUBLIC "-//W3C//DTD XHTML 1.1//EN" '
            .. '"http://www.w3.org/TR/xhtml11/DTD/xhtml11.dtd">\n<html xmlns="http://www.w3.org/1999/xhtml" '
            .. 'xml:lang="en"><head><title>' .. title .. '</title><link rel="stylesheet" type="text/css" '
            .. 'href="s.css"/></head><body id="top">\n' .. body .. "</body></html>" },
    }
end

-- Files --------------------------------------------------------------------------------------

local function lfs()
    return require("libs/libkoreader-lfs")
end

local function sync(path)
    pcall(function()
        local f = io.open(path, "r+b")
        if f then
            require("ffi/util").fsyncOpenedFile(f)
            f:close()
        end
    end)
end

--- Writes an EPUB to path (a temporary name) and reads it back, as a full disk is only seen then.
local function writeEpub(path, files)
    local Archiver = require("ffi/archiver")
    local writer = Archiver.Writer:new{}
    if not writer:open(path, "epub") then return false end
    local ok = true
    for i, f in ipairs(files) do
        writer:setZipCompression(i == 1 and "store" or "deflate")
        ok = ok and writer:addFileFromMemory(f[1], f[2])
    end
    writer:close()
    if ok then
        local last = files[#files]
        local reader = Archiver.Reader:new()
        ok = reader:open(path)
        if ok then
            for _ in reader:iterate() do end -- luacheck: ignore 542
            ok = reader:extractToMemory(last[1]) == last[2]
            reader:close()
        end
    end
    if not ok then
        os.remove(path)
        return false
    end
    sync(path)
    return true
end

local function writeAtomic(path, data)
    local tmp = path .. ".tmp"
    local f = io.open(tmp, "wb")
    if not f then return false end
    local ok = f:write(data)
    ok = f:close() and ok
    if ok then sync(tmp) end
    if not ok or not os.rename(tmp, path) then
        os.remove(tmp)
        return false
    end
    return true
end

local function readManifest(missal_dir, date)
    local f = io.open(missal_dir .. "/" .. DIR .. "/" .. date .. ".json", "rb")
    if not f then return end
    local data = f:read("*a")
    f:close()
    local ok, t = pcall(function() return require("json").decode(data) end)
    if ok and type(t) == "table" and type(t.masses) == "table" then return t end
end

--- "2026-12-25-night.epub" -> date, "night"; nil when it is not one of our files.
local function ownFile(name)
    local date, rest = name:match("^(%d%d%d%d%-%d%d%-%d%d)(.*)$")
    if not date then return end
    if rest == ".json" or rest == ".json.tmp" then return date end
    local suffix = rest:match("^%-?([%l%d]*)%.epub$") or rest:match("^%-?([%l%d]*)%.epub%.tmp$")
        or rest:match("^%-?([%l%d]*)%.sdr$")
    if suffix then return date, suffix end
end

--- Saved files for a date: { {label=, file=, title=}, ... }, in the order of the site.
function NewMass.list(missal_dir, date)
    local out = {}
    if not missal_dir or not parseDate(date) then return out end
    local dir = missal_dir .. "/" .. DIR
    local attributes = lfs().attributes
    local manifest = readManifest(missal_dir, date)
    if manifest then
        for _, m in ipairs(manifest.masses) do
            local name = type(m) == "table" and type(m.file) == "string" and m.file:match("([^/]+)$")
            if name and ownFile(name) == date and attributes(dir .. "/" .. name, "mode") == "file" then
                out[#out + 1] = { label = m.label or m.title or "Mass readings", title = m.title,
                    file = DIR .. "/" .. name }
            end
        end
        return out
    end
    -- No list (damaged or lost): show what is there.
    if attributes(dir, "mode") == "directory" then
        for name in lfs().dir(dir) do
            local d, suffix = ownFile(name)
            if d == date and name:match("%.epub$") then
                local label = suffix ~= "" and suffix:gsub("^%l", string.upper) or "Mass readings"
                out[#out + 1] = { label = label, file = DIR .. "/" .. name }
            end
        end
        table.sort(out, function(a, b) return a.file < b.file end)
    end
    return out
end

--- Removes saved readings older than keep_from_date; only files this module made.
function NewMass.cleanup(missal_dir, keep_from_date)
    if not missal_dir or not parseDate(keep_from_date) then return 0 end
    local dir = missal_dir .. "/" .. DIR
    if lfs().attributes(dir, "mode") ~= "directory" then return 0 end
    local doomed, n = {}, 0
    for name in lfs().dir(dir) do
        local date = ownFile(name)
        if date and date < keep_from_date then doomed[#doomed + 1] = name end
    end
    for _, name in ipairs(doomed) do
        local path = dir .. "/" .. name
        local mode = lfs().symlinkattributes(path, "mode")
        if mode == "file" then
            if os.remove(path) and name:match("%.epub$") then n = n + 1 end
        elseif mode == "directory" and name:match("%.sdr$") then
            -- KOReader's reading position for one of our files
            for f in lfs().dir(path) do
                if f:match("^metadata%.epub%.lua") then os.remove(path .. "/" .. f) end
            end
            lfs().rmdir(path) -- stays if anything else is in it
        end
    end
    return n
end

-- Network ------------------------------------------------------------------------------------

local function gunzip(data, limit)
    local ffi = require("ffi")
    require("ffi/zlib_h")
    pcall(ffi.cdef, [[
typedef struct missal_z_stream {
  const unsigned char *next_in; unsigned int avail_in; unsigned long total_in;
  unsigned char *next_out; unsigned int avail_out; unsigned long total_out;
  const char *msg; void *state; void *zalloc; void *zfree; void *opaque;
  int data_type; unsigned long adler; unsigned long reserved;
} missal_z_stream;
int inflateInit2_(missal_z_stream *, int, const char *, int);
int inflate(missal_z_stream *, int);
int inflateEnd(missal_z_stream *);
]])
    local z = ffi.loadlib("z", 1)
    local s = ffi.new("missal_z_stream")
    s.next_in, s.avail_in = data, #data
    -- 47 = 15 + 32: zlib or gzip header, whichever is there
    if z.inflateInit2_(s, 47, "1.2.11", ffi.sizeof(s)) ~= 0 then return end
    local buf = ffi.new("unsigned char[?]", 65536)
    local out, total, r = {}, 0, 0
    while r == 0 do
        s.next_out, s.avail_out = buf, 65536
        r = z.inflate(s, 0)
        local n = 65536 - s.avail_out
        total = total + n
        if total > limit then r = -100 break end
        if n > 0 then out[#out + 1] = ffi.string(buf, n) end
        if r == 0 and n == 0 then break end
    end
    z.inflateEnd(s)
    if r == 1 then return table.concat(out) end -- Z_STREAM_END: complete
end

local last_request = 0

--- One GET. Returns body, final_url | nil, error, kind.
-- kind: offline, timeout, blocked, notfound, server, incomplete, toolarge
function NewMass.get(url)
    local http = require("socket.http")
    local socket = require("socket")
    local socket_url = require("socket.url")
    local has_util, socketutil = pcall(require, "socketutil")
    local host = socket_url.parse(url).host
    for _ = 1, 5 do
        local wait = NewMass.pause - (socket.gettime() - last_request)
        if wait > 0 and wait <= NewMass.pause then socket.sleep(wait) end

        local chunks, size, problem = {}, 0, nil
        local deadline = socket.gettime() + NewMass.total_timeout
        local function sink(chunk)
            if chunk then
                size = size + #chunk
                if size > NewMass.max_bytes then problem = "toolarge" return nil, problem end
                if socket.gettime() > deadline then problem = "timeout" return nil, problem end
                chunks[#chunks + 1] = chunk
            end
            return 1
        end
        if has_util then
            socketutil:set_timeout(NewMass.block_timeout, NewMass.total_timeout)
        else
            http.TIMEOUT = NewMass.block_timeout
        end
        local called, code, headers, status = pcall(function()
            return socket.skip(1, http.request{
                url = url, method = "GET", sink = sink, redirect = false,
                headers = {
                    ["user-agent"] = NewMass.user_agent,
                    ["accept"] = "text/html,application/xhtml+xml,application/rss+xml",
                    ["accept-encoding"] = "identity",
                },
            })
        end)
        if has_util then socketutil:reset_timeout() end
        last_request = socket.gettime()

        if problem == "toolarge" then
            return nil, "The page was far larger than expected.", "toolarge"
        end
        if not called then code, headers = "error", nil end
        if type(code) ~= "number" or not headers then
            code = tostring(code)
            if problem == "timeout" or code == "timeout" or code == "wantread" or code == "sink timeout" then
                return nil, "The bishops' site took too long to answer.", "timeout"
            elseif size > 0 or code == "closed" then
                return nil, "The connection broke off.", "incomplete"
            end
            return nil, "No connection to the bishops' site. Is Wi-Fi on?", "offline"
        end
        if code == 301 or code == 302 or code == 303 or code == 307 or code == 308 then
            local target = headers.location and socket_url.absolute(url, headers.location)
            local to = target and socket_url.parse(target)
            -- Only within the site, and never from https down to http: a Wi-Fi sign-in page
            -- redirects elsewhere.
            if not to or not to.host or to.host:lower() ~= host:lower()
                or (url:match("^https:") and to.scheme ~= "https") then
                return nil, "The request was sent to another site. Does this Wi-Fi need a sign-in?", "offline"
            end
            url = target
        else
            local body = table.concat(chunks)
            local expected = tonumber(headers["content-length"])
            if expected and expected ~= size then
                return nil, "The connection broke off.", "incomplete"
            end
            if body:sub(1, 2) == "\31\139" then
                local ok, plain = pcall(gunzip, body, NewMass.max_bytes)
                if not ok or not plain then return nil, "The page could not be unpacked.", "incomplete" end
                body = plain
            end
            if code == 200 then return body, url end
            if code == 404 or code == 410 then
                return nil, "The bishops' site has no page for this day yet.", "notfound"
            elseif code == 401 or code == 403 or code == 429 or headers["cf-mitigated"]
                or (code == 503 and isChallenge(body)) then
                return nil, "The bishops' site only wants a web browser just now. Try later, or read it at bible.usccb.org.", "blocked"
            end
            return nil, ("The bishops' site had a problem (%s)."):format(status and code or tostring(code)), "server"
        end
    end
    return nil, "The bishops' site redirected too many times.", "server"
end

-- Fetch --------------------------------------------------------------------------------------

local function getDay(url, dates)
    local html, final, kind = NewMass.get(url)
    if not html then return nil, final, kind end
    local day, err
    day, err, kind = NewMass.parse(html)
    if not day then return nil, err, kind end
    if not day.date or not dates[day.date] then
        return nil, "The bishops' site sent a different day.", "wrongdate"
    end
    return day, final
end

local function dayFromCode(code)
    local m, d, y = code:match("^(%d%d)(%d%d)(%d%d)$")
    local date = ("20%s-%s-%s"):format(y, m, d)
    return parseDate(date) and date
end

--- Fetch one day. true | nil, short error, kind.
-- Days that are already complete are not fetched again unless force is set.
local function fetchDay(missal_dir, date, force)
    if not parseDate(date) then return nil, "Not a valid date.", "date" end
    if date > addDays(NewMass.today(), NewMass.max_days_ahead) then
        return nil, ("Readings can be saved up to %d days ahead."):format(NewMass.max_days_ahead), "date"
    end
    local saved = NewMass.list(missal_dir, date)
    local manifest = readManifest(missal_dir, date)
    local whole = manifest and #saved > 0 and #saved == #manifest.masses
        and not (type(manifest.missing) == "table" and #manifest.missing > 0)
    if whole and not force then return true end
    local dir = missal_dir .. "/" .. DIR
    if lfs().attributes(dir, "mode") ~= "directory" and not lfs().mkdir(dir) then
        return nil, "The folder for the readings could not be made.", "disk"
    end

    -- What there is already, by file name (kept when a Mass cannot be fetched now)
    local have = {}
    if manifest then
        for _, s in ipairs(saved) do have[s.file:match("([^/]+)$")] = s end
    end

    local code = dateCode(date)
    local page_url = NewMass.base_url .. "/bible/readings/" .. code .. ".cfm"
    local found, missing = {}, {}  -- found: { file, label, title, day, url } or kept entries
    local day, err, kind = getDay(page_url, { [date] = true })
    if not day then
        -- The feed only has today and past days; no use when there is no connection at all,
        -- and a site that refuses us is left alone.
        if date <= NewMass.today() and kind ~= "offline" and kind ~= "blocked" then
            local xml = NewMass.get(NewMass.base_url .. NewMass.rss_path)
            day = xml and NewMass.parseFeed(xml, date)
        end
        if not day then return nil, err, kind end
    end

    if #day.sections > 0 then
        found[#found + 1] = { file = date .. ".epub", title = day.title, day = day, url = page_url }
    end
    local wanted = {}
    for _, m in ipairs(day.masses) do
        local other = dayFromCode(m.code)
        -- With readings on the page, only this day's extra Masses (a Vigil). On a page of links,
        -- all of them: the Chrism Mass is linked from Holy Thursday under the day before.
        local near = other and other >= addDays(date, -7) and other <= addDays(date, 7)
        if m.code == code or (#day.sections == 0 and near) then
            m.dates = { [date] = true, [other or date] = true }
            wanted[#wanted + 1] = m
        end
    end
    if #wanted > NewMass.max_masses then
        return nil, "The page has more Masses than expected.", "parse"
    end
    local used = {}
    for _, m in ipairs(wanted) do
        local suffix = m.suffix:lower():gsub("[^%l%d]", "")
        if suffix == "" or used[suffix] then suffix = suffix .. #found + #missing + 1 end
        used[suffix] = true
        local file = date .. "-" .. suffix .. ".epub"
        if have[file] and not force then
            found[#found + 1] = { file = file, label = m.label, title = have[file].title }
        else
            local url = NewMass.base_url .. "/bible/readings/" .. m.name .. ".cfm"
            local sub, sub_err, sub_kind = getDay(url, m.dates)
            if sub and #sub.sections > 0 then
                found[#found + 1] = { file = file, label = m.label, title = sub.title, day = sub, url = url }
            else
                missing[#missing + 1] = m.label
                err, kind = sub_err or "No readings were found on the page.", sub_kind or "parse"
                if have[file] then
                    found[#found + 1] = { file = file, label = have[file].label, title = have[file].title }
                end
                if sub_kind == "offline" or sub_kind == "blocked" then
                    -- do not go on asking; note the rest as missing
                    m.stop = true
                end
            end
        end
        if m.stop then
            local after = false
            for _, rest in ipairs(wanted) do
                if after then
                    missing[#missing + 1] = rest.label
                    local f = date .. "-" .. rest.suffix:lower():gsub("[^%l%d]", "") .. ".epub"
                    if have[f] then found[#found + 1] = { file = f, label = have[f].label, title = have[f].title } end
                end
                if rest == m then after = true end
            end
            break
        end
    end
    if #found == 0 then return nil, err or "No readings were found on the page.", kind or "parse" end

    -- Everything is in memory now. Write it all under temporary names, then rename.
    local function undo()
        for _, m in ipairs(found) do os.remove(dir .. "/" .. m.file .. ".tmp") end
    end
    for _, m in ipairs(found) do
        if m.day then
            m.label = m.label or (#wanted > 0 and "Mass of the day") or m.title or "Mass readings"
            local ok, written = pcall(function()
                return writeEpub(dir .. "/" .. m.file .. ".tmp", epubFiles(m.day, date, m.label ~= m.title and m.label or nil, m.url))
            end)
            if not ok or not written then
                undo()
                return nil, "The readings could not be written. Is the storage full?", "disk"
            end
        end
    end
    local list = { schema = 1, date = date, source = page_url, saved = os.date("%Y-%m-%d"), masses = {} }
    if #missing > 0 then list.missing = missing end
    for _, m in ipairs(found) do
        if m.day and not os.rename(dir .. "/" .. m.file .. ".tmp", dir .. "/" .. m.file) then
            undo()
            return nil, "The readings could not be written.", "disk"
        end
        list.masses[#list.masses + 1] = { label = m.label, title = m.title, file = m.file }
    end
    if not writeAtomic(dir .. "/" .. date .. ".json", require("json").encode(list)) then
        return nil, "The readings could not be written. Is the storage full?", "disk"
    end
    if #missing > 0 then
        return nil, ("Not saved yet: %s. %s"):format(table.concat(missing, ", "), err or ""), kind
    end
    return true
end

--- Blocking. true | nil, short human-readable error, kind.
function NewMass.fetch(missal_dir, date, force)
    local called, ok, err, kind = pcall(fetchDay, missal_dir, date, force)
    if not called then
        pcall(function() require("logger").warn("Missal: fetching readings failed:", ok) end)
        return nil, "The readings could not be saved because of an unexpected problem.", "bug"
    end
    return ok, err, kind
end

--- Saves `days` days from from_date (at most 14 days ahead of today).
-- progress_cb(done, total, date) is called before each day; return false from it to stop.
-- Stops early when there is no connection or the site refuses, so it never keeps knocking.
-- Returns n_ok, n_failed, last error. Days that were already saved count as ok.
function NewMass.fetchAhead(missal_dir, from_date, days, progress_cb)
    if not parseDate(from_date) then return 0, 0, "Not a valid date." end
    days = math.max(0, math.min(math.floor(tonumber(days) or 0), NewMass.max_days_ahead + 1))
    local last = addDays(NewMass.today(), NewMass.max_days_ahead)
    while days > 0 and addDays(from_date, days - 1) > last do days = days - 1 end
    local n_ok, n_failed, last_err = 0, 0, nil
    for i = 0, days - 1 do
        local date = addDays(from_date, i)
        if progress_cb and progress_cb(i, days, date) == false then
            return n_ok, n_failed, last_err or "Stopped."
        end
        local ok, err, kind = NewMass.fetch(missal_dir, date)
        if ok then
            n_ok = n_ok + 1
        else
            n_failed = n_failed + 1
            last_err = err
            if kind == "offline" or kind == "blocked" or kind == "disk" then
                return n_ok, days - n_ok, err
            end
        end
    end
    return n_ok, n_failed, last_err
end

return NewMass
