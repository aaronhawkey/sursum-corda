--[[ Pure helpers: dates, hour choice, text folding, prayer search. No KOReader modules here. ]]
local floor = math.floor

local Logic = {}

-- Dates ---------------------------------------------------------------------
-- Civil date <-> day number (days since 1970-01-01), so no time zone or DST can interfere.

function Logic.toDays(y, m, d)
    if m <= 2 then y = y - 1 end
    local era = floor(y / 400)
    local yoe = y - era * 400
    local doy = floor((153 * (m + (m > 2 and -3 or 9)) + 2) / 5) + d - 1
    local doe = yoe * 365 + floor(yoe / 4) - floor(yoe / 100) + doy
    return era * 146097 + doe - 719468
end

function Logic.fromDays(z)
    z = z + 719468
    local era = floor(z / 146097)
    local doe = z - era * 146097
    local yoe = floor((doe - floor(doe / 1460) + floor(doe / 36524) - floor(doe / 146096)) / 365)
    local doy = doe - (365 * yoe + floor(yoe / 4) - floor(yoe / 100))
    local mp = floor((5 * doy + 2) / 153)
    local d = doy - floor((153 * mp + 2) / 5) + 1
    local m = mp + (mp < 10 and 3 or -9)
    return yoe + era * 400 + (m <= 2 and 1 or 0), m, d
end

function Logic.format(y, m, d)
    return string.format("%04d-%02d-%02d", y, m, d)
end

function Logic.parse(date)
    if type(date) ~= "string" then return end
    local y, m, d = date:match("^(%d%d%d%d)%-(%d%d)%-(%d%d)$")
    if not y then return end
    y, m, d = tonumber(y), tonumber(m), tonumber(d)
    if m < 1 or m > 12 or d < 1 or d > 31 then return end
    if Logic.format(Logic.fromDays(Logic.toDays(y, m, d))) ~= date then return end
    return y, m, d
end

function Logic.dayNumber(date)
    local y, m, d = Logic.parse(date)
    return y and Logic.toDays(y, m, d)
end

function Logic.addDays(date, n)
    local z = Logic.dayNumber(date)
    return z and Logic.format(Logic.fromDays(z + n))
end

-- 1 = Sunday .. 7 = Saturday
function Logic.weekday(date)
    local z = Logic.dayNumber(date)
    return z and (z + 4) % 7 + 1
end

function Logic.today(time)
    return os.date("%Y-%m-%d", time)
end

-- Hours ---------------------------------------------------------------------

local function minutes(hhmm)
    local h, m = tostring(hhmm or ""):match("^(%d%d?):(%d%d)$")
    return h and tonumber(h) * 60 + tonumber(m)
end

--- Index of the hour to pray at `now` ("HH:MM"), and -1 if it still belongs to the day before.
function Logic.suggestHour(hours, now)
    if type(hours) ~= "table" or #hours == 0 then return end
    local t = minutes(now) or 0
    local found
    for i, h in ipairs(hours) do
        local start = minutes(h.start)
        if start and start <= t then found = i end
    end
    if found then return found, 0 end
    return #hours, -1
end

-- Part of the day, as used by prayers.json "daily"
function Logic.dayPart(hour)
    if hour < 4 then return "night" end
    if hour < 11 then return "morning" end
    if hour < 15 then return "noon" end
    if hour < 20 then return "evening" end
    return "night"
end

-- Rosary --------------------------------------------------------------------

local MODERN = { "glorious", "joyful", "sorrowful", "glorious", "luminous", "sorrowful", "joyful" }
local OLDER = { "glorious", "joyful", "sorrowful", "glorious", "joyful", "sorrowful", "glorious" }

--- Mysteries for the date. Without the Luminous ones the older weekly order is used, in which
-- Sundays of Advent/Christmastide are joyful and those of Septuagesima/Lent sorrowful.
function Logic.mysteries(date, luminous, season)
    local wd = Logic.weekday(date)
    if not wd then return end
    if luminous then return MODERN[wd] end
    if wd == 1 and season then
        local s = season:lower()
        if s:find("advent") or s:find("christmas") or s:find("epiphany") then return "joyful" end
        if s:find("septuagesima") or s:find("lent") or s:find("passion") then return "sorrowful" end
    end
    return OLDER[wd]
end

-- Devotionals ---------------------------------------------------------------

function Logic.devotionalEntry(dev, date)
    if type(dev) ~= "table" or type(dev.entries) ~= "table" then return end
    if dev.mode == "calendar" then
        local key = date:sub(6)
        return dev.entries[key] or (key == "02-29" and dev.entries["02-28"]) or nil
    end
    local n = #dev.entries
    if n == 0 then return end
    local index = (Logic.dayNumber(date) - Logic.dayNumber("2026-01-01")) % n + 1
    return dev.entries[index], index
end

-- Search --------------------------------------------------------------------

local FOLD = {}
for ascii, list in pairs{
    a = "àáâãäåāăąǎǻ", ae = "æǽǣ", c = "çćĉċč", d = "ðďđ", e = "èéêëēĕėęěẽ", g = "ĝğġģ", h = "ĥħ",
    i = "ìíîïĩīĭįıǐ", j = "ĵ", k = "ķ", l = "ĺļľŀł", n = "ñńņňŉ", o = "òóôõöøōŏőǒǿ", oe = "œ",
    r = "ŕŗř", s = "śŝşšș", ss = "ß", t = "ţťŧț", th = "þ", u = "ùúûüũūŭůűųǔ", w = "ŵ", y = "ýÿŷȳ",
    z = "źżž",
} do
    for ch in list:gmatch("[%z\1-\127\194-\244][\128-\191]*") do FOLD[ch] = ascii end
end
for ascii, list in pairs{
    a = "ÀÁÂÃÄÅĀĂĄǍǺ", ae = "ÆǼǢ", c = "ÇĆĈĊČ", d = "ÐĎĐ", e = "ÈÉÊËĒĔĖĘĚẼ", g = "ĜĞĠĢ", h = "ĤĦ",
    i = "ÌÍÎÏĨĪĬĮİǏ", j = "Ĵ", k = "Ķ", l = "ĹĻĽĿŁ", n = "ÑŃŅŇ", o = "ÒÓÔÕÖØŌŎŐǑǾ", oe = "Œ",
    r = "ŔŖŘ", s = "ŚŜŞŠȘ", t = "ŢŤŦȚ", th = "Þ", u = "ÙÚÛÜŨŪŬŮŰŲǓ", w = "Ŵ", y = "ÝŸŶȲ", z = "ŹŻŽ",
} do
    for ch in list:gmatch("[%z\1-\127\194-\244][\128-\191]*") do FOLD[ch] = ascii end
end

--- Lower-case ASCII, accents and ligatures undone, every other character a space.
function Logic.fold(s)
    s = tostring(s or ""):gsub("[\194-\244][\128-\191]*", function(ch)
        if FOLD[ch] then return FOLD[ch] end
        local b1, b2 = ch:byte(1, 2)
        -- combining accents U+0300..U+036F simply vanish; so do apostrophes (as in "Mary’s")
        if b1 == 0xCC or (b1 == 0xCD and b2 and b2 < 0xB0) or ch == "\226\128\153" then return "" end
        return " "
    end)
    s = s:lower():gsub("'", ""):gsub("[^%w]+", " ")
    return (s:gsub("^ ", ""):gsub(" $", ""))
end

--- Prayers in which every word of the query occurs; title hits first, else in the given order.
function Logic.search(prayers, query)
    local words = {}
    local q = Logic.fold(query)
    for w in q:gmatch("%S+") do words[#words + 1] = w end
    local buckets = { {}, {}, {}, {} }
    if #words == 0 then return {} end
    local find = string.find
    for __, p in ipairs(prayers or {}) do
        if not p._title then
            p._title = " " .. Logic.fold((p.title or "") .. " " .. (p.title_la or ""))
            -- builders may have kept apostrophes and the like in the text
            local text = p.text
            if type(text) ~= "string" then
                text = ""
            elseif find(text, "['\128-\255]") then
                text = Logic.fold(text)
            end
            p._text = text
        end
        local all_title, all = true, true
        for i = 1, #words do
            if not find(p._title, words[i], 1, true) then
                all_title = false
                if not find(p._text, words[i], 1, true) then all = false break end
            end
        end
        if all then
            local rank = 4
            if all_title then
                rank = 3
                if find(p._title, " " .. q, 1, true) then rank = 2 end
                if find(p._title, " " .. q, 1, true) == 1 then rank = 1 end
            end
            table.insert(buckets[rank], p)
        end
    end
    local out = {}
    for __, b in ipairs(buckets) do
        for __, p in ipairs(b) do out[#out + 1] = p end
    end
    return out
end

-- Layout --------------------------------------------------------------------

Logic.LAYOUTS = { "stacked", "side", "la", "en" }
Logic.LAYOUT_CSS = {
    stacked = "",
    side = [[
.pair { display: table !important; width: 100% !important; margin: 0 0 0.45em 0 !important; }
.pair > .la, .pair > .en { display: table-cell !important; width: 50% !important; vertical-align: top !important; }
.pair > .la { padding: 0 0.45em 0 0 !important; }
.pair > .en { padding: 0 0 0 0.45em !important; font-size: 0.92em !important; }
]],
    la = [[
.pair > .en { display: none !important; }
]],
    en = [[
.pair > .la { display: none !important; }
.pair > .en { padding-left: 0 !important; font-size: 1em !important; color: #000000 !important; }
]],
}

return Logic
