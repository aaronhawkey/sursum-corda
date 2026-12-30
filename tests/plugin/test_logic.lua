-- Run: tests/plugin/run_unit.sh
local here = arg[0]:match("^(.*)/") or "."
package.path = here .. "/../../plugin/sursumcorda.koplugin/?.lua;" .. package.path
local L = require("missallogic")
local n = 0
local function eq(got, want, what)
    n = n + 1
    if got ~= want then error(string.format("%s: got %s, want %s", what or "?", tostring(got), tostring(want)), 2) end
end

-- dates
eq(L.toDays(1970, 1, 1), 0) eq(L.format(L.fromDays(0)), "1970-01-01")
eq(L.addDays("2026-12-31", 1), "2027-01-01", "year end")
eq(L.addDays("2027-01-01", -1), "2026-12-31")
eq(L.addDays("2028-02-28", 1), "2028-02-29", "leap") eq(L.addDays("2027-02-28", 1), "2027-03-01")
eq(L.addDays("2027-03-13", 2), "2027-03-15", "DST change does not matter")
eq(L.weekday("2026-12-25"), 6, "Christmas 2026 is a Friday") eq(L.weekday("2027-03-28"), 1, "Easter 2027")
for _, bad in ipairs{ "2027-02-29", "2027-13-01", "2027-00-10", "x", "2027-1-1", "2027-04-31" } do eq(L.parse(bad), nil, bad) end
eq(L.parse(nil), nil) eq(L.addDays("nonsense", 1), nil)
do -- whole range against the C library
    local t = os.time{ year = 2026, month = 12, day = 23, hour = 12 }
    for i = 0, 400 do
        local d = os.date("*t", t + i * 86400)
        eq(L.addDays("2026-12-23", i), L.format(d.year, d.month, d.day))
        eq(L.weekday(L.addDays("2026-12-23", i)), d.wday)
    end
end

-- hours
local H = {}
for id, s in ("matins=00:00 lauds=05:30 prime=07:00 terce=08:30 sext=11:30 none=14:30 vespers=16:30 compline=20:30"):gmatch("(%w+)=(%S+)") do
    H[#H + 1] = { id = id, start = s }
end
local function hour(now, list) local i, off = L.suggestHour(list or H, now) return (list or H)[i].id .. off end
eq(hour("00:00"), "matins0") eq(hour("05:29"), "matins0") eq(hour("05:30"), "lauds0")
eq(hour("12:00"), "sext0") eq(hour("23:59"), "compline0")
local late = { { id = "lauds", start = "05:00" }, { id = "compline", start = "21:00" } }
eq(hour("02:00", late), "compline-1", "before the first start: last night's last hour")
eq(L.suggestHour({}, "10:00"), nil) eq(L.suggestHour(nil, "10:00"), nil)
eq(L.dayPart(3), "night") eq(L.dayPart(6), "morning") eq(L.dayPart(12), "noon") eq(L.dayPart(18), "evening") eq(L.dayPart(22), "night")

-- rosary
eq(L.mysteries("2026-12-24", true), "luminous") eq(L.mysteries("2026-12-24", false), "joyful")
eq(L.mysteries("2026-12-25", true), "sorrowful")
eq(L.mysteries("2026-12-27", false, "Christmastide"), "joyful") eq(L.mysteries("2027-02-21", false, "Lent"), "sorrowful")
eq(L.mysteries("2027-06-06", false, "Time after Pentecost"), "glorious")

-- devotionals
local cyc = { mode = "cycle", entries = { "a", "b", "c" } }
eq(L.devotionalEntry(cyc, "2026-01-01"), "a") eq(L.devotionalEntry(cyc, "2026-01-03"), "c") eq(L.devotionalEntry(cyc, "2026-01-04"), "a")
eq(L.devotionalEntry(cyc, "2025-12-31"), "c", "before the start") eq(L.devotionalEntry({ mode = "cycle", entries = {} }, "2026-01-01"), nil)
local cal = { mode = "calendar", entries = { ["02-28"] = "x", ["12-25"] = "y" } }
eq(L.devotionalEntry(cal, "2026-12-25"), "y") eq(L.devotionalEntry(cal, "2028-02-29"), "x") eq(L.devotionalEntry(cal, "2026-07-01"), nil)

-- folding
eq(L.fold("Áve María, grátia plena"), "ave maria gratia plena") eq(L.fold("cælum & Œcuménicus"), "caelum oecumenicus")
eq(L.fold("  St. Joseph’s — Prayer! "), "st josephs prayer") eq(L.fold("a\204\129ve"), "ave", "combining accent")
eq(L.fold("℣. Dómine"), "domine") eq(L.fold(nil), "") eq(L.fold("ǽternam"), "aeternam")

-- search
local P = {
    { id = "memorare", title = "Memorare", text = "remember o most gracious virgin mary" },
    { id = "hail", title = "Hail Mary", title_la = "Ave María", text = "hail mary full of grace" },
    { id = "queen", title = "Hail, Holy Queen", title_la = "Salve Regína", text = "mother of mercy" },
    { id = "odd", title = "St. Michael", text = "Défend us in battle" },
    { id = "bare", title = "No text" },
}
local function ids(q) local t = {} for _, p in ipairs(L.search(P, q)) do t[#t + 1] = p.id end return table.concat(t, ",") end
eq(ids("mary"), "hail,memorare", "title hits first") eq(ids("MARÍA"), "hail") eq(ids("hail"), "hail,queen")
eq(ids("queen mercy"), "queen", "words from title and text together") eq(ids("mary battle"), "") eq(ids("défend"), "odd")
eq(ids("  "), "") eq(ids("["), "", "no pattern injection") eq(ids("m.rcy"), "queen") eq(ids("mer%"), "queen")
do
    local many = {}
    for i = 1, 200 do many[i] = { id = i, title = "Prayer " .. i, text = ("lorem ipsum dolor sit amet "):rep(80) .. (i == 150 and "needle" or "") } end
    L.search(many, "warm up")
    local t = os.clock()
    for _ = 1, 100 do eq(#L.search(many, "lorem needle"), 1) end
    print(string.format("search over 200 prayers: %.2f ms", (os.clock() - t) * 10))
end
print(n .. " checks passed")
